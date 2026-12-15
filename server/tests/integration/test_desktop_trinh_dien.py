"""Chế độ trình diễn ``python -m desktop.trinh_dien`` chạy trọn kịch bản demo trên cửa sổ Tk thật.

Phần 0 giới thiệu phân hệ, chức năng, mô đun; phần 1–4 là thao tác luồng chính; phần 5 chạy các
trường hợp xấu (sai mật khẩu đến khi khóa, tên lạ) và xem nhật ký hệ thống.

Cùng kịch bản người trình bày dùng trước giảng viên (docs/demo/huong-dan-demo-hai-may.md), chạy
ở chế độ tự chạy, không chậm; số chứng từ ERP riêng cho mỗi lần chạy test. Bỏ qua khi máy không
mở được cửa sổ Tk (CI không màn hình).
"""

from __future__ import annotations

import gc
import json
import uuid
from collections.abc import Iterator
from contextlib import ExitStack
from pathlib import Path

import pytest

from scripts.load_demo import add_demo_stock, add_demo_users
from server.app.core.database import SessionLocal
from server.app.integrations.erp_mock import get_erp_gateway
from server.app.integrations.tms_mock import get_tms_gateway
from server.tests.socket_support import db_outage, running_socket_server


@pytest.fixture(scope="module")
def addr() -> Iterator[tuple[str, int]]:
    db = SessionLocal()
    try:
        add_demo_users(db)  # nv_nhan2 đếm lại
        add_demo_stock(db)  # tồn LOC-A02-04 để kiểm kê
        db.commit()
    finally:
        db.close()
    get_erp_gateway().configure_failures("NONE", 0)
    get_tms_gateway().configure_failures("NONE", 0)
    with running_socket_server() as address:
        yield address


def _samples(tmp: Path) -> tuple[Path, Path]:
    """Tệp mẫu của docs/demo/socket với số chứng từ riêng (mỗi số chỉ gửi được một lần)."""
    from desktop import trinh_dien

    tag = uuid.uuid4().hex[:6].upper()
    out = []
    for src, key, prefix in (
        (trinh_dien.PO_FILE, "erp_po_number", "PO"),
        (trinh_dien.SO_FILE, "erp_order_number", "SO"),
    ):
        doc = json.loads(src.read_text(encoding="utf-8"))
        doc[key] = f"{prefix}-TD-{tag}"
        path = tmp / f"{prefix.lower()}-td-{tag}.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        out.append(path)
    return out[0], out[1]


def test_presentation_runs_whole_demo_script(
    addr: tuple[str, int], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with ExitStack() as stack:
        _run_whole_demo(stack, addr, tmp_path, monkeypatch)


def _run_whole_demo(
    stack: ExitStack, addr: tuple[str, int], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tk = pytest.importorskip("tkinter")
    from desktop import app as app_module
    from desktop import trinh_dien
    from desktop.screens import cycle_count, inbound

    for module in (inbound, cycle_count):  # Player thay hộp Có/Không; trả lại sau test
        monkeypatch.setattr(module, "confirm", module.confirm)
    po_file, so_file = _samples(tmp_path)
    monkeypatch.setattr(trinh_dien, "PO_FILE", po_file)
    monkeypatch.setattr(trinh_dien, "SO_FILE", so_file)
    monkeypatch.setattr(app_module, "SETTINGS_FILE", tmp_path / "settings.json")
    # Phần 6 tắt/bật CSDL: CI không có container Docker nên giả lập trong tiến trình server test
    outage = stack.enter_context(db_outage())
    monkeypatch.setattr(trinh_dien, "DB_STOP", outage.stop)
    monkeypatch.setattr(trinh_dien, "DB_START", outage.start)
    try:
        app = app_module.DesktopApp(*addr)
    except tk.TclError as exc:  # máy CI không có màn hình
        pytest.skip(f"không mở được cửa sổ Tk: {exc}")
    panel = trinh_dien.ControlPanel(app, trinh_dien.STEPS, None)
    panel.auto.set(True)
    player = trinh_dien.Player(app, panel, slow=0.0, timeout=20)
    try:
        app._connect()
        player.wait(
            lambda: player.app.net.connected and hasattr(player.app, "user_entry"), "kết nối"
        )
        skipped = trinh_dien.play(player, trinh_dien.STEPS, None, stop_on_error=True)
        done = [panel.tree.item(str(i), "tags") for i in range(len(trinh_dien.STEPS))]
        caption = str(panel.caption.cget("text"))
        packets = int(app.packet_log.count)
        groups = {str(c.get("group")) for c in player.commands}
    finally:
        app.close()
        del app, panel, player.app, player.panel
        gc.collect()  # hủy đối tượng Tk ngay trên luồng chính (xem test_desktop_client)

    assert skipped == 0
    assert all(tags == ("done",) for tags in done)
    assert caption == "Hết luồng demo"
    assert packets > 100
    # Phần 0: mỗi phân hệ giới thiệu trên bảng đều có lệnh trong danh sách HELP của server
    assert {group for group, *_ in trinh_dien.SUBSYSTEMS} <= groups
