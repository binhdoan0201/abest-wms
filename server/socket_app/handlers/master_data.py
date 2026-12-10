"""Lệnh socket phân hệ Dữ liệu nguồn: 11 danh mục, cấu hình kho, người dùng, vai trò.

Năm lệnh ``MD_*`` phục vụ cả 11 danh mục, chọn danh mục bằng ``data.resource`` (vd. ``skus``).
Đọc: mọi vai trò đã đăng nhập. Ghi: quyền AD-1 (admin).
"""

from typing import Any

from pydantic import BaseModel

from server.app.core.errors import BusinessError
from server.app.modules.master_data.resources import MASTER_DATA_RESOURCES
from server.app.modules.master_data.schemas import (
    UserCreate,
    UserResetPassword,
    UserUpdate,
    WarehouseConfigUpdate,
)
from server.app.modules.master_data.services import (
    MasterDataService,
    UserAdminService,
    list_users,
)
from server.socket_app.context import Ctx, Page
from server.socket_app.registry import Registry

reg = Registry("Dữ liệu nguồn")
WRITE = ("AD-1",)
USER_VIEW = ("AD-1", "TK-1.1")  # thukho, quanly cần danh sách nhân viên để giao việc
MD_RESOURCES = tuple(MASTER_DATA_RESOURCES)


def _resource(ctx: Ctx) -> tuple[str, type[BaseModel], type[BaseModel]]:
    res = str(ctx.data.get("resource") or "")
    if res not in MASTER_DATA_RESOURCES:
        raise BusinessError(
            code="VALIDATION_ERROR",
            message=f"`resource` phải là một trong: {', '.join(MD_RESOURCES)}",
            http_status=422,
            details={"errors": [f"resource: không hỗ trợ '{res}'"]},
        )
    create_schema, update_schema = MASTER_DATA_RESOURCES[res]
    return res, create_schema, update_schema


@reg.command("MD_LIST", "Danh sách một danh mục (data.resource)")
def md_list(ctx: Ctx) -> Any:
    res, _, _ = _resource(ctx)
    items, total, page, page_size = MasterDataService.list_items(
        ctx.db, ctx.user, res, ctx.params()
    )
    return Page(items, total, page, page_size)


@reg.command("MD_GET", "Chi tiết một bản ghi danh mục")
def md_get(ctx: Ctx) -> Any:
    res, _, _ = _resource(ctx)
    return MasterDataService.get_item(ctx.db, ctx.user, res, ctx.text("item_id"))


@reg.command("MD_CREATE", "Thêm bản ghi danh mục", perms=WRITE, status=201)
def md_create(ctx: Ctx) -> Any:
    res, create_schema, _ = _resource(ctx)
    return MasterDataService.create_item(ctx.db, ctx.user, res, ctx.body(create_schema))


@reg.command("MD_UPDATE", "Sửa bản ghi danh mục", perms=WRITE)
def md_update(ctx: Ctx) -> Any:
    res, _, update_schema = _resource(ctx)
    item_id = ctx.text("item_id")
    return MasterDataService.update_item(ctx.db, ctx.user, res, item_id, ctx.body(update_schema))


@reg.command("MD_DEACTIVATE", "Ngừng dùng bản ghi danh mục", perms=WRITE)
def md_deactivate(ctx: Ctx) -> Any:
    res, _, _ = _resource(ctx)
    return MasterDataService.deactivate_item(ctx.db, ctx.user, res, ctx.text("item_id"))


@reg.command("WAREHOUSE_CONFIG_GET", "Tham số vận hành")
def warehouse_config_get(ctx: Ctx) -> Any:
    return MasterDataService.get_config(ctx.db, ctx.user, ctx.text("warehouse_id"))


@reg.command("WAREHOUSE_CONFIG_SET", "Sửa tham số vận hành", perms=WRITE)
def warehouse_config_set(ctx: Ctx) -> Any:
    warehouse_id = ctx.text("warehouse_id")
    return MasterDataService.update_config(
        ctx.db, ctx.user, warehouse_id, ctx.body(WarehouseConfigUpdate)
    )


@reg.command("USER_LIST", "Danh sách người dùng", perms=USER_VIEW)
def user_list(ctx: Ctx) -> Any:
    items, total, page, page_size = list_users(ctx.db, ctx.user, ctx.params())
    return Page(items, total, page, page_size)


@reg.command("USER_GET", "Chi tiết người dùng", perms=WRITE)
def user_get(ctx: Ctx) -> Any:
    return UserAdminService.get_user(ctx.db, ctx.text("user_id"))


@reg.command("USER_CREATE", "Tạo người dùng", perms=WRITE, status=201)
def user_create(ctx: Ctx) -> Any:
    return UserAdminService.create_user(ctx.db, ctx.user, ctx.body(UserCreate))


@reg.command("USER_UPDATE", "Sửa người dùng", perms=WRITE)
def user_update(ctx: Ctx) -> Any:
    user_id = ctx.text("user_id")
    return UserAdminService.update_user(ctx.db, ctx.user, user_id, ctx.body(UserUpdate))


@reg.command("USER_DEACTIVATE", "Khóa người dùng", perms=WRITE)
def user_deactivate(ctx: Ctx) -> Any:
    return UserAdminService.deactivate_user(ctx.db, ctx.user, ctx.text("user_id"))


@reg.command("USER_RESET_PASSWORD", "Đặt lại mật khẩu", perms=WRITE)
def user_reset_password(ctx: Ctx) -> Any:
    user_id = ctx.text("user_id")
    return UserAdminService.reset_password(ctx.db, ctx.user, user_id, ctx.body(UserResetPassword))


@reg.command("ROLE_LIST", "Danh sách vai trò", perms=WRITE)
def role_list(ctx: Ctx) -> Any:
    roles = UserAdminService.list_roles(ctx.db)
    return Page(roles, len(roles), 1, len(roles))


def _not_implemented(name: str) -> BusinessError:
    return BusinessError(
        code="NOT_IMPLEMENTED",
        message=f"Lệnh {name} làm ở giai đoạn sau cùng màn hình Admin (A-11)",
        http_status=501,
    )


@reg.command("ROLE_GET", "Chi tiết vai trò", perms=WRITE)
def role_get(ctx: Ctx) -> Any:
    raise _not_implemented("ROLE_GET")


@reg.command("ROLE_CREATE", "Tạo vai trò (chưa hỗ trợ)", perms=WRITE)
def role_create(ctx: Ctx) -> Any:
    raise _not_implemented("ROLE_CREATE")


@reg.command("ROLE_UPDATE", "Sửa vai trò (chưa hỗ trợ)", perms=WRITE)
def role_update(ctx: Ctx) -> Any:
    raise _not_implemented("ROLE_UPDATE")


@reg.command("ROLE_DEACTIVATE", "Ngừng vai trò (chưa hỗ trợ)", perms=WRITE)
def role_deactivate(ctx: Ctx) -> Any:
    raise _not_implemented("ROLE_DEACTIVATE")
