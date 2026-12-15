"""ABEST WMS - Tầng Truy vấn CSDL (Repository) cho Phân hệ Xác thực."""

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session, joinedload

from server.app.modules.auth.models import RolePermission, User


class AuthRepository:
    """Repository quản lý truy vấn người dùng, vai trò và phân quyền."""

    @staticmethod
    def get_user_by_username(db: Session, username: str) -> User | None:
        """Tìm người dùng theo tên đăng nhập kèm thông tin vai trò."""
        stmt = select(User).options(joinedload(User.role)).where(User.username == username)
        return db.execute(stmt).scalar_one_or_none()

    @staticmethod
    def get_user_by_id(db: Session, user_id: uuid.UUID) -> User | None:
        """Tìm người dùng theo user_id kèm thông tin vai trò."""
        stmt = select(User).options(joinedload(User.role)).where(User.user_id == user_id)
        return db.execute(stmt).scalar_one_or_none()

    @staticmethod
    def get_permissions_by_role_id(db: Session, role_id: uuid.UUID) -> list[RolePermission]:
        """Lấy danh sách các quyền được gán cho vai trò."""
        stmt = (
            select(RolePermission)
            .where(RolePermission.role_id == role_id)
            .order_by(RolePermission.permission_code)
        )
        return list(db.execute(stmt).scalars().all())

    @staticmethod
    def record_login_success(db: Session, user: User) -> None:
        """Ghi nhận đăng nhập thành công: xóa đếm lần sai và cập nhật thời gian."""
        user.failed_login_attempts = 0
        user.last_login_at = datetime.now(timezone.utc)

    @staticmethod
    def register_failed_login(
        db: Session, user_id: uuid.UUID, max_attempts: int
    ) -> tuple[int, bool]:
        """Tăng đếm sai mật khẩu; đủ ``max_attempts`` lần liên tiếp thì khóa tài khoản.

        Một câu UPDATE giữ khóa dòng nên hai lần sai đồng thời không mất lượt, và chỉ đúng một
        lần được báo là vừa khóa. Trả về (số lần sai liên tiếp, tài khoản vừa bị khóa).
        """
        row = db.execute(
            text(
                """
                WITH old AS (SELECT status FROM users WHERE user_id = :uid FOR UPDATE)
                UPDATE users u
                SET failed_login_attempts = u.failed_login_attempts + 1,
                    status = CASE
                        WHEN u.status = 'ACTIVE' AND u.failed_login_attempts + 1 >= :max
                        THEN 'LOCKED'::user_status_type ELSE u.status END,
                    updated_at = now()
                FROM old
                WHERE u.user_id = :uid
                RETURNING u.failed_login_attempts,
                          old.status = 'ACTIVE' AND u.status = 'LOCKED' AS just_locked
                """
            ),
            {"uid": user_id, "max": max_attempts},
        ).one()
        return int(row[0]), bool(row[1])

    @staticmethod
    def update_password(db: Session, user: User, new_password_hash: str) -> None:
        """Cập nhật mật khẩu mới và gỡ cờ bắt buộc đổi mật khẩu."""
        user.password_hash = new_password_hash
        user.must_change_password = False

    @staticmethod
    def list_audit_logs(
        db: Session,
        action_codes: list[str] | None,
        username: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[dict[str, Any]], int]:
        """Nhật ký kiểm toán mới nhất trước, kèm tên người thao tác và tài khoản bị tác động."""
        where = ["1 = 1"]
        params: dict[str, Any] = {"limit": page_size, "offset": (page - 1) * page_size}
        if action_codes:
            where.append("a.action_code = ANY(:codes)")
            params["codes"] = action_codes
        if username:
            where.append(
                "(au.username = :username OR tu.username = :username"
                " OR a.new_values ->> 'username' = :username)"
            )
            params["username"] = username
        base = f"""
            FROM audit_logs a
            LEFT JOIN users au ON au.user_id = a.actor_user_id
            LEFT JOIN users tu ON a.entity_name = 'users' AND tu.user_id = a.entity_id
            WHERE {" AND ".join(where)}
        """
        total = db.execute(text(f"SELECT COUNT(*) {base}"), params).scalar_one()
        rows = db.execute(
            text(
                f"""
                SELECT a.audit_id, a.created_at, a.action_code, a.entity_name, a.entity_id,
                       a.warehouse_id, a.actor_user_id, au.username AS actor_username,
                       tu.username AS target_username, a.ip_address,
                       a.old_values, a.new_values, a.reauth_verified
                {base}
                ORDER BY a.audit_id DESC
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        ).mappings()
        return [dict(r) for r in rows], int(total)
