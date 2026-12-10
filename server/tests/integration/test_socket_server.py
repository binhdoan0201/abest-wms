"""Socket server chạy thật trên TCP: xác thực, phân quyền, lỗi, nhiều client, độ phủ lệnh."""

import socket
import threading
from collections.abc import Iterator

import pytest
from fastapi.routing import APIRoute

from netproto import recv_packet
from netproto.client import SocketClient
from server.socket_app.commands import _MD_HANDLERS, COMMANDS, ROUTER_MODULES
from server.tests.socket_support import running_socket_server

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


def test_every_business_function_has_a_socket_command() -> None:
    """Mọi chức năng của các phân hệ đều gọi được qua socket (không còn phải đi đường HTTP)."""
    covered = {c.handler for c in COMMANDS if c.handler is not None} | set(_MD_HANDLERS.values())
    missing = [
        f"{sorted(r.methods)[0]} {r.path}"
        for m in ROUTER_MODULES
        for r in m.router.routes
        if isinstance(r, APIRoute) and r.endpoint not in covered
    ]
    assert missing == []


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


def test_wrong_password_is_rejected(addr: tuple[str, int]) -> None:
    with _client(addr) as c:
        res = c.login("thukho", "sai-mat-khau")
    assert not res["ok"] and res["status"] == 401


def test_permissions_and_admin_block_are_enforced(addr: tuple[str, int]) -> None:
    with _client(addr, "nv_soan") as soan:
        res = soan.request("GRN_LIST")
    assert (res["status"], res["error"]["code"]) == (403, "FORBIDDEN")
    with _client(addr, "admin") as admin:
        assert admin.request("PO_LIST")["error"]["code"] == "FORBIDDEN"
        assert admin.request("MD_LIST", {"resource": "warehouses"})["ok"]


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
