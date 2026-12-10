"""ABEST WMS - Bộ định tuyến bản web cho Phân hệ Tồn kho.

Khai báo các endpoint tra cứu theo Mục 4.3 Chuẩn API. Không có endpoint ghi tồn công khai: mọi
biến động đều đi qua service nội bộ. Luật truy cập nằm ở ``usecases.py``, dùng chung với socket.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query

from server.app.core.database import DbSession, get_db
from server.app.core.deps import get_current_user, require_permission
from server.app.core.rbac import UserContext
from server.app.core.responses import success_response
from server.app.modules.inventory import usecases

router = APIRouter(tags=["Inventory"])


@router.get("/inventory/balances", summary="Tra cứu số dư tồn kho")
def get_balances(
    sku_id: uuid.UUID | None = Query(None),
    location_id: uuid.UUID | None = Query(None),
    lot_id: uuid.UUID | None = Query(None),
    user_ctx: UserContext = Depends(get_current_user),
    _perm: str = Depends(require_permission("QL-1.1")),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Tồn kho theo kho của người dùng. Bị chặn 403: admin, nv-kiemke (không có QL-1.1)."""
    data = usecases.balances(db, user_ctx, sku_id, location_id, lot_id)
    return success_response(data=data, total=len(data))


@router.get("/inventory/transactions", summary="Tra cứu sổ cái giao dịch tồn kho")
def get_transactions(
    sku_id: uuid.UUID | None = Query(None),
    limit: int = Query(50, ge=1, le=100),
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Sổ cái giao dịch tồn kho (chỉ dành cho thukho, quanly)."""
    data = usecases.transactions(db, user_ctx, sku_id, limit)
    return success_response(data=data, total=len(data))


@router.get("/lots", summary="Danh sách lô hàng và hạn dùng")
def get_lots(
    sku_id: uuid.UUID | None = Query(None),
    user_ctx: UserContext = Depends(get_current_user),
    _perm: str = Depends(require_permission("QL-1.1")),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Lô hàng và hạn dùng: mọi vai trò xem được tồn (QL-1.1), để nhân viên biết lô nào sắp hết
    hạn. `nv-kiemke` không có QL-1.1 nên vẫn bị chặn (đếm mù), `admin` bị chặn.
    """
    data = usecases.lots(db, sku_id)
    return success_response(data=data, total=len(data))


@router.get("/pallets", summary="Danh sách Pallet")
def get_pallets(
    status: str | None = None,
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Danh sách Pallet trong kho (thukho, quanly, nv_cat)."""
    data = usecases.pallets(db, user_ctx, status)
    return success_response(data=data, total=len(data))


@router.get("/pallets/{pallet_id}", summary="Chi tiết Pallet")
def get_pallet_detail(
    pallet_id: uuid.UUID,
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Chi tiết một Pallet (thukho, quanly, nv_cat)."""
    return success_response(data=usecases.pallet_detail(db, user_ctx, pallet_id))


@router.get("/locations/{location_id}/stock", summary="Tồn kho tại một vị trí")
def get_location_stock(
    location_id: uuid.UUID,
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Tra cứu hàng đang có tại một vị trí (thukho, quanly)."""
    data = usecases.location_stock(db, user_ctx, location_id)
    return success_response(data=data, total=len(data))
