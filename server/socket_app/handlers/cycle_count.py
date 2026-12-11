"""Lệnh socket phân hệ Kiểm kê: phiếu kiểm kê, khóa vị trí, đếm mù, đếm lại, đóng phiếu."""

from typing import Any

from server.app.modules.cycle_count.schemas import CreateCycleCountRequest, RecordCountRequest
from server.app.modules.cycle_count.services import CycleCountService
from server.socket_app.context import Ctx, Page
from server.socket_app.registry import Registry

reg = Registry("Kiểm kê")


@reg.command("CC_CREATE", "Tạo phiếu kiểm kê, khóa vị trí", perms=("TK-1.1",), status=201)
def cc_create(ctx: Ctx) -> Any:
    return CycleCountService.create_sheet(ctx.db, ctx.user, ctx.body(CreateCycleCountRequest))


@reg.command("CC_LIST", "Danh sách phiếu kiểm kê", perms=("KK-1",))
def cc_list(ctx: Ctx) -> Any:
    items, total, page, page_size = CycleCountService.list_sheets(
        ctx.db,
        ctx.user,
        ctx.opt("status", str),
        ctx.opt("page", int, 1),
        ctx.opt("page_size", int, 20),
    )
    return Page(items, total, page, page_size)


@reg.command("CC_GET", "Chi tiết phiếu (đếm mù)", perms=("KK-1",))
def cc_get(ctx: Ctx) -> Any:
    return CycleCountService.get_sheet_detail(ctx.db, ctx.user, ctx.uuid("count_sheet_id"))


def _record(ctx: Ctx, is_recount: bool) -> Any:
    return CycleCountService.record_count(
        ctx.db,
        ctx.user,
        ctx.uuid("count_sheet_id"),
        ctx.uuid("line_id"),
        ctx.body(RecordCountRequest),
        is_recount=is_recount,
    )


@reg.command("CC_COUNT_LINE", "Ghi số đếm một dòng", perms=("KK-1",))
def cc_count_line(ctx: Ctx) -> Any:
    return _record(ctx, is_recount=False)


@reg.command("CC_RECOUNT_LINE", "Đếm lại một dòng", perms=("KK-1",))
def cc_recount_line(ctx: Ctx) -> Any:
    return _record(ctx, is_recount=True)


@reg.command("CC_CLOSE", "Đóng phiếu, ghi điều chỉnh tồn", perms=("TK-1.1",))
def cc_close(ctx: Ctx) -> Any:
    return CycleCountService.close_sheet(ctx.db, ctx.user, ctx.uuid("count_sheet_id"))
