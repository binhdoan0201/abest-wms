"""Lệnh socket phân hệ Nhập kho: PO, ASN, phiếu nhận hàng đếm mù, cất hàng."""

import uuid
from typing import Any

from server.app.modules.inbound.schemas import (
    CompleteGrnRequest,
    CreateGrnRequest,
    GrnLineCountRequest,
    PutawayConfirmRequest,
    PutawaySuggestRequest,
    RecountGrnRequest,
    SubmitGrnRequest,
)
from server.app.modules.inbound.services import InboundService
from server.socket_app.context import Ctx, Page
from server.socket_app.registry import Registry

reg = Registry("Nhập kho")


@reg.command("PO_LIST", "Danh sách đơn mua (PO)", perms=("NH-1",))
def po_list(ctx: Ctx) -> Any:
    items, total, page, page_size = InboundService.list_purchase_orders(
        ctx.db,
        ctx.user,
        ctx.opt("status", str),
        ctx.opt("supplier_id", uuid.UUID),
        ctx.opt("sort", str, "-created_at"),
        ctx.opt("page", int, 1),
        ctx.opt("page_size", int, 20),
    )
    return Page(items, total, page, page_size)


@reg.command("PO_GET", "Chi tiết PO", perms=("NH-1",))
def po_get(ctx: Ctx) -> Any:
    return InboundService.get_purchase_order(ctx.db, ctx.user, ctx.uuid("po_id"))


@reg.command("ASN_LIST", "Danh sách thông báo giao hàng (ASN)", perms=("NH-1",))
def asn_list(ctx: Ctx) -> Any:
    items, total, page, page_size = InboundService.list_asns(
        ctx.db,
        ctx.user,
        ctx.opt("status", str),
        ctx.opt("po_id", uuid.UUID),
        ctx.opt("sort", str, "-created_at"),
        ctx.opt("page", int, 1),
        ctx.opt("page_size", int, 20),
    )
    return Page(items, total, page, page_size)


@reg.command("GRN_CREATE", "Mở phiếu nhận hàng (GRN) từ PO", perms=("NH-1",), status=201)
def grn_create(ctx: Ctx) -> Any:
    return InboundService.create_grn(ctx.db, ctx.user, ctx.access, ctx.body(CreateGrnRequest))


@reg.command("GRN_LIST", "Danh sách phiếu nhận hàng", perms=("NH-1",))
def grn_list(ctx: Ctx) -> Any:
    items, total, page, page_size = InboundService.list_grns(
        ctx.db,
        ctx.user,
        ctx.opt("status", str),
        ctx.opt("po_id", uuid.UUID),
        ctx.opt("page", int, 1),
        ctx.opt("page_size", int, 20),
    )
    return Page(items, total, page, page_size)


@reg.command("GRN_GET", "Chi tiết GRN (đếm mù ẩn số chứng từ)", perms=("NH-1",))
def grn_get(ctx: Ctx) -> Any:
    return InboundService.get_grn_detail(ctx.db, ctx.user, ctx.uuid("grn_id"))


@reg.command("GRN_ADD_LINE", "Ghi số đếm một dòng hàng", perms=("NH-2",), status=201)
def grn_add_line(ctx: Ctx) -> Any:
    return InboundService.add_grn_line(
        ctx.db, ctx.user, ctx.access, ctx.uuid("grn_id"), ctx.body(GrnLineCountRequest)
    )


@reg.command("GRN_SUBMIT", "Chốt đếm, xác định tầng phê duyệt", perms=("NH-1",))
def grn_submit(ctx: Ctx) -> Any:
    return InboundService.submit_grn(
        ctx.db, ctx.user, ctx.access, ctx.uuid("grn_id"), ctx.body(SubmitGrnRequest)
    )


@reg.command("GRN_RECOUNT", "Đếm lại (người khác người đếm trước)", perms=("NH-5",))
def grn_recount(ctx: Ctx) -> Any:
    return InboundService.recount_grn(
        ctx.db, ctx.user, ctx.access, ctx.uuid("grn_id"), ctx.body(RecountGrnRequest)
    )


@reg.command("GRN_COMPLETE", "Hoàn tất nhập tồn, tạo pallet", perms=("NH-1",))
def grn_complete(ctx: Ctx) -> Any:
    return InboundService.complete_grn(
        ctx.db, ctx.user, ctx.access, ctx.uuid("grn_id"), ctx.body(CompleteGrnRequest)
    )


@reg.command("PUTAWAY_SUGGEST", "Gợi ý vị trí cất pallet", perms=("CAT-1",))
def putaway_suggest(ctx: Ctx) -> Any:
    return InboundService.suggest_putaway(ctx.db, ctx.user, ctx.body(PutawaySuggestRequest))


@reg.command("PUTAWAY_CONFIRM", "Xác nhận cất pallet", perms=("CAT-1",))
def putaway_confirm(ctx: Ctx) -> Any:
    return InboundService.confirm_putaway(
        ctx.db, ctx.user, ctx.uuid("pallet_id"), ctx.body(PutawayConfirmRequest)
    )
