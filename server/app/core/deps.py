"""ABEST WMS - Phụ thuộc (dependency) của bản web FastAPI: lấy người dùng, kiểm quyền.

Chỉ bọc các hàm thuần trong ``rbac.py`` cho cơ chế ``Depends`` của FastAPI. Socket server không
dùng file này: nó gọi thẳng ``load_user_context`` và ``check_permission``.
"""

from collections.abc import Callable

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from server.app.core.database import get_db
from server.app.core.errors import BusinessError
from server.app.core.rbac import UserContext, check_permission, load_user_context


def get_current_user(
    authorization: str | None = Header(None, alias="Authorization"),
    db: Session = Depends(get_db),
) -> UserContext:
    """Trích token từ header ``Authorization: Bearer <token>`` rồi xác thực."""
    if not authorization:
        return load_user_context(db, None)  # 401 AUTH_REQUIRED

    parts = authorization.split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise BusinessError(
            code="AUTH_INVALID_TOKEN",
            message="Định dạng Authorization header phải là Bearer <token>",
            http_status=401,
        )
    return load_user_context(db, parts[1])


def require_permission(*permission_codes: str) -> Callable[..., str]:
    """Endpoint cần ít nhất một quyền trong ``permission_codes``; trả về ``access_type``."""

    def permission_checker(user: UserContext = Depends(get_current_user)) -> str:
        return check_permission(user, *permission_codes)

    return permission_checker
