"""ABEST WMS - Nghiệp vụ Phê duyệt theo người dùng đang đăng nhập, trả kết quả dạng JSON.

Gọi ``services`` rồi ghép hồ sơ duyệt, lịch sử, chứng từ nguồn thành dữ liệu trả về. Bản web
(``routers.py``) và socket server cùng gọi các hàm này. Một số thao tác commit ngay (khóa hồ sơ
khi mở xem, quyết định duyệt) để người khác thấy trạng thái mới.
"""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from server.app.core.rbac import UserContext
from server.app.modules.approvals import services
from server.app.modules.approvals.schemas import (
    ApprovalDetailResponse,
    ApprovalHistoryItem,
    ApprovalResponse,
    ApprovalSource,
    ApproveDecisionRequest,
    EscalateExpiredResponse,
    EscalateTierRequest,
    RejectDecisionRequest,
    RequestInfoDecisionRequest,
    StockAdjustmentProposalCreate,
)


def _to_approval_response(item: Any) -> ApprovalResponse:
    return ApprovalResponse(
        approval_id=item.approval_id,
        warehouse_id=item.warehouse_id,
        object_type=str(item.object_type),
        object_id=item.object_id,
        proposer_user_id=item.proposer_user_id,
        current_tier=str(item.current_tier),
        status=str(item.status),
        execution_status=str(item.execution_status),
        discrepancy_value_amount=item.discrepancy_value_amount,
        sla_due_at=item.sla_due_at,
        locked_by_viewer_id=item.locked_by_viewer_id,
        locked_at=item.locked_at,
        final_decided_by=item.final_decided_by,
        final_decided_at=item.final_decided_at,
        version_no=item.version_no,
        created_at=item.created_at,
    )


def _to_history_response(item: Any) -> ApprovalHistoryItem:
    return ApprovalHistoryItem(
        history_id=item.history_id,
        tier=str(item.tier),
        actor_user_id=item.actor_user_id,
        action=item.action,
        recommendation_or_reason=item.recommendation_or_reason,
        reauth_method=item.reauth_method,
        created_at=item.created_at,
    )


def _approval_json(item: Any) -> dict[str, Any]:
    result: dict[str, Any] = _to_approval_response(item).model_dump(mode="json")
    return result


def list_queue(
    db: Session,
    user: UserContext,
    status: str | None = None,
    tier: str | None = None,
    object_type: str | None = None,
    expired: bool | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict[str, Any]], int]:
    """Hàng chờ duyệt theo vai trò; kèm mã chứng từ (số GRN, số phiếu kiểm kê...)."""
    items, total = services.list_approvals_queue(
        db=db,
        user_ctx=user,
        status=status,
        tier=tier,
        object_type=object_type,
        expired=expired,
        page=page,
        page_size=page_size,
    )
    refs = services.get_object_refs(db, items)
    data = []
    for item in items:
        resp = _to_approval_response(item)
        resp.object_ref = refs.get(item.object_id)
        data.append(resp.model_dump(mode="json"))
    return data, total


def detail(db: Session, user: UserContext, approval_id: uuid.UUID, lock: bool = True) -> Any:
    """Chi tiết hồ sơ; ``lock`` giữ hồ sơ cho người đang xem (commit ngay)."""
    approval, histories = services.get_approval_detail(
        db=db, user_ctx=user, approval_id=approval_id, acquire_lock=lock
    )
    db.commit()
    source = services.get_approval_source(db, approval)
    base = _to_approval_response(approval).model_dump()
    base["object_ref"] = services.get_object_refs(db, [approval]).get(approval.object_id)
    result = ApprovalDetailResponse(
        **base,
        histories=[_to_history_response(h) for h in histories],
        source=ApprovalSource(**source) if source else None,
    )
    return result.model_dump(mode="json")


def unlock(db: Session, user: UserContext, approval_id: uuid.UUID) -> dict[str, Any]:
    approval = services.unlock_approval(db=db, user_ctx=user, approval_id=approval_id)
    db.commit()
    return _approval_json(approval)


def propose_stock_adjustment(
    db: Session, user: UserContext, req: StockAdjustmentProposalCreate
) -> dict[str, Any]:
    approval = services.propose_stock_adjustment(db=db, user_ctx=user, req=req)
    db.commit()
    return _approval_json(approval)


def approve(
    db: Session, user: UserContext, approval_id: uuid.UUID, req: ApproveDecisionRequest
) -> dict[str, Any]:
    approval = services.approve_request(db=db, user_ctx=user, approval_id=approval_id, req=req)
    db.commit()
    return _approval_json(approval)


def escalate(
    db: Session, user: UserContext, approval_id: uuid.UUID, req: EscalateTierRequest
) -> dict[str, Any]:
    approval = services.escalate_to_next_tier(
        db=db, user_ctx=user, approval_id=approval_id, req=req
    )
    db.commit()
    return _approval_json(approval)


def reject(
    db: Session, user: UserContext, approval_id: uuid.UUID, req: RejectDecisionRequest
) -> dict[str, Any]:
    approval = services.reject_request(db=db, user_ctx=user, approval_id=approval_id, req=req)
    db.commit()
    return _approval_json(approval)


def request_info(
    db: Session, user: UserContext, approval_id: uuid.UUID, req: RequestInfoDecisionRequest
) -> dict[str, Any]:
    approval = services.request_more_info(db=db, user_ctx=user, approval_id=approval_id, req=req)
    db.commit()
    return _approval_json(approval)


def escalate_expired(db: Session, user: UserContext) -> dict[str, Any]:
    count = services.escalate_expired_requests(db=db, user_ctx=user)
    db.commit()
    result: dict[str, Any] = EscalateExpiredResponse(escalated_count=count).model_dump(mode="json")
    return result
