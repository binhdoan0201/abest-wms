"""Lệnh socket phân hệ Xuất kho: cấp phát FEFO/FIFO, soạn, đóng gói, phiếu xuất GI."""

from typing import Any

from server.app.modules.outbound.schemas import (
    AllocateOrderRequest,
    ConfirmGoodsIssueRequest,
    ConfirmPickLineRequest,
    CreateGoodsIssueRequest,
    CreatePackageRequest,
    CreatePickSessionRequest,
    DecideOrderChangeRequest,
    PickLineExceptionRequest,
)
from server.app.modules.outbound.services import OutboundService
from server.socket_app.context import Ctx, Page
from server.socket_app.registry import Registry

reg = Registry("Xuất kho")
VIEW = ("QL-2.1", "DG-1")


@reg.command("SO_LIST", "Danh sách đơn xuất", perms=VIEW)
def so_list(ctx: Ctx) -> Any:
    page = ctx.opt("page", int, 1, ge=1)
    page_size = ctx.opt("page_size", int, 20, ge=1, le=100)
    items, total = OutboundService.list_orders(
        db=ctx.db,
        access_type=ctx.access,
        user_ctx=ctx.user,
        status=ctx.opt("status", str),
        page=page,
        page_size=page_size,
    )
    return Page(items, total, page, page_size)


@reg.command("SO_GET", "Chi tiết đơn xuất", perms=VIEW)
def so_get(ctx: Ctx) -> Any:
    return OutboundService.get_order_detail(
        db=ctx.db, user_ctx=ctx.user, order_id=ctx.uuid("order_id")
    )


@reg.command("SO_ALLOCATE", "Cấp phát tồn (FEFO/FIFO)", perms=("SO-1",))
def so_allocate(ctx: Ctx) -> Any:
    req = ctx.body_or_none(AllocateOrderRequest) or AllocateOrderRequest()
    return OutboundService.allocate_order(
        db=ctx.db,
        access_type=ctx.access,
        user_ctx=ctx.user,
        order_id=ctx.uuid("order_id"),
        req=req,
    )


@reg.command("PICK_CREATE", "Tạo phiên soạn hàng, giao người soạn", perms=("SO-1",), status=201)
def pick_create(ctx: Ctx) -> Any:
    return OutboundService.create_pick_session(
        db=ctx.db,
        user_ctx=ctx.user,
        req=ctx.body(CreatePickSessionRequest),
        access_type=ctx.access,
    )


@reg.command("PICK_GET", "Chi tiết phiên soạn", perms=("SO-1",))
def pick_get(ctx: Ctx) -> Any:
    return OutboundService.get_pick_session_detail(
        db=ctx.db,
        access_type=ctx.access,
        user_ctx=ctx.user,
        pick_session_id=ctx.uuid("pick_session_id"),
    )


@reg.command("PICK_CONFIRM_LINE", "Xác nhận soạn một dòng", perms=("SO-1",))
def pick_confirm_line(ctx: Ctx) -> Any:
    return OutboundService.confirm_pick_line(
        db=ctx.db,
        access_type=ctx.access,
        user_ctx=ctx.user,
        pick_session_id=ctx.uuid("pick_session_id"),
        pick_line_id=ctx.uuid("pick_line_id"),
        req=ctx.body(ConfirmPickLineRequest),
    )


@reg.command("PICK_EXCEPTION", "Báo ngoại lệ khi soạn", perms=("SO-1",))
def pick_exception(ctx: Ctx) -> Any:
    return OutboundService.report_pick_line_exception(
        db=ctx.db,
        access_type=ctx.access,
        user_ctx=ctx.user,
        pick_session_id=ctx.uuid("pick_session_id"),
        pick_line_id=ctx.uuid("pick_line_id"),
        req=ctx.body(PickLineExceptionRequest),
    )


@reg.command("PACKAGE_CREATE", "Tạo kiện đóng gói", perms=("DG-1",), status=201)
def package_create(ctx: Ctx) -> Any:
    return OutboundService.create_package(
        db=ctx.db,
        access_type=ctx.access,
        user_ctx=ctx.user,
        order_id=ctx.uuid("order_id"),
        req=ctx.body(CreatePackageRequest),
    )


@reg.command("GI_CREATE", "Lập phiếu xuất (GI), xin vận đơn TMS", perms=("DG-1",), status=201)
def gi_create(ctx: Ctx) -> Any:
    return OutboundService.create_goods_issue(
        db=ctx.db,
        user_ctx=ctx.user,
        req=ctx.body(CreateGoodsIssueRequest),
        access_type=ctx.access,
    )


@reg.command("GI_CONFIRM", "Xác nhận xuất kho có chữ ký tài xế", perms=("DG-1",))
def gi_confirm(ctx: Ctx) -> Any:
    return OutboundService.confirm_goods_issue(
        db=ctx.db,
        access_type=ctx.access,
        user_ctx=ctx.user,
        gi_id=ctx.uuid("gi_id"),
        req=ctx.body(ConfirmGoodsIssueRequest),
    )


@reg.command("ORDER_CHANGE_DECIDE", "Chốt yêu cầu đổi/hủy đơn", perms=("QL-5.3",))
def order_change_decide(ctx: Ctx) -> Any:
    return OutboundService.decide_order_change(
        db=ctx.db,
        access_type=ctx.access,
        user_ctx=ctx.user,
        request_id=ctx.uuid("request_id"),
        req=ctx.body(DecideOrderChangeRequest),
    )
