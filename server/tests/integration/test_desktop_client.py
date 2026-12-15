"""Client desktop: lớp mạng chạy nền, menu theo vai trò, che mật khẩu, màn hình mở qua socket."""

from __future__ import annotations

import gc
import time
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from client.app.core.auth_guard import HOME_BY_ROLE as WEB_HOME
from client.app.core.auth_guard import build_user_menu
from desktop.menu import home_screen, visible_menu
from desktop.net import NETWORK_ERROR, NetWorker
from netproto.client import Exchange, SocketClient
from server.tests.socket_support import running_socket_server

PASSWORD = "Demo@123456"
ROLES = (
    "bgd",
    "quanly",
    "thukho",
    "nv_nhan",
    "nv_cat",
    "nv_soan",
    "nv_dongoi",
    "nv_kiemke",
    "admin",
)
WEB_PATH_TO_SCREEN = {
    "/dashboard": "dashboard",
    "/master-data": "master_data",
    "/approvals": "approvals",
    "/inbound": "inbound",
    "/outbound/picking": "outbound",
    "/outbound/packing": "outbound",
    "/cycle-count": "cycle_count",
}


@pytest.fixture(scope="module")
def addr() -> Iterator[tuple[str, int]]:
    with running_socket_server() as address:
        yield address


@pytest.fixture(scope="module")
def users(addr: tuple[str, int]) -> dict[str, dict[str, Any]]:
    result = {}
    for name in ROLES:
        with SocketClient(*addr, timeout=10) as c:
            res = c.login(name, PASSWORD)
            assert res["ok"], res
            result[name] = res["data"]["user"]
    return result


def _wait(worker: NetWorker, cond: Callable[[], bool], timeout: float = 10) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        worker.pump()
        if cond():
            return
        time.sleep(0.01)
    raise AssertionError("hết thời gian chờ kết quả từ luồng mạng")


# ---------------------------------------------------------------------- menu theo vai trò
@pytest.mark.parametrize("role", ROLES)
def test_desktop_menu_matches_web_menu(users: dict[str, dict[str, Any]], role: str) -> None:
    """Cùng luật quyền với client web; desktop có thêm mục Tích hợp ERP (màn ERP gửi file)."""
    user = users[role]
    web = [item["id"] for item in build_user_menu(user)]
    desktop = [item.id for item in visible_menu(user) if item.id != "erp"]
    assert desktop == web


@pytest.mark.parametrize("role", ROLES)
def test_desktop_home_screen_matches_web(users: dict[str, dict[str, Any]], role: str) -> None:
    user = users[role]
    web_home = WEB_HOME.get(str(user["role_code"]))
    assert home_screen(user) == WEB_PATH_TO_SCREEN.get(web_home or "", "inventory")


def test_erp_menu_only_for_admin_and_manager(users: dict[str, dict[str, Any]]) -> None:
    allowed = {r for r in ROLES if any(i.id == "erp" for i in visible_menu(users[r]))}
    assert allowed == {"admin", "quanly", "thukho"}


# ---------------------------------------------------------------------- lớp mạng
def test_networker_runs_calls_off_the_ui_thread(addr: tuple[str, int]) -> None:
    exchanges: list[Exchange] = []
    busy: list[int] = []
    worker = NetWorker(on_exchange=exchanges.append, on_busy=busy.append)
    got: dict[str, Any] = {}
    try:
        worker.connect(*addr, on_ok=lambda local: got.update(local=local), on_err=got.update)
        _wait(worker, lambda: "local" in got)
        assert got["local"][0] == "127.0.0.1"

        worker.call("PING", on_ok=lambda data, reply: got.update(ping=data))
        worker.call(
            "LOGIN",
            {"body": {"username": "thukho", "password": PASSWORD}},
            on_ok=lambda data, reply: got.update(user=data["user"]),
        )
        worker.call("ME", on_ok=lambda data, reply: got.update(me=data))
        worker.call("GRN_LIST", {"page_size": "abc"}, on_err=lambda err: got.update(bad=err))
        _wait(worker, lambda: "bad" in got and worker.in_flight == 0)
        busy_seen = list(busy)
    finally:
        worker.shutdown()

    assert got["ping"]["pong"] is True
    assert got["me"]["username"] == "thukho"
    assert got["bad"]["code"] == "VALIDATION_ERROR"
    # thứ tự gửi giữ đúng thứ tự gọi; mỗi lượt đều báo về nhật ký gói tin
    assert [e.request["cmd"] for e in exchanges] == ["PING", "LOGIN", "ME", "GRN_LIST"]
    assert busy_seen[-1] == 0 and max(busy_seen) >= 1


def test_networker_reports_lost_connection() -> None:
    lost: list[str] = []
    errors: list[dict[str, Any]] = []
    worker = NetWorker(on_disconnect=lost.append)
    try:
        with running_socket_server() as (host, port):
            ready: list[Any] = []
            worker.connect(host, port, on_ok=ready.append, on_err=errors.append)
            _wait(worker, lambda: bool(ready))
            assert worker.client is not None
            # đóng phía client như khi server tắt đột ngột rồi gửi tiếp
            worker.client._sock.close()  # type: ignore[union-attr]
        worker.call("PING", on_err=errors.append)
        _wait(worker, lambda: bool(lost))
    finally:
        worker.shutdown()
    assert errors and errors[-1]["code"] == NETWORK_ERROR
    assert not worker.connected


def test_networker_connect_refused_is_reported() -> None:
    errors: list[dict[str, Any]] = []
    worker = NetWorker()
    try:
        worker.connect("127.0.0.1", 1, on_ok=lambda local: None, on_err=errors.append)
        _wait(worker, lambda: bool(errors))
    finally:
        worker.shutdown()
    assert errors[0]["code"] == NETWORK_ERROR
    assert "127.0.0.1:1" in errors[0]["message"]
    assert "server chưa chạy hoặc sai cổng" in errors[0]["message"]


# ---------------------------------------------------------------------- dữ liệu hiển thị
def test_packet_log_masks_passwords_and_tokens() -> None:
    pytest.importorskip("tkinter")
    from desktop.packet_log import mask_secrets, mask_tokens_in_reply

    req: dict[str, Any] = {
        "cmd": "LOGIN",
        "data": {"body": {"username": "thukho", "password": "Demo@123456"}},
        "token": "abc",
    }
    shown = mask_secrets(req)
    assert shown["data"]["body"] == {"username": "thukho", "password": "******"}
    assert shown["token"] == "******"
    assert req["data"]["body"]["password"] == "Demo@123456"  # bản gốc không bị sửa
    reply: dict[str, Any] = {"ok": True, "data": {"access_token": "x" * 200, "user": {}}}
    assert "đã che" in mask_tokens_in_reply(reply)["data"]["access_token"]
    assert reply["data"]["access_token"] == "x" * 200


def test_inventory_balance_rows_join_and_flag_expiry() -> None:
    pytest.importorskip("tkinter")
    from desktop.screens.inventory import balance_rows

    skus = {"s1": {"sku_code": "SKU-B", "sku_name": "Sữa", "base_uom": "HOP"}}
    locs = {"l1": {"location_code": "A-01"}, "l2": {"location_code": "A-02"}}
    lots = {"t1": {"lot_number": "L1", "expiry_date": "2026-12-20"}}
    balances: list[dict[str, Any]] = [
        {"sku_id": "s1", "location_id": "l1", "lot_id": "t1", "qty_available": "10"},
        {"sku_id": "s1", "location_id": "l2", "lot_id": None, "qty_available": "0"},
        {"sku_id": "s1", "location_id": "l2", "lot_id": None, "qty_counting": "3"},
    ]
    rows = balance_rows(balances, skus, locs, lots, today=date(2026, 12, 10))
    assert [(r["location_code"], r["state"]) for r in rows] == [
        ("A-01", "Cận date"),
        ("A-02", "Đang khóa"),
    ]
    assert rows[0]["days_left"] == 10 and str(rows[0]["on_hand"]) == "10"


# ---------------------------------------------------------------------- giao diện thật
def _drive_every_screen(app: Any, state: dict[str, str]) -> tuple[dict[str, list[str]], int]:
    """Đăng nhập lần lượt từng vai trò và mở mọi màn hình trong menu của vai trò đó."""

    def wait(cond: Callable[[], bool]) -> None:
        end = time.monotonic() + 15
        while time.monotonic() < end:
            app.update()
            if cond():
                return
            time.sleep(0.01)
        raise AssertionError(f"giao diện chờ quá lâu: {state}")

    opened: dict[str, list[str]] = {}
    app._connect()
    wait(lambda: app.net.connected and hasattr(app, "user_entry"))
    for who in ROLES:
        state["who"] = who
        app._pick_account(who)
        app._login()
        wait(lambda: app.user is not None and app.busy == 0)
        opened[who] = []
        for item in visible_menu(app.user or {}):
            state["screen"] = item.id
            app.open_screen(item.id)
            wait(lambda: app.busy == 0)
            opened[who].append(item.id)
        app.logout()
        wait(lambda: app.user is None and app.busy == 0)
    return opened, int(app.packet_log.count)


def test_every_screen_opens_without_error_for_every_role(
    addr: tuple[str, int], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tk = pytest.importorskip("tkinter")
    from desktop import app as app_module

    monkeypatch.setattr(app_module, "SETTINGS_FILE", tmp_path / "settings.json")
    try:
        app = app_module.DesktopApp(*addr)
    except tk.TclError as exc:  # máy CI không có màn hình
        pytest.skip(f"không mở được cửa sổ Tk: {exc}")
    errors: list[tuple[str, str, Any]] = []
    state = {"who": "", "screen": ""}
    app.show_error = lambda err: errors.append(  # type: ignore[method-assign]
        (state["who"], state["screen"], err)
    )
    try:
        opened, packets = _drive_every_screen(app, state)
    finally:
        app.close()
        # Tcl chỉ cho hủy đối tượng Tk trên luồng đã tạo ra nó: dọn ngay tại đây, không để
        # bộ thu gom rác dọn muộn trong luồng của một test khác (làm sập tiến trình).
        del app
        gc.collect()

    assert errors == []
    assert opened["admin"] == ["dashboard", "master_data", "erp"]  # Tổng quan: chỉ xem
    assert "approvals" in opened["thukho"]
    assert packets > 50
