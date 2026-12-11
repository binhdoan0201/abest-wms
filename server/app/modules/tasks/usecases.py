"""ABEST WMS - Nghiệp vụ Nhiệm vụ theo người dùng đang đăng nhập.

Kiểm vai trò, phạm vi kho rồi gọi ``TaskService``. Bản web (``routers.py``) và socket server cùng
gọi các hàm này, nên luật truy cập chỉ có một bản:

- Nhân viên thực thi chỉ thấy, thao tác nhiệm vụ của mình.
- Thủ kho, Quản lý xem toàn kho hoặc hàng đợi; tạo, giao, điều chuyển, đổi ưu tiên, hủy.
"""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from server.app.core.errors import BusinessError
from server.app.core.rbac import UserContext
from server.app.modules.tasks.schemas import (
    AcceptTaskRequest,
    AssignTaskRequest,
    CancelTaskRequest,
    CompleteTaskRequest,
    CreateTaskRequest,
    ReassignTaskRequest,
    RejectTaskRequest,
    UpdateTaskPriorityRequest,
)
from server.app.modules.tasks.services import TaskService

WORKER_ROLES = {"nv-nhan", "nv-cat", "nv-soan", "nv-dongoi", "nv-kiemke"}
SUPERVISOR_ROLES = {"thukho", "quanly"}


def _warehouse(user: UserContext) -> uuid.UUID:
    if not user.warehouse_id:
        raise BusinessError(code="NOT_FOUND", message="Chưa gán kho", http_status=404)
    return user.warehouse_id


def _supervisor(user: UserContext, message: str) -> uuid.UUID:
    if user.role_code not in SUPERVISOR_ROLES:
        raise BusinessError(code="FORBIDDEN", message=message, http_status=403)
    return _warehouse(user)


def list_tasks(
    db: Session, user: UserContext, scope: str = "all", status: str | None = None
) -> list[dict[str, Any]]:
    """Phạm vi ``mine`` (của tôi), ``queue`` (chưa giao), ``all`` (toàn kho, chỉ giám sát)."""
    warehouse_id = _warehouse(user)
    queue_only = False
    if user.role_code in WORKER_ROLES or scope == "mine":
        worker_filter: uuid.UUID | None = user.user_id
    elif user.role_code in SUPERVISOR_ROLES:
        worker_filter = None
        if scope == "queue":
            queue_only = True
    else:
        raise BusinessError(code="FORBIDDEN", message="Không có quyền truy cập", http_status=403)
    tasks = TaskService.get_tasks(
        db=db,
        warehouse_id=warehouse_id,
        worker_id=worker_filter,
        status=status,
        queue_only=queue_only,
    )
    return [t.model_dump() for t in tasks]


def auto_assign(db: Session, user: UserContext, stage: str | None = None) -> list[dict[str, Any]]:
    """Giao các nhiệm vụ chưa có người nhận cho nhân viên cùng khâu ít việc nhất."""
    warehouse_id = _supervisor(user, "Không có quyền tự động giao nhiệm vụ")
    assigned = TaskService.auto_assign_queue(
        db=db, warehouse_id=warehouse_id, assigner_id=user.user_id, stage=stage
    )
    return [t.model_dump() for t in assigned]


def get_task(db: Session, user: UserContext, task_id: uuid.UUID) -> dict[str, Any]:
    task = TaskService.get_task_by_id(db, task_id)
    if not user.warehouse_id or task.warehouse_id != user.warehouse_id:
        raise BusinessError(code="NOT_FOUND", message="Không tìm thấy nhiệm vụ", http_status=404)
    if user.role_code in WORKER_ROLES and task.assigned_to != user.user_id:
        raise BusinessError(
            code="FORBIDDEN", message="Không có quyền xem nhiệm vụ này", http_status=403
        )
    return task.model_dump()


def create_task(db: Session, user: UserContext, req: CreateTaskRequest) -> dict[str, Any]:
    warehouse_id = _supervisor(user, "Chỉ Thủ kho hoặc Quản lý mới được tạo nhiệm vụ thủ công")
    task = TaskService.create_task(
        db=db, warehouse_id=warehouse_id, creator_id=user.user_id, req=req
    )
    return task.model_dump()


def update_priority(
    db: Session, user: UserContext, task_id: uuid.UUID, req: UpdateTaskPriorityRequest
) -> dict[str, Any]:
    warehouse_id = _supervisor(user, "Không có quyền đổi độ ưu tiên nhiệm vụ")
    task = TaskService.update_task_priority(
        db=db, task_id=task_id, actor_id=user.user_id, req=req, warehouse_id=warehouse_id
    )
    return task.model_dump()


def assign(
    db: Session, user: UserContext, task_id: uuid.UUID, req: AssignTaskRequest
) -> dict[str, Any]:
    warehouse_id = _supervisor(user, "Không có quyền giao nhiệm vụ")
    task = TaskService.assign_task(
        db=db, task_id=task_id, assigner_id=user.user_id, req=req, warehouse_id=warehouse_id
    )
    return task.model_dump()


def reassign(
    db: Session, user: UserContext, task_id: uuid.UUID, req: ReassignTaskRequest
) -> dict[str, Any]:
    warehouse_id = _supervisor(user, "Không có quyền điều chuyển nhiệm vụ")
    task = TaskService.reassign_task(
        db=db, task_id=task_id, assigner_id=user.user_id, req=req, warehouse_id=warehouse_id
    )
    return task.model_dump()


def cancel(
    db: Session, user: UserContext, task_id: uuid.UUID, req: CancelTaskRequest
) -> dict[str, Any]:
    warehouse_id = _supervisor(user, "Không có quyền hủy nhiệm vụ")
    task = TaskService.cancel_task(
        db=db, task_id=task_id, actor_id=user.user_id, req=req, warehouse_id=warehouse_id
    )
    return task.model_dump()


def accept(
    db: Session, user: UserContext, task_id: uuid.UUID, req: AcceptTaskRequest
) -> dict[str, Any]:
    warehouse_id = _warehouse(user)
    task = TaskService.accept_task(
        db=db, task_id=task_id, worker_id=user.user_id, req=req, warehouse_id=warehouse_id
    )
    return task.model_dump()


def reject(
    db: Session, user: UserContext, task_id: uuid.UUID, req: RejectTaskRequest
) -> dict[str, Any]:
    warehouse_id = _warehouse(user)
    task = TaskService.reject_task(
        db=db, task_id=task_id, worker_id=user.user_id, req=req, warehouse_id=warehouse_id
    )
    return task.model_dump()


def complete(
    db: Session, user: UserContext, task_id: uuid.UUID, req: CompleteTaskRequest
) -> dict[str, Any]:
    warehouse_id = _warehouse(user)
    task = TaskService.complete_task(
        db=db, task_id=task_id, worker_id=user.user_id, req=req, warehouse_id=warehouse_id
    )
    return task.model_dump()
