"""ABEST WMS - Bộ định tuyến bản web cho Phân hệ Nhiệm vụ (Tasks).

Khai báo các endpoint theo Mục 4.7 Chuẩn API & D-02. Luật truy cập (nhân viên chỉ thấy nhiệm vụ
của mình; thukho, quanly giao, điều chuyển, hủy...) nằm ở ``usecases.py``, dùng chung với socket.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Body, Depends, Query

from server.app.core.database import DbSession, get_db
from server.app.core.deps import get_current_user
from server.app.core.rbac import UserContext
from server.app.core.responses import success_response
from server.app.modules.tasks import usecases
from server.app.modules.tasks.schemas import (
    AcceptTaskRequest,
    AssignTaskRequest,
    AutoAssignTasksRequest,
    CancelTaskRequest,
    CompleteTaskRequest,
    CreateTaskRequest,
    ReassignTaskRequest,
    RejectTaskRequest,
    UpdateTaskPriorityRequest,
)

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.get("", summary="Danh sách nhiệm vụ")
def get_tasks(
    scope: str = Query("all", description="Phạm vi: mine, queue, all"),
    status: str | None = Query(None, description="Lọc theo trạng thái"),
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    data = usecases.list_tasks(db, user_ctx, scope, status)
    return success_response(data=data, total=len(data))


@router.post("/auto-assign", summary="Tự động giao các nhiệm vụ đang chờ trong kho")
def auto_assign_tasks_endpoint(
    req: AutoAssignTasksRequest | None = Body(default=None),
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    data = usecases.auto_assign(db, user_ctx, req.stage if req is not None else None)
    return success_response(data=data, total=len(data))


@router.get("/{task_id}", summary="Chi tiết nhiệm vụ")
def get_task_detail(
    task_id: uuid.UUID,
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    return success_response(data=usecases.get_task(db, user_ctx, task_id))


@router.post("", summary="Tạo nhiệm vụ thủ công")
def create_task_endpoint(
    req: CreateTaskRequest,
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    return success_response(data=usecases.create_task(db, user_ctx, req))


@router.post("/{task_id}/priority", summary="Đổi độ ưu tiên nhiệm vụ")
def update_task_priority_endpoint(
    task_id: uuid.UUID,
    req: UpdateTaskPriorityRequest,
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    return success_response(data=usecases.update_priority(db, user_ctx, task_id, req))


@router.post("/{task_id}/assign", summary="Giao nhiệm vụ cho nhân viên")
def assign_task_endpoint(
    task_id: uuid.UUID,
    req: AssignTaskRequest,
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    return success_response(data=usecases.assign(db, user_ctx, task_id, req))


@router.post("/{task_id}/accept", summary="Nhận nhiệm vụ")
def accept_task_endpoint(
    task_id: uuid.UUID,
    req: AcceptTaskRequest,
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    return success_response(data=usecases.accept(db, user_ctx, task_id, req))


@router.post("/{task_id}/reject", summary="Từ chối nhiệm vụ")
def reject_task_endpoint(
    task_id: uuid.UUID,
    req: RejectTaskRequest,
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    return success_response(data=usecases.reject(db, user_ctx, task_id, req))


@router.post("/{task_id}/complete", summary="Hoàn tất nhiệm vụ")
def complete_task_endpoint(
    task_id: uuid.UUID,
    req: CompleteTaskRequest,
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    return success_response(data=usecases.complete(db, user_ctx, task_id, req))


@router.post("/{task_id}/reassign", summary="Điều chuyển nhiệm vụ sang nhân viên/khu vực khác")
def reassign_task_endpoint(
    task_id: uuid.UUID,
    req: ReassignTaskRequest,
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    return success_response(data=usecases.reassign(db, user_ctx, task_id, req))


@router.post("/{task_id}/cancel", summary="Hủy nhiệm vụ")
def cancel_task_endpoint(
    task_id: uuid.UUID,
    req: CancelTaskRequest,
    user_ctx: UserContext = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    return success_response(data=usecases.cancel(db, user_ctx, task_id, req))
