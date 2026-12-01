"""ABEST WMS - Routers cho Phân hệ Dữ liệu nguồn (Master Data).

Khai báo endpoint theo Mục 4.2 Chuẩn API và hợp đồng `docs/api/master_data.md`:
- 11 danh mục (thêm `vehicles`), mỗi danh mục 5 endpoint: GET /{res}, GET /{res}/{id}, POST /{res},
  PATCH /{res}/{id}, POST /{res}/{id}/deactivate. Đọc: mọi vai trò đã đăng nhập; ghi: `AD-1`.
- Cấu hình kho: GET, PATCH /warehouses/{id}/config.
- `GET /users` (chỉ đọc): `admin` xem mọi kho; `thukho`, `quanly` (TK-1.1) xem người trong kho
  mình để giao task. Các endpoint còn lại của `users`, `roles` làm cùng A-11, hiện trả 501.
"""

from typing import Any

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel

from server.app.core.database import DbSession, get_db
from server.app.core.exceptions import BusinessError
from server.app.core.rbac import UserContext, get_current_user, require_permission
from server.app.core.responses import success_response
from server.app.modules.master_data.schemas import (
    BoxTypeCreate,
    BoxTypeUpdate,
    CustomerCreate,
    CustomerUpdate,
    ItemCategoryCreate,
    ItemCategoryUpdate,
    LocationCreate,
    LocationUpdate,
    ReasonCodeCreate,
    ReasonCodeUpdate,
    SkuBarcodeCreate,
    SkuBarcodeUpdate,
    SkuCreate,
    SkuUpdate,
    SupplierCreate,
    SupplierUpdate,
    UserCreate,
    UserResetPassword,
    UserUpdate,
    VehicleCreate,
    VehicleUpdate,
    WarehouseConfigUpdate,
    WarehouseCreate,
    WarehouseUpdate,
    ZoneCreate,
    ZoneUpdate,
)
from server.app.modules.master_data.services import (
    MasterDataService,
    UserAdminService,
    list_users,
)

router = APIRouter(tags=["Master Data"])

WRITE_PERMISSION = "AD-1"
USER_DISPATCH_PERMISSION = "TK-1.1"  # điều phối task: cần xem danh sách nhân viên để giao việc

# Tài nguyên -> (schema tạo, schema sửa)
MASTER_DATA_RESOURCES: dict[str, tuple[type[BaseModel], type[BaseModel]]] = {
    "warehouses": (WarehouseCreate, WarehouseUpdate),
    "zones": (ZoneCreate, ZoneUpdate),
    "locations": (LocationCreate, LocationUpdate),
    "item-categories": (ItemCategoryCreate, ItemCategoryUpdate),
    "skus": (SkuCreate, SkuUpdate),
    "sku-barcodes": (SkuBarcodeCreate, SkuBarcodeUpdate),
    "suppliers": (SupplierCreate, SupplierUpdate),
    "customers": (CustomerCreate, CustomerUpdate),
    "reason-codes": (ReasonCodeCreate, ReasonCodeUpdate),
    "box-types": (BoxTypeCreate, BoxTypeUpdate),
    "vehicles": (VehicleCreate, VehicleUpdate),
}


# Cấu hình kho khai báo trước để không bị nhầm với /warehouses/{item_id}
@router.get(
    "/warehouses/{warehouse_id}/config",
    summary="Đọc cấu hình vận hành của kho",
    operation_id="get_warehouse_config",
)
def get_warehouse_config_endpoint(
    warehouse_id: str,
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Đọc cấu hình kho (vai trò thường chỉ kho của mình, admin mọi kho)."""
    return success_response(data=MasterDataService.get_config(db, user_ctx, warehouse_id))


@router.patch(
    "/warehouses/{warehouse_id}/config",
    summary="Sửa cấu hình vận hành của kho",
    operation_id="update_warehouse_config",
)
def update_warehouse_config_endpoint(
    warehouse_id: str,
    req: WarehouseConfigUpdate,
    _perm: str = Depends(require_permission(WRITE_PERMISSION)),
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Sửa tham số vận hành kho (admin)."""
    return success_response(data=MasterDataService.update_config(db, user_ctx, warehouse_id, req))


def _register_crud_routes(
    res_name: str, create_schema: type[BaseModel], update_schema: type[BaseModel]
) -> None:
    """Tạo bộ 5 endpoint chuẩn cho một danh mục."""
    op = res_name.replace("-", "_")

    @router.get(f"/{res_name}", summary=f"Danh sách {res_name}", operation_id=f"list_{op}")
    def list_items(
        request: Request,
        user_ctx: UserContext = Depends(get_current_user),
        db: DbSession = Depends(get_db),
    ) -> dict[str, Any]:
        params = dict(request.query_params)
        items, total, page, page_size = MasterDataService.list_items(db, user_ctx, res_name, params)
        return success_response(data=items, page=page, page_size=page_size, total=total)

    @router.get(
        f"/{res_name}/{{item_id}}",
        summary=f"Chi tiết {res_name}",
        operation_id=f"get_{op}_by_id",
    )
    def get_item(
        item_id: str,
        user_ctx: UserContext = Depends(get_current_user),
        db: DbSession = Depends(get_db),
    ) -> dict[str, Any]:
        return success_response(data=MasterDataService.get_item(db, user_ctx, res_name, item_id))

    @router.post(
        f"/{res_name}",
        summary=f"Tạo mới {res_name}",
        operation_id=f"create_{op}",
        status_code=status.HTTP_201_CREATED,
    )
    def create_item(
        req: create_schema,  # type: ignore[valid-type]
        _perm: str = Depends(require_permission(WRITE_PERMISSION)),
        user_ctx: UserContext = Depends(get_current_user),
        db: DbSession = Depends(get_db),
    ) -> dict[str, Any]:
        return success_response(data=MasterDataService.create_item(db, user_ctx, res_name, req))

    @router.patch(
        f"/{res_name}/{{item_id}}",
        summary=f"Cập nhật {res_name}",
        operation_id=f"update_{op}",
    )
    def update_item(
        item_id: str,
        req: update_schema,  # type: ignore[valid-type]
        _perm: str = Depends(require_permission(WRITE_PERMISSION)),
        user_ctx: UserContext = Depends(get_current_user),
        db: DbSession = Depends(get_db),
    ) -> dict[str, Any]:
        return success_response(
            data=MasterDataService.update_item(db, user_ctx, res_name, item_id, req)
        )

    @router.post(
        f"/{res_name}/{{item_id}}/deactivate",
        summary=f"Ngừng sử dụng {res_name}",
        operation_id=f"deactivate_{op}",
    )
    def deactivate_item(
        item_id: str,
        _perm: str = Depends(require_permission(WRITE_PERMISSION)),
        user_ctx: UserContext = Depends(get_current_user),
        db: DbSession = Depends(get_db),
    ) -> dict[str, Any]:
        return success_response(
            data=MasterDataService.deactivate_item(db, user_ctx, res_name, item_id)
        )


for _res_name, (_create_schema, _update_schema) in MASTER_DATA_RESOURCES.items():
    _register_crud_routes(_res_name, _create_schema, _update_schema)


def _not_implemented(path: str) -> BusinessError:
    return BusinessError(
        code="NOT_IMPLEMENTED",
        message=f"Endpoint {path} làm ở giai đoạn sau cùng màn hình Admin (A-11)",
        http_status=501,
    )


@router.get("/users", summary="Danh sách người dùng (chỉ đọc)", operation_id="list_users")
def list_users_route(
    request: Request,
    _perm: str = Depends(require_permission(WRITE_PERMISSION, USER_DISPATCH_PERMISSION)),
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    items, total, page, page_size = list_users(db, user_ctx, dict(request.query_params))
    return success_response(data=items, page=page, page_size=page_size, total=total)


@router.get("/users/{user_id}", summary="Chi tiết người dùng", operation_id="get_users_by_id")
def get_user_route(
    user_id: str,
    _perm: str = Depends(require_permission(WRITE_PERMISSION)),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Một tài khoản (admin), không có mật khẩu."""
    return success_response(data=UserAdminService.get_user(db, user_id))


@router.post(
    "/users",
    summary="Tạo người dùng",
    operation_id="create_users",
    status_code=status.HTTP_201_CREATED,
)
def create_user_route(
    req: UserCreate,
    _perm: str = Depends(require_permission(WRITE_PERMISSION)),
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Tạo tài khoản với mật khẩu tạm; người dùng phải đổi ở lần đăng nhập đầu."""
    return success_response(data=UserAdminService.create_user(db, user_ctx, req))


@router.patch("/users/{user_id}", summary="Cập nhật người dùng", operation_id="update_users")
def update_user_route(
    user_id: str,
    req: UserUpdate,
    _perm: str = Depends(require_permission(WRITE_PERMISSION)),
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Sửa thông tin, vai trò, kho; mở khóa hoặc khóa bằng `status`."""
    return success_response(data=UserAdminService.update_user(db, user_ctx, user_id, req))


@router.post(
    "/users/{user_id}/deactivate",
    summary="Ngừng dùng người dùng",
    operation_id="deactivate_users",
)
def deactivate_user_route(
    user_id: str,
    _perm: str = Depends(require_permission(WRITE_PERMISSION)),
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Chuyển tài khoản sang `INACTIVE` (không xóa hẳn)."""
    return success_response(data=UserAdminService.deactivate_user(db, user_ctx, user_id))


@router.post(
    "/users/{user_id}/reset-password",
    summary="Đặt lại mật khẩu người dùng",
    operation_id="reset_password_users",
)
def reset_user_password_route(
    user_id: str,
    req: UserResetPassword,
    _perm: str = Depends(require_permission(WRITE_PERMISSION)),
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Đặt mật khẩu tạm và buộc đổi ở lần đăng nhập sau."""
    return success_response(data=UserAdminService.reset_password(db, user_ctx, user_id, req))


@router.get("/roles", summary="Danh sách vai trò", operation_id="list_roles")
def list_roles_route(
    _perm: str = Depends(require_permission(WRITE_PERMISSION)),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """9 vai trò cố định để chọn khi tạo, sửa người dùng."""
    roles = UserAdminService.list_roles(db)
    return success_response(data=roles, page=1, page_size=len(roles), total=len(roles))


# `roles`: sửa vai trò, phân quyền làm ở giai đoạn sau; giữ chỗ endpoint, trả 501
@router.get("/roles/{item_id}", summary="Chi tiết vai trò", operation_id="get_roles_by_id")
def get_role_route(
    item_id: str, _perm: str = Depends(require_permission(WRITE_PERMISSION))
) -> None:
    raise _not_implemented("GET /roles/{id}")


@router.post("/roles", summary="Tạo mới vai trò", operation_id="create_roles")
def create_role_route(_perm: str = Depends(require_permission(WRITE_PERMISSION))) -> None:
    raise _not_implemented("POST /roles")


@router.patch("/roles/{item_id}", summary="Cập nhật vai trò", operation_id="update_roles")
def update_role_route(
    item_id: str, _perm: str = Depends(require_permission(WRITE_PERMISSION))
) -> None:
    raise _not_implemented("PATCH /roles/{id}")


@router.post(
    "/roles/{item_id}/deactivate",
    summary="Ngừng sử dụng vai trò",
    operation_id="deactivate_roles",
)
def deactivate_role_route(
    item_id: str, _perm: str = Depends(require_permission(WRITE_PERMISSION))
) -> None:
    raise _not_implemented("POST /roles/{id}/deactivate")
