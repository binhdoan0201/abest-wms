"""ABEST WMS - Bộ định tuyến bản web cho Phân hệ Phê duyệt (Approvals).

Nghiệp vụ và cách ghép kết quả nằm ở ``usecases.py``, dùng chung với socket server.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query

from server.app.core.database import get_db
from server.app.core.deps import get_current_user
from server.app.core.rbac import UserContext
from server.app.modules.approvals import usecases
from server.app.modules.approvals.schemas import (
    ApproveDecisionRequest,
    EscalateTierRequest,
    RejectDecisionRequest,
    RequestInfoDecisionRequest,
    StockAdjustmentProposalCreate,
)

router = APIRouter(prefix="/approvals", tags=["Approvals"])


@router.get("")
def list_approvals(
    status: str | None = Query(default=None),
    tier: str | None = Query(default=None),
    object_type: str | None = Query(default=None),
    expired: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Any = Depends(get_db),
    user_ctx: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    data, total = usecases.list_queue(
        db, user_ctx, status, tier, object_type, expired, page, page_size
    )
    return {"data": data, "meta": {"page": page, "page_size": page_size, "total": total}}


@router.get("/{approval_id}")
def get_approval_detail(
    approval_id: uuid.UUID,
    lock: bool = Query(default=True),
    db: Any = Depends(get_db),
    user_ctx: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    return {"data": usecases.detail(db, user_ctx, approval_id, lock)}


@router.post("/{approval_id}/unlock")
def unlock_approval(
    approval_id: uuid.UUID,
    db: Any = Depends(get_db),
    user_ctx: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    return {"data": usecases.unlock(db, user_ctx, approval_id)}


@router.post("/stock-adjustments", status_code=201)
def propose_stock_adjustment(
    req: StockAdjustmentProposalCreate,
    db: Any = Depends(get_db),
    user_ctx: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    return {"data": usecases.propose_stock_adjustment(db, user_ctx, req)}


@router.post("/{approval_id}/approve")
def approve_request(
    approval_id: uuid.UUID,
    req: ApproveDecisionRequest,
    db: Any = Depends(get_db),
    user_ctx: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    return {"data": usecases.approve(db, user_ctx, approval_id, req)}


@router.post("/{approval_id}/escalate")
def escalate_to_next_tier(
    approval_id: uuid.UUID,
    req: EscalateTierRequest,
    db: Any = Depends(get_db),
    user_ctx: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    return {"data": usecases.escalate(db, user_ctx, approval_id, req)}


@router.post("/{approval_id}/reject")
def reject_request(
    approval_id: uuid.UUID,
    req: RejectDecisionRequest,
    db: Any = Depends(get_db),
    user_ctx: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    return {"data": usecases.reject(db, user_ctx, approval_id, req)}


@router.post("/{approval_id}/request-info")
def request_more_info(
    approval_id: uuid.UUID,
    req: RequestInfoDecisionRequest,
    db: Any = Depends(get_db),
    user_ctx: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    return {"data": usecases.request_info(db, user_ctx, approval_id, req)}


@router.post("/escalate-expired")
def escalate_expired(
    db: Any = Depends(get_db),
    user_ctx: UserContext = Depends(get_current_user),
) -> dict[str, Any]:
    return {"data": usecases.escalate_expired(db, user_ctx)}
