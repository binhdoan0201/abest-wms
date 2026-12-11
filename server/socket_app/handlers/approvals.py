"""Lệnh socket phân hệ Phê duyệt: hàng chờ D1/D2, hồ sơ, duyệt, từ chối, chuyển tầng."""

from typing import Any

from server.app.modules.approvals import usecases
from server.app.modules.approvals.schemas import (
    ApproveDecisionRequest,
    EscalateTierRequest,
    RejectDecisionRequest,
    RequestInfoDecisionRequest,
    StockAdjustmentProposalCreate,
)
from server.socket_app.context import Ctx, Page
from server.socket_app.registry import Registry

reg = Registry("Phê duyệt")


@reg.command("APPROVAL_LIST", "Hàng chờ phê duyệt")
def approval_list(ctx: Ctx) -> Any:
    page = ctx.opt("page", int, 1, ge=1)
    page_size = ctx.opt("page_size", int, 20, ge=1, le=100)
    data, total = usecases.list_queue(
        ctx.db,
        ctx.user,
        ctx.opt("status", str),
        ctx.opt("tier", str),
        ctx.opt("object_type", str),
        ctx.opt("expired", bool),
        page,
        page_size,
    )
    return Page(data, total, page, page_size)


@reg.command("APPROVAL_GET", "Hồ sơ phê duyệt, bảng đối chiếu")
def approval_get(ctx: Ctx) -> Any:
    return usecases.detail(ctx.db, ctx.user, ctx.uuid("approval_id"), ctx.opt("lock", bool, True))


@reg.command("APPROVAL_UNLOCK", "Nhả khóa xem hồ sơ")
def approval_unlock(ctx: Ctx) -> Any:
    return usecases.unlock(ctx.db, ctx.user, ctx.uuid("approval_id"))


@reg.command("APPROVAL_APPROVE", "Duyệt")
def approval_approve(ctx: Ctx) -> Any:
    return usecases.approve(
        ctx.db, ctx.user, ctx.uuid("approval_id"), ctx.body(ApproveDecisionRequest)
    )


@reg.command("APPROVAL_REJECT", "Từ chối")
def approval_reject(ctx: Ctx) -> Any:
    return usecases.reject(
        ctx.db, ctx.user, ctx.uuid("approval_id"), ctx.body(RejectDecisionRequest)
    )


@reg.command("APPROVAL_REQUEST_INFO", "Yêu cầu bổ sung, đếm lại")
def approval_request_info(ctx: Ctx) -> Any:
    return usecases.request_info(
        ctx.db, ctx.user, ctx.uuid("approval_id"), ctx.body(RequestInfoDecisionRequest)
    )


@reg.command("APPROVAL_ESCALATE", "Chuyển lên tầng trên")
def approval_escalate(ctx: Ctx) -> Any:
    return usecases.escalate(
        ctx.db, ctx.user, ctx.uuid("approval_id"), ctx.body(EscalateTierRequest)
    )


@reg.command("APPROVAL_ESCALATE_EXPIRED", "Chuyển tầng hồ sơ quá hạn")
def approval_escalate_expired(ctx: Ctx) -> Any:
    return usecases.escalate_expired(ctx.db, ctx.user)


@reg.command("STOCK_ADJ_PROPOSE", "Đề xuất điều chỉnh tồn", status=201)
def stock_adj_propose(ctx: Ctx) -> Any:
    return usecases.propose_stock_adjustment(
        ctx.db, ctx.user, ctx.body(StockAdjustmentProposalCreate)
    )
