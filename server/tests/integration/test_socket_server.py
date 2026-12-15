"""Socket server chạy thật trên TCP: xác thực, phân quyền, lỗi, nhiều client, độ phủ lệnh."""

import importlib
import socket
import subprocess
import sys
import threading
from collections.abc import Iterator

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import text

from netproto import recv_packet
from netproto.client import SocketClient
from server.app.core.database import SessionLocal
from server.app.modules.master_data.resources import MASTER_DATA_RESOURCES
from server.socket_app.commands import COMMANDS
from server.tests.socket_support import db_outage, running_socket_server

PASSWORD = "Demo@123456"


@pytest.fixture(scope="module")
def addr() -> Iterator[tuple[str, int]]:
    with running_socket_server() as address:
        yield address


def _client(addr: tuple[str, int], username: str | None = None) -> SocketClient:
    c = SocketClient(*addr, timeout=10)
    c.connect()
    if username:
        res = c.login(username, PASSWORD)
        assert res["ok"], res
    return c


# Endpoint bản web → lệnh socket tương ứng. Hai bản gọi chung tầng nghiệp vụ; bảng này giữ cho
# mọi chức năng của bản web đều có lệnh socket.
WEB_TO_SOCKET = {
    "POST /auth/login": "LOGIN",
    "GET /auth/me": "ME",
    "POST /auth/refresh": "REFRESH_TOKEN",
    "POST /auth/change-password": "CHANGE_PASSWORD",
    "GET /auth/audit-logs": "AUDIT_LIST",
    "GET /purchase-orders": "PO_LIST",
    "GET /purchase-orders/{po_id}": "PO_GET",
    "GET /asns": "ASN_LIST",
    "POST /grns": "GRN_CREATE",
    "GET /grns": "GRN_LIST",
    "GET /grns/{grn_id}": "GRN_GET",
    "POST /grns/{grn_id}/lines": "GRN_ADD_LINE",
    "POST /grns/{grn_id}/submit": "GRN_SUBMIT",
    "POST /grns/{grn_id}/recount": "GRN_RECOUNT",
    "POST /grns/{grn_id}/complete": "GRN_COMPLETE",
    "POST /putaway/suggest": "PUTAWAY_SUGGEST",
    "POST /pallets/{pallet_id}/putaway": "PUTAWAY_CONFIRM",
    "GET /outbound-orders": "SO_LIST",
    "GET /outbound-orders/{order_id}": "SO_GET",
    "POST /outbound-orders/{order_id}/allocate": "SO_ALLOCATE",
    "POST /pick-sessions": "PICK_CREATE",
    "GET /pick-sessions/{pick_session_id}": "PICK_GET",
    "POST /pick-sessions/{pick_session_id}/lines/{pick_line_id}/confirm": "PICK_CONFIRM_LINE",
    "POST /pick-sessions/{pick_session_id}/lines/{pick_line_id}/exception": "PICK_EXCEPTION",
    "POST /outbound-orders/{order_id}/packages": "PACKAGE_CREATE",
    "POST /goods-issues": "GI_CREATE",
    "POST /goods-issues/{gi_id}/confirm": "GI_CONFIRM",
    "POST /order-changes/{request_id}/decide": "ORDER_CHANGE_DECIDE",
    "POST /cycle-counts": "CC_CREATE",
    "GET /cycle-counts": "CC_LIST",
    "GET /cycle-counts/{count_sheet_id}": "CC_GET",
    "POST /cycle-counts/{count_sheet_id}/lines/{line_id}/count": "CC_COUNT_LINE",
    "POST /cycle-counts/{count_sheet_id}/lines/{line_id}/recount": "CC_RECOUNT_LINE",
    "POST /cycle-counts/{count_sheet_id}/close": "CC_CLOSE",
    "GET /approvals": "APPROVAL_LIST",
    "GET /approvals/{approval_id}": "APPROVAL_GET",
    "POST /approvals/{approval_id}/unlock": "APPROVAL_UNLOCK",
    "POST /approvals/{approval_id}/approve": "APPROVAL_APPROVE",
    "POST /approvals/{approval_id}/reject": "APPROVAL_REJECT",
    "POST /approvals/{approval_id}/request-info": "APPROVAL_REQUEST_INFO",
    "POST /approvals/{approval_id}/escalate": "APPROVAL_ESCALATE",
    "POST /approvals/escalate-expired": "APPROVAL_ESCALATE_EXPIRED",
    "POST /approvals/stock-adjustments": "STOCK_ADJ_PROPOSE",
    "GET /tasks": "TASK_LIST",
    "GET /tasks/{task_id}": "TASK_GET",
    "POST /tasks": "TASK_CREATE",
    "POST /tasks/auto-assign": "TASK_AUTO_ASSIGN",
    "POST /tasks/{task_id}/assign": "TASK_ASSIGN",
    "POST /tasks/{task_id}/reassign": "TASK_REASSIGN",
    "POST /tasks/{task_id}/priority": "TASK_PRIORITY",
    "POST /tasks/{task_id}/accept": "TASK_ACCEPT",
    "POST /tasks/{task_id}/reject": "TASK_REJECT",
    "POST /tasks/{task_id}/complete": "TASK_COMPLETE",
    "POST /tasks/{task_id}/cancel": "TASK_CANCEL",
    "GET /inventory/balances": "INV_BALANCES",
    "GET /inventory/transactions": "INV_TRANSACTIONS",
    "GET /lots": "LOT_LIST",
    "GET /pallets": "PALLET_LIST",
    "GET /pallets/{pallet_id}": "PALLET_GET",
    "GET /locations/{location_id}/stock": "LOCATION_STOCK",
    "GET /dashboard/tasks": "DASH_TASKS",
    "GET /dashboard/inventory": "DASH_INVENTORY",
    "GET /dashboard/orders": "DASH_ORDERS",
    "POST /integrations/erp/purchase-orders": "ERP_PUSH_PO",
    "POST /integrations/erp/asns": "ERP_PUSH_ASN",
    "POST /integrations/erp/outbound-orders": "ERP_PUSH_SO",
    "POST /integrations/erp/outbound-orders/{order_id}/changes": "ERP_CHANGE_SO",
    "GET /integrations/sync-logs": "SYNC_LOG_LIST",
    "POST /integrations/sync-logs/process": "SYNC_LOG_PROCESS",
    "POST /integrations/sync-logs/{sync_id}/retry": "SYNC_LOG_RETRY",
    "POST /integrations/sync-logs/{sync_id}/resolve": "SYNC_LOG_RESOLVE",
    "POST /integrations/mock/failures": "MOCK_FAILURES_SET",
    "GET /warehouses/{warehouse_id}/config": "WAREHOUSE_CONFIG_GET",
    "PATCH /warehouses/{warehouse_id}/config": "WAREHOUSE_CONFIG_SET",
    "GET /users": "USER_LIST",
    "GET /users/{user_id}": "USER_GET",
    "POST /users": "USER_CREATE",
    "PATCH /users/{user_id}": "USER_UPDATE",
    "POST /users/{user_id}/deactivate": "USER_DEACTIVATE",
    "POST /users/{user_id}/reset-password": "USER_RESET_PASSWORD",
    "GET /roles": "ROLE_LIST",
    "GET /roles/{item_id}": "ROLE_GET",
    "POST /roles": "ROLE_CREATE",
    "PATCH /roles/{item_id}": "ROLE_UPDATE",
    "POST /roles/{item_id}/deactivate": "ROLE_DEACTIVATE",
}
MD_ROUTES = {
    "GET /{res}": "MD_LIST",
    "GET /{res}/{item_id}": "MD_GET",
    "POST /{res}": "MD_CREATE",
    "PATCH /{res}/{item_id}": "MD_UPDATE",
    "POST /{res}/{item_id}/deactivate": "MD_DEACTIVATE",
}
WEB_MODULES = (
    "approvals",
    "auth",
    "cycle_count",
    "dashboard",
    "inbound",
    "integrations",
    "inventory",
    "master_data",
    "outbound",
    "tasks",
)


def _web_routes() -> list[str]:
    routes: list[str] = []
    for name in WEB_MODULES:
        module = importlib.import_module(f"server.app.modules.{name}.routers")
        for r in module.router.routes:
            if isinstance(r, APIRoute):
                routes.extend(f"{m} {r.path}" for m in sorted(r.methods))
    return routes


def test_every_business_function_has_a_socket_command() -> None:
    """Mọi chức năng của các phân hệ đều gọi được qua socket (không còn phải đi đường HTTP)."""
    expected = dict(WEB_TO_SOCKET)
    for res in MASTER_DATA_RESOURCES:
        for pattern, cmd in MD_ROUTES.items():
            expected[pattern.format(res=res, item_id="{item_id}")] = cmd
    names = {c.name for c in COMMANDS}
    missing = [route for route in _web_routes() if expected.get(route) not in names]
    assert missing == []
    assert set(expected.values()) <= names


def test_socket_server_does_not_load_fastapi() -> None:
    """Socket server chạy độc lập: không nạp FastAPI, Starlette hay máy chủ HTTP nào."""
    code = (
        "import sys, server.socket_app, server.socket_app.__main__; "
        "web = [m for m in sys.modules if m.split('.')[0] in "
        "('fastapi', 'starlette', 'uvicorn', 'httpx', 'jinja2')]; "
        "print(','.join(sorted(web)))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True, timeout=60
    )
    assert out.stdout.strip() == ""


def test_ping_and_help_without_login(addr: tuple[str, int]) -> None:
    with _client(addr) as c:
        assert c.request("PING")["data"]["pong"] is True
        names = {item["cmd"] for item in c.request("HELP")["data"]}
    assert {"LOGIN", "GRN_SUBMIT", "ERP_PUSH_PO", "MD_LIST", "PING"} <= names


def test_business_command_requires_login(addr: tuple[str, int]) -> None:
    with _client(addr) as c:
        res = c.request("GRN_LIST")
    assert (res["ok"], res["status"], res["error"]["code"]) == (False, 401, "AUTH_REQUIRED")


def test_login_binds_session_to_connection_and_logout_clears_it(addr: tuple[str, int]) -> None:
    with _client(addr, "thukho") as c:
        me = c.request("ME")
        assert me["ok"] and me["data"]["username"] == "thukho"
        assert c.request("APPROVAL_LIST")["ok"]
        c.request("LOGOUT")
        assert c.request("ME")["error"]["code"] == "AUTH_REQUIRED"
    with _client(addr) as other:  # kết nối khác không dùng chung phiên
        assert other.request("ME")["error"]["code"] == "AUTH_REQUIRED"


def _failed_login_state(username: str) -> tuple[int, int]:
    """(failed_login_attempts, số dòng audit LOGIN_FAILED) của tài khoản, đọc từ CSDL."""
    with SessionLocal() as db:
        row = db.execute(
            text(
                """
                SELECT u.failed_login_attempts,
                       (SELECT COUNT(*) FROM audit_logs a
                         WHERE a.action_code = 'LOGIN_FAILED' AND a.actor_user_id = u.user_id)
                FROM users u WHERE u.username = :username
                """
            ),
            {"username": username},
        ).one()
    return int(row[0]), int(row[1])


def test_wrong_password_is_rejected(addr: tuple[str, int]) -> None:
    attempts_before, audits_before = _failed_login_state("thukho")
    with _client(addr) as c:
        res = c.login("thukho", "sai-mat-khau")
    assert not res["ok"] and res["status"] == 401
    assert res["error"]["code"] == "AUTH_INVALID_CREDENTIALS"
    # Gói tin bị rollback vì lỗi 401, nhưng lần sai vẫn được ghi nhận
    assert _failed_login_state("thukho") == (attempts_before + 1, audits_before + 1)

    with _client(addr, "thukho"):  # đăng nhập đúng: đếm lần sai về 0
        pass
    assert _failed_login_state("thukho") == (0, audits_before + 1)


def test_permissions_and_admin_block_are_enforced(addr: tuple[str, int]) -> None:
    with _client(addr, "nv_soan") as soan:
        res = soan.request("GRN_LIST")
    assert (res["status"], res["error"]["code"]) == (403, "FORBIDDEN")
    with _client(addr, "admin") as admin:
        assert admin.request("PO_LIST")["error"]["code"] == "FORBIDDEN"
        assert admin.request("MD_LIST", {"resource": "warehouses"})["ok"]
        # admin xem được Tổng quan (QL-8.1, chỉ đọc), nhưng không xem được tồn kho chi tiết
        assert admin.request("DASH_INVENTORY")["ok"]
        assert admin.request("INV_BALANCES")["error"]["code"] == "FORBIDDEN"


def test_validation_unknown_command_and_bad_resource(addr: tuple[str, int]) -> None:
    with _client(addr, "thukho") as c:
        bad_id = c.request("GRN_GET", {"grn_id": "khong-phai-uuid"})
        missing = c.request("GRN_GET")
        unknown = c.request("KHONG_CO")
        bad_res = c.request("MD_LIST", {"resource": "khong-co"})
        bad_body = c.request("GRN_CREATE", {"body": {"po_id": 123}})
    assert (bad_id["status"], bad_id["error"]["code"]) == (422, "VALIDATION_ERROR")
    assert missing["status"] == 422 and "grn_id" in missing["error"]["message"]
    assert (unknown["status"], unknown["error"]["code"]) == (404, "UNKNOWN_COMMAND")
    assert bad_res["status"] == 422
    assert bad_body["status"] == 422 and bad_body["error"]["details"]["errors"]


def test_query_alias_and_filters_are_passed(addr: tuple[str, int]) -> None:
    with _client(addr, "thukho") as c:
        by_alias = c.request("SO_LIST", {"status": "SHIPPED", "page_size": 5})
        by_name = c.request("SO_LIST", {"status_filter": "SHIPPED", "page_size": 5})
    assert by_alias["ok"] and by_name["ok"]
    assert all(o["status"] == "SHIPPED" for o in by_alias["data"])
    assert by_alias["meta"]["page_size"] == 5


def test_garbage_bytes_get_protocol_error_then_close(addr: tuple[str, int]) -> None:
    with socket.create_connection(addr, timeout=5) as raw:
        raw.sendall(b"\x00\x00\x00\x05khong")
        reply = recv_packet(raw)
        assert reply.header["error"]["code"] == "PROTOCOL_ERROR"
        assert raw.recv(1) == b"", "server đóng kết nối sau gói hỏng"
    with _client(addr) as c:  # server vẫn phục vụ client khác
        assert c.request("PING")["ok"]


def test_many_clients_are_served_concurrently_without_mixing_sessions(
    addr: tuple[str, int],
) -> None:
    """8 client cùng lúc, mỗi client một luồng phục vụ; phiên đăng nhập không lẫn nhau."""
    seen: dict[str, list[str]] = {}
    lock = threading.Lock()

    def worker(username: str) -> None:
        with _client(addr, username) as c:
            names = [c.request("ME")["data"]["username"] for _ in range(5)]
        with lock:
            seen[username] = names

    users = ["thukho", "quanly", "nv_nhan", "nv_cat", "nv_soan", "nv_dongoi", "nv_kiemke", "bgd"]
    threads = [threading.Thread(target=worker, args=(u,)) for u in users]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert seen == {u: [u] * 5 for u in users}


def test_database_down_gives_503_then_recovers(addr: tuple[str, int]) -> None:
    """CSDL tắt giữa chừng: client nhận 503 DB_UNAVAILABLE, server không sập; bật lại thì chạy."""
    with _client(addr, "thukho") as c, db_outage() as outage:
        assert c.request("DASH_TASKS")["ok"]
        outage.stop()
        res = c.request("DASH_TASKS")
        assert (res["status"], res["error"]["code"]) == (503, "DB_UNAVAILABLE")
        assert c.request("PING")["ok"], "lệnh không cần CSDL vẫn chạy, kết nối còn nguyên"
        outage.start()
        assert c.request("DASH_TASKS")["ok"]


def test_non_connection_operational_error_stays_500() -> None:
    """Deadlock (có SQLSTATE) không bị nhầm là mất CSDL."""
    from sqlalchemy.exc import OperationalError

    from server.socket_app.dispatcher import db_unavailable

    class Deadlock(Exception):
        sqlstate = "40P01"

    assert not db_unavailable(OperationalError("UPDATE ...", {}, Deadlock()))
    assert db_unavailable(OperationalError("SELECT 1", {}, Exception("connection refused")))
