"""ABEST WMS - Tầng Nghiệp vụ (Service) cho Phân hệ Xác thực và Quản lý phiên."""

import re
import threading
import uuid
from datetime import datetime, timedelta
from typing import Any, NoReturn

from sqlalchemy.orm import Session

from server.app.core.audit import create_audit_log
from server.app.core.config import get_settings
from server.app.core.errors import BusinessError
from server.app.core.rbac import UserContext
from server.app.core.security import create_access_token, hash_password, verify_password
from server.app.modules.auth.repositories import AuthRepository
from server.app.modules.auth.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    LoginResponseData,
    MessageResponse,
    PermissionItem,
    RefreshResponseData,
    UserMeResponse,
)

TOKEN_HOURS = 8


def _issue_token(user: Any) -> str:
    """JWT HS256 cho người dùng (dùng chung cho đăng nhập và làm mới phiên)."""
    payload = {
        "sub": str(user.user_id),
        "username": user.username,
        "role_code": user.role.role_code,
        "warehouse_id": str(user.primary_warehouse_id) if user.primary_warehouse_id else None,
    }
    return create_access_token(payload, expires_delta=timedelta(hours=TOKEN_HOURS))


INVALID_CREDENTIALS_MESSAGE = "Tài khoản hoặc mật khẩu không chính xác"
LOCKED_MESSAGE = "Tài khoản đã bị khóa. Liên hệ quản trị viên để mở khóa"
AUDIT_PAGE_SIZE_MAX = 200
_ACTION_CODE = re.compile(r"^[A-Z][A-Z0-9_]{1,49}$")


class _UnknownLoginCounter:
    """Đếm lần đăng nhập vào tên không tồn tại (trong bộ nhớ, theo tiến trình server).

    Dùng để trả phản hồi giống tài khoản thật: "Còn N lần thử" giảm dần, đến ngưỡng thì báo khóa.
    Không ghi CSDL vì tên đó không có dòng ``users``; giới hạn số tên nhớ để không phình bộ nhớ.
    """

    MAX_NAMES = 10_000

    def __init__(self) -> None:
        self._counts: dict[str, int] = {}
        self._lock = threading.Lock()

    def register(self, username: str) -> int:
        key = username.strip().lower()[:100]
        with self._lock:
            if key not in self._counts and len(self._counts) >= self.MAX_NAMES:
                self._counts.clear()
            self._counts[key] = self._counts.get(key, 0) + 1
            return self._counts[key]


_unknown_attempts = _UnknownLoginCounter()


def _raise_failed_attempt(failed: int, max_attempts: int) -> NoReturn:
    """Lỗi trả cho một lần sai mật khẩu: 401 kèm số lần thử còn lại, đủ ngưỡng thì 403 khóa."""
    if failed > max_attempts:
        raise BusinessError(
            code="AUTH_ACCOUNT_LOCKED",
            message=LOCKED_MESSAGE,
            http_status=403,
            details={"status": "LOCKED"},
        )
    if failed == max_attempts:
        raise BusinessError(
            code="AUTH_ACCOUNT_LOCKED",
            message=(
                f"Sai mật khẩu {max_attempts} lần liên tiếp: tài khoản đã bị khóa. "
                "Liên hệ quản trị viên để mở khóa"
            ),
            http_status=403,
            details={
                "status": "LOCKED",
                "failed_login_attempts": failed,
                "max_failed_login_attempts": max_attempts,
            },
        )
    remaining = max_attempts - failed
    raise BusinessError(
        code="AUTH_INVALID_CREDENTIALS",
        message=(
            f"{INVALID_CREDENTIALS_MESSAGE}. "
            f"Còn {remaining} lần thử trước khi tài khoản bị khóa"
        ),
        http_status=401,
        details={"remaining_attempts": remaining},
    )


def _record_failed_login(
    db: Session,
    user: Any | None,
    username: str,
    reason: str,
    client_ip: str | None,
) -> tuple[int | None, bool]:
    """Ghi một lần đăng nhập thất bại vào ``audit_logs`` (LOGIN_FAILED), commit ngay.

    Sai mật khẩu (``reason`` WRONG_PASSWORD) thì tăng đếm lần sai liên tiếp; đủ ngưỡng
    ``MAX_FAILED_LOGIN_ATTEMPTS`` thì khóa tài khoản và ghi thêm ACCOUNT_LOCKED.

    Lỗi 401/403 ném ra sau đó làm phiên của request (web: ``get_db``) hoặc gói tin (socket:
    ``Dispatcher._invoke``) bị rollback; ghi trên phiên đó sẽ mất. Vì vậy dùng một phiên ngắn trên
    cùng engine, tách khỏi transaction của người gọi: phần còn lại vẫn rollback như cũ.
    Trả về (số lần sai liên tiếp hoặc None nếu không đếm, tài khoản vừa bị khóa).
    """
    max_attempts = get_settings().MAX_FAILED_LOGIN_ATTEMPTS
    attempts: int | None = None
    just_locked = False
    user_id = user.user_id if user is not None else None
    warehouse_id = user.primary_warehouse_id if user is not None else None
    details: dict[str, Any] = {"username": username[:100], "reason": reason}
    with Session(bind=db.get_bind().engine) as failure_db, failure_db.begin():
        if user is not None and reason == "WRONG_PASSWORD":
            attempts, just_locked = AuthRepository.register_failed_login(
                failure_db, user.user_id, max_attempts
            )
            details["failed_login_attempts"] = attempts
            details["max_failed_login_attempts"] = max_attempts
        create_audit_log(
            failure_db,
            action_code="LOGIN_FAILED",
            entity_name="users",
            entity_id=user_id,
            actor_user_id=user_id,
            warehouse_id=warehouse_id,
            new_values=details,
            ip_address=client_ip,
        )
        if just_locked:
            # hệ thống tự khóa: không có người thao tác, đối tượng là tài khoản bị khóa
            create_audit_log(
                failure_db,
                action_code="ACCOUNT_LOCKED",
                entity_name="users",
                entity_id=user_id,
                warehouse_id=warehouse_id,
                old_values={"status": "ACTIVE"},
                new_values={
                    "status": "LOCKED",
                    "reason": "TOO_MANY_FAILED_LOGINS",
                    "failed_login_attempts": attempts,
                },
                ip_address=client_ip,
            )
    return attempts, just_locked


def _audit_item(row: dict[str, Any]) -> dict[str, Any]:
    item: dict[str, Any] = {}
    for key, value in row.items():
        if isinstance(value, uuid.UUID):
            value = str(value)
        elif isinstance(value, datetime):
            value = value.isoformat()
        item[key] = value
    return item


def list_audit_logs(
    db: Session, params: dict[str, str]
) -> tuple[list[dict[str, Any]], int, int, int]:
    """Nhật ký kiểm toán cho admin (AD-1), mới nhất trước.

    Lọc: ``action_code`` (một mã hoặc nhiều mã cách nhau dấu phẩy, vd. LOGIN_FAILED,ACCOUNT_LOCKED),
    ``username`` (người thao tác, tài khoản bị tác động hoặc tên đã gõ khi đăng nhập sai).
    """
    try:
        page = int(params.get("page", "1"))
        page_size = int(params.get("page_size", "50"))
    except ValueError:
        raise _validation_error("page, page_size phải là số nguyên") from None
    if page < 1 or not 1 <= page_size <= AUDIT_PAGE_SIZE_MAX:
        raise _validation_error(
            f"page phải >= 1 và page_size trong khoảng 1 đến {AUDIT_PAGE_SIZE_MAX}"
        )
    codes = [c.strip() for c in (params.get("action_code") or "").split(",") if c.strip()]
    bad = [c for c in codes if not _ACTION_CODE.match(c)]
    if bad:
        raise _validation_error(f"action_code không hợp lệ: {', '.join(bad)}")
    username = (params.get("username") or "").strip() or None
    rows, total = AuthRepository.list_audit_logs(db, codes or None, username, page, page_size)
    return [_audit_item(r) for r in rows], total, page, page_size


def _validation_error(message: str) -> BusinessError:
    return BusinessError(
        code="VALIDATION_ERROR",
        message=message,
        http_status=422,
        details={"errors": [message]},
    )


class AuthService:
    """Service xử lý quy trình xác thực, cấp token và phân quyền."""

    @staticmethod
    def login(
        db: Session,
        login_data: LoginRequest,
        client_ip: str | None = None,
    ) -> LoginResponseData:
        """Thực hiện đăng nhập người dùng, kiểm tra mật khẩu và cấp JWT token 8 giờ."""
        user = AuthRepository.get_user_by_username(db, login_data.username)

        if not user or not user.password_hash:
            # Vẫn ghi lại lần thử. Phản hồi giống hệt sai mật khẩu với tài khoản có thật (đếm lùi
            # "Còn N lần thử", rồi khóa), để không đoán được tên đăng nhập nào tồn tại.
            _record_failed_login(
                db,
                user,
                login_data.username,
                "UNKNOWN_USER" if not user else "NO_PASSWORD",
                client_ip,
            )
            failed = _unknown_attempts.register(login_data.username)
            _raise_failed_attempt(failed, get_settings().MAX_FAILED_LOGIN_ATTEMPTS)

        if user.status != "ACTIVE":
            _record_failed_login(db, user, login_data.username, f"ACCOUNT_{user.status}", client_ip)
            raise BusinessError(
                code="AUTH_ACCOUNT_LOCKED",
                message=(
                    LOCKED_MESSAGE
                    if user.status == "LOCKED"
                    else "Tài khoản hiện đang bị khóa hoặc ngưng hoạt động"
                ),
                http_status=403,
                details={"status": user.status},
            )

        if not verify_password(login_data.password, user.password_hash):
            attempts, _ = _record_failed_login(
                db, user, login_data.username, "WRONG_PASSWORD", client_ip
            )
            _raise_failed_attempt(attempts or 0, get_settings().MAX_FAILED_LOGIN_ATTEMPTS)

        # Đăng nhập thành công: ghi nhận thời gian và reset số lần sai
        AuthRepository.record_login_success(db, user)

        # Lấy danh sách quyền của vai trò
        perms = AuthRepository.get_permissions_by_role_id(db, user.primary_role_id)
        permission_items = [
            PermissionItem(permission_code=p.permission_code, access_type=p.access_type)
            for p in perms
        ]

        user_me = UserMeResponse(
            user_id=user.user_id,
            username=user.username,
            full_name=user.full_name,
            role_code=user.role.role_code,
            warehouse_id=user.primary_warehouse_id,
            must_change_password=user.must_change_password,
            permissions=permission_items,
        )

        # Sinh JWT HS256 với thời hạn 8 giờ theo đúng yêu cầu
        token = _issue_token(user)

        # Bắt buộc ghi audit log cho hành động LOGIN
        create_audit_log(
            db,
            action_code="LOGIN",
            entity_name="users",
            actor_user_id=user.user_id,
            warehouse_id=user.primary_warehouse_id,
            ip_address=client_ip,
        )

        return LoginResponseData(
            access_token=token,
            token_type="Bearer",
            expires_in_hours=8,
            user=user_me,
        )

    @staticmethod
    def refresh(
        db: Session, user_ctx: UserContext, client_ip: str | None = None
    ) -> RefreshResponseData:
        """Cấp token mới 8 giờ từ token còn hạn (A-03).

        Kiểm tra lại tài khoản: bị khóa hoặc ngưng hoạt động sau khi đăng nhập thì không gia hạn.
        Vai trò, kho lấy lại từ CSDL nên thay đổi phân quyền có hiệu lực ở lần làm mới kế tiếp.
        """
        user = AuthRepository.get_user_by_id(db, user_ctx.user_id)
        if not user:
            raise BusinessError(
                code="AUTH_INVALID_TOKEN",
                message="Tài khoản không còn tồn tại",
                http_status=401,
            )
        if user.status != "ACTIVE":
            raise BusinessError(
                code="AUTH_ACCOUNT_LOCKED",
                message="Tài khoản hiện đang bị khóa hoặc ngưng hoạt động",
                http_status=403,
            )
        token = _issue_token(user)
        create_audit_log(
            db,
            action_code="TOKEN_REFRESH",
            entity_name="users",
            actor_user_id=user.user_id,
            warehouse_id=user.primary_warehouse_id,
            ip_address=client_ip,
        )
        return RefreshResponseData(access_token=token, expires_in_hours=TOKEN_HOURS)

    @staticmethod
    def get_me(db: Session, user_ctx: UserContext) -> UserMeResponse:
        """Lấy thông tin người dùng hiện tại và danh sách quyền hạn chi tiết."""
        user = AuthRepository.get_user_by_id(db, user_ctx.user_id)
        if not user:
            raise BusinessError(
                code="NOT_FOUND",
                message="Không tìm thấy thông tin tài khoản người dùng",
                http_status=404,
            )

        perms = AuthRepository.get_permissions_by_role_id(db, user.primary_role_id)
        permission_items = [
            PermissionItem(permission_code=p.permission_code, access_type=p.access_type)
            for p in perms
        ]

        return UserMeResponse(
            user_id=user.user_id,
            username=user.username,
            full_name=user.full_name,
            role_code=user.role.role_code,
            warehouse_id=user.primary_warehouse_id,
            must_change_password=user.must_change_password,
            permissions=permission_items,
        )

    @staticmethod
    def change_password(
        db: Session,
        user_id: uuid.UUID,
        req: ChangePasswordRequest,
        client_ip: str | None = None,
    ) -> MessageResponse:
        """Đổi mật khẩu người dùng và ghi nhật ký kiểm toán."""
        user = AuthRepository.get_user_by_id(db, user_id)
        if not user or not user.password_hash:
            raise BusinessError(
                code="NOT_FOUND",
                message="Không tìm thấy tài khoản người dùng",
                http_status=404,
            )

        if not verify_password(req.old_password, user.password_hash):
            raise BusinessError(
                code="AUTH_INVALID_CREDENTIALS",
                message="Mật khẩu hiện tại không chính xác",
                http_status=401,
            )

        if req.old_password == req.new_password:
            raise BusinessError(
                code="AUTH_PASSWORD_UNCHANGED",
                message="Mật khẩu mới không được trùng với mật khẩu cũ",
                http_status=400,
            )

        new_hash = hash_password(req.new_password)
        AuthRepository.update_password(db, user, new_hash)

        # Bắt buộc ghi audit log
        create_audit_log(
            db,
            action_code="CHANGE_PASSWORD",
            entity_name="users",
            actor_user_id=user.user_id,
            warehouse_id=user.primary_warehouse_id,
            ip_address=client_ip,
        )

        return MessageResponse(message="Đổi mật khẩu thành công")
