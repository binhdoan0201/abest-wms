"""ABEST WMS - Tra cứu tồn kho theo người dùng đang đăng nhập.

Kiểm vai trò, kho của người dùng rồi gọi ``InventoryService``. Bản web (``routers.py``) và socket
server cùng gọi các hàm này. Quyền QL-1.1 (xem tồn) do nơi gọi kiểm trước.
"""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from server.app.core.errors import BusinessError
from server.app.core.rbac import UserContext
from server.app.modules.inventory.services import InventoryService

LEDGER_ROLES = ("thukho", "quanly")
PALLET_ROLES = ("thukho", "quanly", "nv-cat", "nv_cat")


def _warehouse(user: UserContext, message: str = "Chưa gán kho") -> uuid.UUID:
    if not user.warehouse_id:
        raise BusinessError(code="NOT_FOUND", message=message, http_status=404)
    return user.warehouse_id


def _forbid_unless(user: UserContext, roles: tuple[str, ...], message: str) -> None:
    if user.role_code not in roles:
        raise BusinessError(code="FORBIDDEN", message=message, http_status=403)


def balances(
    db: Session,
    user: UserContext,
    sku_id: uuid.UUID | None = None,
    location_id: uuid.UUID | None = None,
    lot_id: uuid.UUID | None = None,
) -> list[dict[str, Any]]:
    """Số dư tồn trong kho của người dùng (cần QL-1.1)."""
    warehouse_id = _warehouse(user, "Tài khoản chưa được gán kho hoạt động")
    rows = InventoryService.get_balances(
        db=db, warehouse_id=warehouse_id, sku_id=sku_id, location_id=location_id, lot_id=lot_id
    )
    return [b.model_dump() for b in rows]


def transactions(
    db: Session, user: UserContext, sku_id: uuid.UUID | None = None, limit: int = 50
) -> list[dict[str, Any]]:
    """Sổ cái giao dịch tồn kho (chỉ thukho, quanly)."""
    _forbid_unless(user, LEDGER_ROLES, "Chỉ Thủ kho và Quản lý mới có quyền xem sổ cái tồn kho")
    warehouse_id = _warehouse(user)
    txs = InventoryService.get_transactions(
        db=db, warehouse_id=warehouse_id, sku_id=sku_id, limit=limit
    )
    return [t.model_dump() for t in txs]


def lots(db: Session, sku_id: uuid.UUID | None = None) -> list[dict[str, Any]]:
    """Lô hàng và hạn dùng (cần QL-1.1)."""
    return [lo.model_dump() for lo in InventoryService.get_lots(db=db, sku_id=sku_id)]


def pallets(db: Session, user: UserContext, status: str | None = None) -> list[dict[str, Any]]:
    """Pallet trong kho (thukho, quanly, nv-cat)."""
    _forbid_unless(user, PALLET_ROLES, "Không có quyền truy cập")
    warehouse_id = _warehouse(user)
    rows = InventoryService.get_pallets(db=db, warehouse_id=warehouse_id)
    if status:
        target_status = status.strip().upper()
        rows = [p for p in rows if str(p.status).upper() == target_status]
    return [p.model_dump() for p in rows]


def pallet_detail(db: Session, user: UserContext, pallet_id: uuid.UUID) -> dict[str, Any]:
    _forbid_unless(user, PALLET_ROLES, "Không có quyền truy cập")
    warehouse_id = _warehouse(user)
    pallet = InventoryService.get_pallet_by_id(
        db=db, pallet_id=pallet_id, warehouse_id=warehouse_id
    )
    if not pallet:
        raise BusinessError(code="NOT_FOUND", message="Không tìm thấy Pallet", http_status=404)
    return pallet.model_dump()


def location_stock(db: Session, user: UserContext, location_id: uuid.UUID) -> list[dict[str, Any]]:
    """Hàng đang có tại một vị trí (thukho, quanly)."""
    _forbid_unless(user, LEDGER_ROLES, "Không có quyền truy cập")
    warehouse_id = _warehouse(user)
    rows = InventoryService.get_location_stock(
        db=db, location_id=location_id, warehouse_id=warehouse_id
    )
    return [b.model_dump() for b in rows]
