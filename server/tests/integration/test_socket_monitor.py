"""Màn hình theo dõi socket server: sự kiện 3 tab nhật ký và cửa sổ Tkinter."""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest

from netproto.client import SocketClient
from server.app.core.audit import add_audit_listener, create_audit_log, remove_audit_listener
from server.app.core.database import SessionLocal
from server.socket_app import create_server
from server.socket_app.events import (
    SLOW_REQUEST_MS,
    AuditEvent,
    ConnectionEvent,
    ProblemEvent,
    RequestEvent,
    ServerEvent,
    bus,
    explain_exception,
    problem_from_reply,
)
from server.tests.socket_support import running_socket_server

PASSWORD = "Demo@123456"


class Recorder:
    def __init__(self) -> None:
        self.events: list[ServerEvent] = []
        self.lock = threading.Lock()

    def __call__(self, event: ServerEvent) -> None:
        with self.lock:
            self.events.append(event)

    def of(self, kind: type) -> list[Any]:
        with self.lock:
            return [e for e in self.events if isinstance(e, kind)]

    def wait_for(self, pred: Any, timeout: float = 5) -> None:
        end = time.time() + timeout
        while time.time() < end:
            with self.lock:
                if any(pred(e) for e in self.events):
                    return
            time.sleep(0.02)
        raise AssertionError("Không thấy sự kiện mong đợi")


@pytest.fixture
def recorder() -> Iterator[Recorder]:
    rec = Recorder()
    unsubscribe = bus.subscribe(rec)
    try:
        yield rec
    finally:
        unsubscribe()


def test_server_emits_connection_request_audit_and_problem_events(recorder: Recorder) -> None:
    with running_socket_server() as addr:
        with SocketClient(*addr, timeout=10) as c:
            assert c.login("thukho", PASSWORD)["ok"]
            assert c.request("KHONG_CO_LENH")["status"] == 404
        raw = socket.create_connection(addr)
        raw.sendall(b"GET / HTTP/1.1\r\n\r\n" * 4)
        raw.settimeout(5)
        try:
            raw.recv(4096)
        finally:
            raw.close()
        recorder.wait_for(lambda e: isinstance(e, ProblemEvent))
        recorder.wait_for(
            lambda e: isinstance(e, ConnectionEvent) and e.kind == "close" and e.packets == 0
        )

    opens = [e for e in recorder.of(ConnectionEvent) if e.kind == "open"]
    closes = [e for e in recorder.of(ConnectionEvent) if e.kind == "close"]
    assert len(opens) == 2 and len(closes) == 2

    requests = recorder.of(RequestEvent)
    login = next(e for e in requests if e.cmd == "LOGIN")
    assert login.ok and login.user == "thukho"
    assert login.summary  # mô tả tiếng Việt lấy từ bảng lệnh
    assert login.request["data"]["body"]["password"] == "***"  # mật khẩu đã che
    assert login.response["data"]["access_token"] == "***"  # token đã che
    unknown = next(e for e in requests if e.cmd == "KHONG_CO_LENH")
    assert not unknown.ok and unknown.status == 404 and unknown.error_code == "UNKNOWN_COMMAND"

    audits = recorder.of(AuditEvent)
    assert any(a.action_code == "LOGIN" and a.username == "thukho" for a in audits)
    assert all(a.warehouse for a in audits if a.action_code == "LOGIN")

    protocol = recorder.of(ProblemEvent)
    assert protocol[0].source == "Giao thức" and protocol[0].level == "WARNING"


def test_audit_listener_only_sees_committed_rows() -> None:
    seen: list[dict[str, Any]] = []
    add_audit_listener(seen.append)
    try:
        db = SessionLocal()
        try:
            create_audit_log(db, action_code="TEST_ROLLBACK", entity_name="users")
            db.rollback()
            assert seen == []

            create_audit_log(
                db,
                action_code="TEST_COMMIT",
                entity_name="users",
                new_values={"password": "bi-mat", "status": "ACTIVE"},
            )
            assert seen == []  # chưa commit thì chưa báo
            db.commit()
        finally:
            db.close()
    finally:
        remove_audit_listener(seen.append)
    assert [e["action_code"] for e in seen] == ["TEST_COMMIT"]
    assert seen[0]["username"] is None and seen[0]["audit_id"] > 0


def test_problem_explanations() -> None:
    source, what, todo = explain_exception(
        "OperationalError", "sqlalchemy.exc", "connection refused"
    )
    assert source == "CSDL" and "PostgreSQL" in what and todo
    assert explain_exception("IntegrityError", "sqlalchemy.exc", "duplicate key")[0] == "CSDL"
    assert explain_exception("KeyError", "builtins", "'x'")[0] == "Xử lý lệnh"

    crash = problem_from_reply(
        cmd="GRN_LIST",
        user="an",
        peer=("10.0.0.5", 5000),
        conn_no=3,
        status=500,
        elapsed_ms=12,
        extra={
            "exception": {
                "type": "OperationalError",
                "module": "sqlalchemy.exc",
                "message": "connection refused",
                "traceback": "Traceback...\nOperationalError",
            }
        },
    )
    assert len(crash) == 1 and crash[0].level == "ERROR" and crash[0].source == "CSDL"
    assert "Traceback" in crash[0].detail

    slow = problem_from_reply(
        cmd="GRN_LIST",
        user="an",
        peer=("10.0.0.5", 5000),
        conn_no=3,
        status=200,
        elapsed_ms=SLOW_REQUEST_MS + 500,
        extra={},
    )
    assert [p.source for p in slow] == ["Hiệu năng"]
    assert (
        problem_from_reply(
            cmd="PING", user=None, peer=("x", 1), conn_no=1, status=200, elapsed_ms=3, extra={}
        )
        == []
    )


def test_unsubscribe_turns_bus_off() -> None:
    rec = Recorder()
    unsubscribe = bus.subscribe(rec)
    assert bus.active
    unsubscribe()
    assert not bus.active


# ---------------------------------------------------------------------- cửa sổ Tkinter
@pytest.fixture
def monitor() -> Iterator[Any]:
    tk = pytest.importorskip("tkinter")
    from server.socket_app.gui import ServerMonitor

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Không có màn hình để mở Tkinter")
    root.withdraw()
    server = create_server("127.0.0.1", 0)
    mon = ServerMonitor(root, server, addresses=["127.0.0.1"], db_label="test@localhost")
    try:
        yield mon
    finally:
        mon.close()
        server.server_close()


def _request(cmd: str, status: int, user: str | None = "an", conn_no: int = 1) -> RequestEvent:
    ok = status < 400
    return RequestEvent(
        conn_no=conn_no,
        peer=("10.0.0.5", 5000),
        user=user,
        cmd=cmd,
        summary="Danh sách phiếu nhận hàng",
        status=status,
        ok=ok,
        error_code=None if ok else "STOCK_INSUFFICIENT",
        error_message=None if ok else "Tồn kho không đủ",
        size_in=120,
        size_out=900,
        file=None,
        elapsed_ms=15,
        request={"cmd": cmd, "token": "***"},
        response={"ok": ok, "status": status},
    )


def test_monitor_routes_events_to_tabs(monitor: Any) -> None:
    monitor.handle(ConnectionEvent("open", 1, ("10.0.0.5", 5000), 1))
    monitor.handle(_request("LOGIN", 200))
    monitor.handle(_request("GDN_CREATE", 409))
    monitor.handle(
        ProblemEvent(
            level="ERROR", source="CSDL", title="Mất kết nối CSDL", what="x", todo="y", cmd="A"
        )
    )
    monitor.handle(
        AuditEvent(
            audit_id=1,
            action_code="INVENTORY_MOVEMENT",
            entity_name="pallets",
            entity_id=None,
            username="an",
            full_name="Nguyễn An",
            warehouse="WH01",
            ip_address="10.0.0.5",
            reauth_verified=False,
            delegated=False,
            old_values={"qty": 120},
            new_values={"qty": 100},
        )
    )
    monitor._refresh_counts()
    monitor._refresh_clients()

    assert len(monitor.requests.rows) == 3
    assert monitor.requests.rows[2].tag == "warn"  # 409: lỗi phía nghiệp vụ, tô cam
    assert monitor.connections[1]["user"] == "an"
    assert monitor.client_tree.set("1", "user") == "an"
    assert monitor.problems.unresolved == 1
    assert "1 mới" in monitor.notebook.tab(monitor.problems, "text")
    assert monitor.audit_today == 1 and monitor.audits.rows[0].tag == "stock"

    # Lọc "Có lỗi" ở tab 1 chỉ còn dòng 409
    monitor.requests.filter.set("err")
    monitor.requests.refilter()
    assert len(monitor.requests.tree.get_children()) == 1

    # Chi tiết audit hiện giá trị cũ → mới
    detail = "".join(t for t, _ in monitor.audits.render_detail(monitor.audits.rows[0]))
    assert "qty" in detail and "120" in detail and "100" in detail

    # Đánh dấu đã xử lý → hết sự cố mới
    monitor.problems.tree.selection_set(monitor.problems.rows[0].iid)
    monitor.problems.resolve_selected()
    assert monitor.problems.unresolved == 0
    assert monitor.notebook.tab(monitor.problems, "text") == "Sự cố & CSDL"

    # Dừng cuộn: dòng mới được giữ lại, chưa chèn vào bảng
    monitor.requests.filter.set("all")
    monitor.requests.refilter()
    monitor.requests.paused.set(True)
    shown = len(monitor.requests.tree.get_children())
    monitor.handle(_request("PING", 200))
    assert len(monitor.requests.tree.get_children()) == shown
    monitor.requests.paused.set(False)
    monitor.requests._toggle_pause()
    assert len(monitor.requests.tree.get_children()) == shown + 1

    monitor.handle(ConnectionEvent("close", 1, ("10.0.0.5", 5000), 0, 3, "client đóng kết nối"))
    assert monitor.connections == {}
