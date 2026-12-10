"""Lệnh socket phân hệ Tồn kho: số dư, sổ cái biến động, lô và hạn dùng, pallet."""

import uuid
from typing import Any

from server.app.modules.inventory import usecases
from server.socket_app.context import Ctx, Page
from server.socket_app.registry import Registry

reg = Registry("Tồn kho")


@reg.command("INV_BALANCES", "Số dư tồn theo SKU, vị trí, lô", perms=("QL-1.1",))
def inv_balances(ctx: Ctx) -> Any:
    data = usecases.balances(
        ctx.db,
        ctx.user,
        ctx.opt("sku_id", uuid.UUID),
        ctx.opt("location_id", uuid.UUID),
        ctx.opt("lot_id", uuid.UUID),
    )
    return Page(data, total=len(data))


@reg.command("INV_TRANSACTIONS", "Lịch sử biến động tồn")
def inv_transactions(ctx: Ctx) -> Any:
    data = usecases.transactions(
        ctx.db, ctx.user, ctx.opt("sku_id", uuid.UUID), ctx.opt("limit", int, 50, ge=1, le=100)
    )
    return Page(data, total=len(data))


@reg.command("LOT_LIST", "Danh sách lô, hạn dùng", perms=("QL-1.1",))
def lot_list(ctx: Ctx) -> Any:
    data = usecases.lots(ctx.db, ctx.opt("sku_id", uuid.UUID))
    return Page(data, total=len(data))


@reg.command("PALLET_LIST", "Danh sách pallet")
def pallet_list(ctx: Ctx) -> Any:
    data = usecases.pallets(ctx.db, ctx.user, ctx.opt("status", str))
    return Page(data, total=len(data))


@reg.command("PALLET_GET", "Chi tiết pallet")
def pallet_get(ctx: Ctx) -> Any:
    return usecases.pallet_detail(ctx.db, ctx.user, ctx.uuid("pallet_id"))


@reg.command("LOCATION_STOCK", "Tồn tại một vị trí")
def location_stock(ctx: Ctx) -> Any:
    data = usecases.location_stock(ctx.db, ctx.user, ctx.uuid("location_id"))
    return Page(data, total=len(data))
