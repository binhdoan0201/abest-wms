"""Bảng lệnh của socket server: tên lệnh -> hàm xử lý nghiệp vụ của từng phân hệ.

Client gửi gói tin ``{"cmd": "GRN_SUBMIT", "data": {...}}``; bộ phân loại tra bảng này để
gọi đúng hàm. Tham số định danh (``grn_id``, ``order_id``...) và tham số lọc nằm thẳng trong
``data``; thân yêu cầu (nếu có) nằm ở ``data.body``. Trường dữ liệu của từng lệnh giống mô tả
trong ``docs/api/<phân hệ>.md``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi.routing import APIRoute

from server.app.core.exceptions import BusinessError
from server.app.modules.approvals import routers as approvals
from server.app.modules.auth import routers as auth
from server.app.modules.cycle_count import routers as cycle_count
from server.app.modules.dashboard import routers as dashboard
from server.app.modules.inbound import routers as inbound
from server.app.modules.integrations import routers as integrations
from server.app.modules.inventory import routers as inventory
from server.app.modules.master_data import routers as master_data
from server.app.modules.outbound import routers as outbound
from server.app.modules.tasks import routers as tasks
from server.socket_app.dispatcher import Command, Handler

ROUTER_MODULES = (
    approvals,
    auth,
    cycle_count,
    dashboard,
    inbound,
    integrations,
    inventory,
    master_data,
    outbound,
    tasks,
)

# Hàm xử lý -> khai báo gốc, để lấy mã trạng thái thành công (200, 201...)
_ROUTES: dict[Any, APIRoute] = {
    r.endpoint: r for m in ROUTER_MODULES for r in m.router.routes if isinstance(r, APIRoute)
}

# Dữ liệu nguồn: 11 danh mục cùng một bộ 5 thao tác
MD_RESOURCES = tuple(master_data.MASTER_DATA_RESOURCES)
_MD_OPS = {
    "MD_LIST": ("GET", "/{res}"),
    "MD_GET": ("GET", "/{res}/{{item_id}}"),
    "MD_CREATE": ("POST", "/{res}"),
    "MD_UPDATE": ("PATCH", "/{res}/{{item_id}}"),
    "MD_DEACTIVATE": ("POST", "/{res}/{{item_id}}/deactivate"),
}
_MD_HANDLERS: dict[tuple[str, str], Handler] = {}
for _r in master_data.router.routes:
    if not isinstance(_r, APIRoute):
        continue
    for _op, (_method, _pattern) in _MD_OPS.items():
        for _res in MD_RESOURCES:
            if _method in _r.methods and _r.path == _pattern.format(res=_res):
                _MD_HANDLERS[(_op, _res)] = _r.endpoint


def _md_select(op: str) -> Callable[[dict[str, Any]], Handler]:
    def select(data: dict[str, Any]) -> Handler:
        res = str(data.get("resource") or "")
        handler = _MD_HANDLERS.get((op, res))
        if handler is None:
            raise BusinessError(
                code="VALIDATION_ERROR",
                message=f"`resource` phải là một trong: {', '.join(MD_RESOURCES)}",
                http_status=422,
                details={"errors": [f"resource: không hỗ trợ '{res}'"]},
            )
        return handler

    return select


def _cmd(name: str, group: str, handler: Handler, summary: str, file_body: bool = False) -> Command:
    route = _ROUTES.get(handler)
    status = route.status_code if route is not None and route.status_code else 200
    return Command(
        name=name,
        group=group,
        summary=summary,
        handler=handler,
        file_body=file_body,
        status_code=status,
    )


def _md(name: str, summary: str) -> Command:
    status = 201 if name == "MD_CREATE" else 200
    return Command(
        name=name,
        group="Dữ liệu nguồn",
        summary=summary,
        select=_md_select(name),
        status_code=status,
    )


AUTH = "Xác thực"
INB = "Nhập kho"
OUT = "Xuất kho"
CC = "Kiểm kê"
APR = "Phê duyệt"
TSK = "Nhiệm vụ"
INV = "Tồn kho"
DSH = "Tổng quan"
ERP = "Tích hợp ERP/TMS"
MD = "Dữ liệu nguồn"

COMMANDS: list[Command] = [
    # Xác thực
    _cmd("LOGIN", AUTH, auth.login, "Đăng nhập; phiên gắn với kết nối"),
    _cmd("ME", AUTH, auth.get_me, "Thông tin người dùng và quyền"),
    _cmd("REFRESH_TOKEN", AUTH, auth.refresh_token, "Gia hạn phiên đăng nhập"),
    _cmd("CHANGE_PASSWORD", AUTH, auth.change_password, "Đổi mật khẩu"),
    # Nhập kho
    _cmd("PO_LIST", INB, inbound.get_purchase_orders, "Danh sách đơn mua (PO)"),
    _cmd("PO_GET", INB, inbound.get_purchase_order_by_id, "Chi tiết PO"),
    _cmd("ASN_LIST", INB, inbound.get_asns, "Danh sách thông báo giao hàng (ASN)"),
    _cmd("GRN_CREATE", INB, inbound.create_grn, "Mở phiếu nhận hàng (GRN) từ PO"),
    _cmd("GRN_LIST", INB, inbound.get_grns, "Danh sách phiếu nhận hàng"),
    _cmd("GRN_GET", INB, inbound.get_grn_by_id, "Chi tiết GRN (đếm mù ẩn số chứng từ)"),
    _cmd("GRN_ADD_LINE", INB, inbound.add_grn_line, "Ghi số đếm một dòng hàng"),
    _cmd("GRN_SUBMIT", INB, inbound.submit_grn, "Chốt đếm, xác định tầng phê duyệt"),
    _cmd("GRN_RECOUNT", INB, inbound.recount_grn, "Đếm lại (người khác người đếm trước)"),
    _cmd("GRN_COMPLETE", INB, inbound.complete_grn, "Hoàn tất nhập tồn, tạo pallet"),
    _cmd("PUTAWAY_SUGGEST", INB, inbound.suggest_putaway_location, "Gợi ý vị trí cất pallet"),
    _cmd("PUTAWAY_CONFIRM", INB, inbound.confirm_pallet_putaway, "Xác nhận cất pallet"),
    # Xuất kho
    _cmd("SO_LIST", OUT, outbound.get_outbound_orders, "Danh sách đơn xuất"),
    _cmd("SO_GET", OUT, outbound.get_outbound_order_by_id, "Chi tiết đơn xuất"),
    _cmd("SO_ALLOCATE", OUT, outbound.allocate_outbound_order, "Cấp phát tồn (FEFO/FIFO)"),
    _cmd("PICK_CREATE", OUT, outbound.create_pick_session, "Tạo phiên soạn hàng, giao người soạn"),
    _cmd("PICK_GET", OUT, outbound.get_pick_session_by_id, "Chi tiết phiên soạn"),
    _cmd("PICK_CONFIRM_LINE", OUT, outbound.confirm_pick_line, "Xác nhận soạn một dòng"),
    _cmd("PICK_EXCEPTION", OUT, outbound.report_pick_line_exception, "Báo ngoại lệ khi soạn"),
    _cmd("PACKAGE_CREATE", OUT, outbound.create_package, "Tạo kiện đóng gói"),
    _cmd("GI_CREATE", OUT, outbound.create_goods_issue, "Lập phiếu xuất (GI), xin vận đơn TMS"),
    _cmd("GI_CONFIRM", OUT, outbound.confirm_goods_issue, "Xác nhận xuất kho có chữ ký tài xế"),
    _cmd("ORDER_CHANGE_DECIDE", OUT, outbound.decide_order_change, "Chốt yêu cầu đổi/hủy đơn"),
    # Kiểm kê
    _cmd("CC_CREATE", CC, cycle_count.create_cycle_count, "Tạo phiếu kiểm kê, khóa vị trí"),
    _cmd("CC_LIST", CC, cycle_count.get_cycle_counts, "Danh sách phiếu kiểm kê"),
    _cmd("CC_GET", CC, cycle_count.get_cycle_count_by_id, "Chi tiết phiếu (đếm mù)"),
    _cmd("CC_COUNT_LINE", CC, cycle_count.record_line_count, "Ghi số đếm một dòng"),
    _cmd("CC_RECOUNT_LINE", CC, cycle_count.record_line_recount, "Đếm lại một dòng"),
    _cmd("CC_CLOSE", CC, cycle_count.close_cycle_count, "Đóng phiếu, ghi điều chỉnh tồn"),
    # Phê duyệt
    _cmd("APPROVAL_LIST", APR, approvals.list_approvals, "Hàng chờ phê duyệt"),
    _cmd("APPROVAL_GET", APR, approvals.get_approval_detail, "Hồ sơ phê duyệt, bảng đối chiếu"),
    _cmd("APPROVAL_UNLOCK", APR, approvals.unlock_approval, "Nhả khóa xem hồ sơ"),
    _cmd("APPROVAL_APPROVE", APR, approvals.approve_request, "Duyệt"),
    _cmd("APPROVAL_REJECT", APR, approvals.reject_request, "Từ chối"),
    _cmd("APPROVAL_REQUEST_INFO", APR, approvals.request_more_info, "Yêu cầu bổ sung, đếm lại"),
    _cmd("APPROVAL_ESCALATE", APR, approvals.escalate_to_next_tier, "Chuyển lên tầng trên"),
    _cmd("APPROVAL_ESCALATE_EXPIRED", APR, approvals.escalate_expired, "Chuyển tầng hồ sơ quá hạn"),
    _cmd("STOCK_ADJ_PROPOSE", APR, approvals.propose_stock_adjustment, "Đề xuất điều chỉnh tồn"),
    # Nhiệm vụ
    _cmd("TASK_LIST", TSK, tasks.get_tasks, "Danh sách nhiệm vụ (của tôi hoặc toàn kho)"),
    _cmd("TASK_GET", TSK, tasks.get_task_detail, "Chi tiết nhiệm vụ"),
    _cmd("TASK_CREATE", TSK, tasks.create_task_endpoint, "Tạo nhiệm vụ"),
    _cmd("TASK_AUTO_ASSIGN", TSK, tasks.auto_assign_tasks_endpoint, "Tự động giao hàng đợi"),
    _cmd("TASK_ASSIGN", TSK, tasks.assign_task_endpoint, "Giao nhiệm vụ"),
    _cmd("TASK_REASSIGN", TSK, tasks.reassign_task_endpoint, "Giao lại nhiệm vụ"),
    _cmd("TASK_PRIORITY", TSK, tasks.update_task_priority_endpoint, "Đổi mức ưu tiên"),
    _cmd("TASK_ACCEPT", TSK, tasks.accept_task_endpoint, "Nhận việc"),
    _cmd("TASK_REJECT", TSK, tasks.reject_task_endpoint, "Từ chối việc"),
    _cmd("TASK_COMPLETE", TSK, tasks.complete_task_endpoint, "Hoàn thành việc"),
    _cmd("TASK_CANCEL", TSK, tasks.cancel_task_endpoint, "Hủy nhiệm vụ"),
    # Tồn kho
    _cmd("INV_BALANCES", INV, inventory.get_balances, "Số dư tồn theo SKU, vị trí, lô"),
    _cmd("INV_TRANSACTIONS", INV, inventory.get_transactions, "Lịch sử biến động tồn"),
    _cmd("LOT_LIST", INV, inventory.get_lots, "Danh sách lô, hạn dùng"),
    _cmd("PALLET_LIST", INV, inventory.get_pallets, "Danh sách pallet"),
    _cmd("PALLET_GET", INV, inventory.get_pallet_detail, "Chi tiết pallet"),
    _cmd("LOCATION_STOCK", INV, inventory.get_location_stock, "Tồn tại một vị trí"),
    # Tổng quan
    _cmd("DASH_TASKS", DSH, dashboard.get_dashboard_tasks, "Chỉ số nhiệm vụ"),
    _cmd("DASH_INVENTORY", DSH, dashboard.get_dashboard_inventory, "Chỉ số tồn kho, cảnh báo"),
    _cmd("DASH_ORDERS", DSH, dashboard.get_dashboard_orders, "Chỉ số đơn nhập, xuất hôm nay"),
    # Tích hợp ERP/TMS: ERP gửi chứng từ dạng file JSON kèm gói tin
    _cmd(
        "ERP_PUSH_PO",
        ERP,
        integrations.erp_push_purchase_order,
        "ERP gửi đơn mua (file JSON)",
        file_body=True,
    ),
    _cmd("ERP_PUSH_ASN", ERP, integrations.erp_push_asn, "ERP gửi ASN (file JSON)", file_body=True),
    _cmd(
        "ERP_PUSH_SO",
        ERP,
        integrations.erp_push_outbound_order,
        "ERP gửi đơn xuất (file JSON)",
        file_body=True,
    ),
    _cmd(
        "ERP_CHANGE_SO",
        ERP,
        integrations.erp_change_outbound_order,
        "ERP gửi yêu cầu đổi/hủy đơn (file JSON)",
        file_body=True,
    ),
    _cmd("SYNC_LOG_LIST", ERP, integrations.get_sync_logs, "Nhật ký đồng bộ"),
    _cmd("SYNC_LOG_PROCESS", ERP, integrations.process_sync_logs, "Chạy hàng đợi gửi ERP"),
    _cmd("SYNC_LOG_RETRY", ERP, integrations.retry_sync_log, "Gửi lại một dòng"),
    _cmd("SYNC_LOG_RESOLVE", ERP, integrations.resolve_sync_log, "Đánh dấu đã xử lý tay"),
    _cmd(
        "MOCK_FAILURES_SET",
        ERP,
        integrations.configure_mock_failures,
        "Cài lỗi giả lập ERP/TMS (biến thể demo)",
    ),
    # Dữ liệu nguồn
    _md("MD_LIST", "Danh sách một danh mục (data.resource)"),
    _md("MD_GET", "Chi tiết một bản ghi danh mục"),
    _md("MD_CREATE", "Thêm bản ghi danh mục"),
    _md("MD_UPDATE", "Sửa bản ghi danh mục"),
    _md("MD_DEACTIVATE", "Ngừng dùng bản ghi danh mục"),
    _cmd("WAREHOUSE_CONFIG_GET", MD, master_data.get_warehouse_config_endpoint, "Tham số vận hành"),
    _cmd(
        "WAREHOUSE_CONFIG_SET",
        MD,
        master_data.update_warehouse_config_endpoint,
        "Sửa tham số vận hành",
    ),
    _cmd("USER_LIST", MD, master_data.list_users_route, "Danh sách người dùng"),
    _cmd("USER_GET", MD, master_data.get_user_route, "Chi tiết người dùng"),
    _cmd("USER_CREATE", MD, master_data.create_user_route, "Tạo người dùng"),
    _cmd("USER_UPDATE", MD, master_data.update_user_route, "Sửa người dùng"),
    _cmd("USER_DEACTIVATE", MD, master_data.deactivate_user_route, "Khóa người dùng"),
    _cmd("USER_RESET_PASSWORD", MD, master_data.reset_user_password_route, "Đặt lại mật khẩu"),
    _cmd("ROLE_LIST", MD, master_data.list_roles_route, "Danh sách vai trò"),
    _cmd("ROLE_GET", MD, master_data.get_role_route, "Chi tiết vai trò"),
    _cmd("ROLE_CREATE", MD, master_data.create_role_route, "Tạo vai trò (chưa hỗ trợ)"),
    _cmd("ROLE_UPDATE", MD, master_data.update_role_route, "Sửa vai trò (chưa hỗ trợ)"),
    _cmd("ROLE_DEACTIVATE", MD, master_data.deactivate_role_route, "Ngừng vai trò (chưa hỗ trợ)"),
]
