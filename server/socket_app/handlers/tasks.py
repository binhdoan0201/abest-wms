"""Lệnh socket phân hệ Nhiệm vụ: danh sách, giao việc, nhận, từ chối, hoàn tất, hủy."""

from typing import Any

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
from server.socket_app.context import Ctx, Page
from server.socket_app.registry import Registry

reg = Registry("Nhiệm vụ")


@reg.command("TASK_LIST", "Danh sách nhiệm vụ (của tôi hoặc toàn kho)")
def task_list(ctx: Ctx) -> Any:
    data = usecases.list_tasks(
        ctx.db, ctx.user, ctx.opt("scope", str, "all"), ctx.opt("status", str)
    )
    return Page(data, total=len(data))


@reg.command("TASK_GET", "Chi tiết nhiệm vụ")
def task_get(ctx: Ctx) -> Any:
    return usecases.get_task(ctx.db, ctx.user, ctx.uuid("task_id"))


@reg.command("TASK_CREATE", "Tạo nhiệm vụ")
def task_create(ctx: Ctx) -> Any:
    return usecases.create_task(ctx.db, ctx.user, ctx.body(CreateTaskRequest))


@reg.command("TASK_AUTO_ASSIGN", "Tự động giao hàng đợi")
def task_auto_assign(ctx: Ctx) -> Any:
    req = ctx.body_or_none(AutoAssignTasksRequest)
    data = usecases.auto_assign(ctx.db, ctx.user, req.stage if req is not None else None)
    return Page(data, total=len(data))


@reg.command("TASK_ASSIGN", "Giao nhiệm vụ")
def task_assign(ctx: Ctx) -> Any:
    return usecases.assign(ctx.db, ctx.user, ctx.uuid("task_id"), ctx.body(AssignTaskRequest))


@reg.command("TASK_REASSIGN", "Giao lại nhiệm vụ")
def task_reassign(ctx: Ctx) -> Any:
    return usecases.reassign(ctx.db, ctx.user, ctx.uuid("task_id"), ctx.body(ReassignTaskRequest))


@reg.command("TASK_PRIORITY", "Đổi mức ưu tiên")
def task_priority(ctx: Ctx) -> Any:
    return usecases.update_priority(
        ctx.db, ctx.user, ctx.uuid("task_id"), ctx.body(UpdateTaskPriorityRequest)
    )


@reg.command("TASK_ACCEPT", "Nhận việc")
def task_accept(ctx: Ctx) -> Any:
    return usecases.accept(ctx.db, ctx.user, ctx.uuid("task_id"), ctx.body(AcceptTaskRequest))


@reg.command("TASK_REJECT", "Từ chối việc")
def task_reject(ctx: Ctx) -> Any:
    return usecases.reject(ctx.db, ctx.user, ctx.uuid("task_id"), ctx.body(RejectTaskRequest))


@reg.command("TASK_COMPLETE", "Hoàn thành việc")
def task_complete(ctx: Ctx) -> Any:
    return usecases.complete(ctx.db, ctx.user, ctx.uuid("task_id"), ctx.body(CompleteTaskRequest))


@reg.command("TASK_CANCEL", "Hủy nhiệm vụ")
def task_cancel(ctx: Ctx) -> Any:
    return usecases.cancel(ctx.db, ctx.user, ctx.uuid("task_id"), ctx.body(CancelTaskRequest))
