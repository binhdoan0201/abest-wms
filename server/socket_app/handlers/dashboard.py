"""Lệnh socket phân hệ Tổng quan: chỉ số nhiệm vụ, tồn kho, đơn hàng trong ngày, cảnh báo."""

import uuid
from typing import Any

from server.app.modules.dashboard.services import DEFAULT_NEAR_EXPIRY_DAYS, DashboardService
from server.socket_app.context import Ctx
from server.socket_app.registry import Registry

reg = Registry("Tổng quan")
VIEW = ("QL-8.1",)


@reg.command("DASH_TASKS", "Chỉ số nhiệm vụ", perms=VIEW)
def dash_tasks(ctx: Ctx) -> Any:
    data = DashboardService.get_tasks(ctx.db, ctx.user, ctx.opt("warehouse_id", uuid.UUID))
    return data.model_dump(mode="json")


@reg.command("DASH_INVENTORY", "Chỉ số tồn kho, cảnh báo", perms=VIEW)
def dash_inventory(ctx: Ctx) -> Any:
    data = DashboardService.get_inventory(
        ctx.db,
        ctx.user,
        ctx.opt("warehouse_id", uuid.UUID),
        ctx.opt("near_expiry_days", int, DEFAULT_NEAR_EXPIRY_DAYS, ge=1, le=365),
    )
    return data.model_dump(mode="json")


@reg.command("DASH_ORDERS", "Chỉ số đơn nhập, xuất hôm nay", perms=VIEW)
def dash_orders(ctx: Ctx) -> Any:
    data = DashboardService.get_orders(ctx.db, ctx.user, ctx.opt("warehouse_id", uuid.UUID))
    return data.model_dump(mode="json")
