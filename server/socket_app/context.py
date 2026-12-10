"""Ngữ cảnh xử lý một gói tin lệnh: phiên CSDL, người dùng, tham số, thân lệnh, kết quả.

Hàm xử lý lệnh nhận một ``Ctx`` và trả về dữ liệu kết quả:

    @command("GRN_SUBMIT", "Chốt đếm, xác định tầng phê duyệt", perms=("NH-1",))
    def grn_submit(ctx: Ctx) -> Any:
        return InboundService.submit_grn(
            ctx.db, ctx.user, ctx.access, ctx.uuid("grn_id"), ctx.body(SubmitGrnRequest)
        )

- Tham số đọc từ ``data`` của gói tin: ``ctx.uuid``, ``ctx.text``, ``ctx.opt``.
- Thân lệnh đọc từ ``data.body`` (hoặc từ file kèm gói tin) và kiểm theo schema Pydantic của phân
  hệ: ``ctx.body``.
- Trả ``Page`` cho danh sách có phân trang, ``Out`` khi cần mã trạng thái hoặc lỗi riêng.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, TypeVar

from pydantic import BaseModel, TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from server.app.core.errors import BusinessError
from server.app.core.rbac import UserContext, load_user_context

M = TypeVar("M", bound=BaseModel)
T = TypeVar("T")
_REQUIRED: Any = object()


@dataclass
class Page:
    """Kết quả danh sách; ``meta`` của gói trả về kèm phân trang, tổng số."""

    items: list[Any]
    total: int | None = None
    page: int | None = None
    page_size: int | None = None


@dataclass
class Out:
    """Kết quả có mã trạng thái riêng (vd. ERP gửi chứng từ: 201 nhận, 202 chờ, 422 lỗi)."""

    status: int
    data: Any = None
    error: dict[str, Any] | None = None


def invalid(name: str, message: str) -> BusinessError:
    return BusinessError(
        code="VALIDATION_ERROR",
        message="Dữ liệu yêu cầu không hợp lệ hoặc thiếu trường bắt buộc",
        http_status=422,
        details={"errors": [f"{name}: {message}"]},
    )


@dataclass
class Ctx:
    db: Session
    peer: tuple[str, int]
    data: Mapping[str, Any]
    raw_body: Any = None
    token: str | None = None
    access: str = ""  # access_type của quyền lệnh yêu cầu (V, X, V_OWN, X_OWN)
    log: dict[str, Any] = field(default_factory=dict)
    _user: UserContext | None = None

    # ------------------------------------------------------------------ người dùng
    @property
    def user(self) -> UserContext:
        """Người dùng đăng nhập trên kết nối này (đọc lại trạng thái, quyền từ CSDL)."""
        if self._user is None:
            self._user = load_user_context(self.db, self.token)
            self.log["user"] = self._user.username
        return self._user

    @property
    def peer_ip(self) -> str:
        return self.peer[0]

    # ------------------------------------------------------------------ tham số
    def _convert(self, name: str, kind: Any, value: Any) -> Any:
        try:
            return TypeAdapter(kind).validate_python(value)
        except ValidationError as exc:
            raise invalid(name, exc.errors()[0]["msg"]) from None

    def opt(
        self,
        name: str,
        kind: type[T] | Any,
        default: Any = None,
        *,
        ge: int | None = None,
        le: int | None = None,
    ) -> Any:
        """Tham số không bắt buộc; ``ge``, ``le``: giới hạn với số."""
        value = self.data.get(name)
        if value is None:
            if default is _REQUIRED:
                raise BusinessError(
                    code="VALIDATION_ERROR",
                    message=f"Thiếu tham số bắt buộc `{name}` trong data",
                    http_status=422,
                    details={"errors": [f"{name}: thiếu tham số"]},
                )
            return default
        result = self._convert(name, kind, value)
        if ge is not None and result < ge:
            raise invalid(name, f"phải lớn hơn hoặc bằng {ge}")
        if le is not None and result > le:
            raise invalid(name, f"phải nhỏ hơn hoặc bằng {le}")
        return result

    def uuid(self, name: str) -> uuid.UUID:
        """Mã (UUID) bắt buộc, vd. ``grn_id``."""
        value: uuid.UUID = self.opt(name, uuid.UUID, _REQUIRED)
        return value

    def text(self, name: str) -> str:
        """Chuỗi bắt buộc, vd. ``sync_id``."""
        value: str = self.opt(name, str, _REQUIRED)
        return value

    def params(self) -> dict[str, str]:
        """Mọi tham số lọc dạng chuỗi (cho các danh sách nhận bộ lọc tự do)."""
        return {
            k: str(v)
            for k, v in self.data.items()
            if k not in ("body", "resource") and v is not None
        }

    # ------------------------------------------------------------------ thân lệnh
    def body(self, model: type[M]) -> M:
        """Thân lệnh bắt buộc, kiểm theo schema; thiếu thì coi như ``{}`` để báo đúng trường."""
        return model.model_validate(self.raw_body if self.raw_body is not None else {})

    def body_or_none(self, model: type[M]) -> M | None:
        return None if self.raw_body is None else model.model_validate(self.raw_body)


_JSON: TypeAdapter[Any] = TypeAdapter(Any)


def to_jsonable(value: Any) -> Any:
    """Đổi kết quả nghiệp vụ sang kiểu JSON đúng như bản web trả về (Pydantic, chế độ JSON).

    UUID, ngày giờ thành chuỗi ISO 8601 (giờ UTC kết thúc bằng ``Z``), Decimal thành chuỗi số để
    không mất độ chính xác, Enum thành giá trị.
    """
    return _JSON.dump_python(value, mode="json")


REQUIRED = _REQUIRED
