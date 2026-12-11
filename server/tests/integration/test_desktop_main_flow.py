"""Client desktop: chạy trọn luồng chính qua giao diện Tk thật (bấm nút, điền hộp thoại).

ERP gửi PO → nv_nhan mở GRN, đếm lệch, chốt → thukho duyệt lệch → nv_nhan nhập tồn →
nv_cat cất pallet → thukho kiểm kê vị trí vừa cất, nv_kiemke đếm mù, thukho duyệt, đóng phiếu →
ERP gửi SO (2 bộ, đúng số còn sau kiểm kê) → thukho cấp phát, giao soạn → nv_soan soạn →
nv_dongoi đóng gói, lập phiếu xuất, xuất.

Mỗi bước gọi đúng hàm mà nút trên màn hình gọi, điền hộp thoại như người dùng rồi bấm nút xác nhận;
mọi lệnh đi qua socket server thật. Test bỏ qua khi máy không mở được cửa sổ Tk (CI không màn hình).
"""

from __future__ import annotations

import gc
import json
import time
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from server.tests.socket_support import running_socket_server


@pytest.fixture(scope="module")
def addr() -> Iterator[tuple[str, int]]:
    with running_socket_server() as address:
        yield address


class Driver:
    """Điều khiển ``DesktopApp`` như người dùng: đăng nhập, mở màn, điền và gửi hộp thoại."""

    def __init__(self, app: Any) -> None:
        from desktop import forms

        self.app = app
        self.forms = forms
        self.step = ""
        self.errors: list[tuple[str, Any]] = []
        app.show_error = lambda err: self.errors.append((self.step, err))

    def wait(self, cond: Callable[[], Any] = lambda: True, timeout: float = 15) -> None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.app.update()
            if self.app.busy == 0 and cond():
                return
            time.sleep(0.01)
        raise AssertionError(f"giao diện chờ quá lâu ở bước: {self.step}")

    def login(self, who: str) -> None:
        self.step = f"đăng nhập {who}"
        if self.app.user is not None:
            self.app.logout()
            self.wait(lambda: self.app.user is None and hasattr(self.app, "user_entry"))
        self.app._pick_account(who)
        self.app._login()
        self.wait(lambda: self.app.user is not None)

    def screen(self, screen_id: str) -> Any:
        self.app.open_screen(screen_id)
        self.wait()
        return self.app.screens[screen_id]

    def dialog(self) -> Any:
        def walk(w: Any) -> Iterator[Any]:
            for c in w.winfo_children():
                yield c
                yield from walk(c)

        found = [
            d for d in walk(self.app) if isinstance(d, self.forms.FormDialog) and d.winfo_exists()
        ]
        assert found, f"không thấy hộp thoại ở bước: {self.step}"
        return found[-1]

    def fill(self, d: Any, **values: Any) -> None:
        fields = {f.key: f for f in d.fields}
        for key, val in values.items():
            f, w = fields[key], d.widgets[key]
            if f.kind == "choice":
                idx = next(i for i, c in enumerate(f.choices) if c[0] == val or val in c[1])
                w.current(idx)
                w.event_generate("<<ComboboxSelected>>")
            elif f.kind == "multi":
                for i, c in enumerate(f.choices):
                    if any(v in c[1] for v in val):
                        w.selection_set(i)
            elif f.kind == "note":
                w.delete("1.0", "end")
                w.insert("1.0", val)
            else:
                w.delete(0, "end")
                w.insert(0, str(val))

    def submit(self, d: Any) -> None:
        d._submit()
        self.wait(lambda: not d.winfo_exists() or str(d.ok["state"]) != "disabled")
        assert not d.winfo_exists(), f"{self.step}: {d.error.cget('text')}"

    def pick(self, panel: Any, field: str, value: str, pending: bool = False) -> None:
        for i, row in enumerate(panel.table.rows):
            ok_status = not pending or str(row.get("status")).startswith("PENDING")
            if str(row.get(field)) == value and ok_status:
                panel.table.tree.selection_set(str(i))
                self.wait()
                return
        raise AssertionError(f"{self.step}: không thấy {field}={value}")


def _flow(d: Driver, tmp: Path) -> None:  # noqa: PLR0915 - kịch bản dài có chủ đích
    tag = uuid.uuid4().hex[:6].upper()
    po_no, so_no = f"PO-DESK-{tag}", f"SO-DESK-{tag}"
    po_file, so_file = tmp / f"po-{tag}.json", tmp / f"so-{tag}.json"
    po_file.write_text(
        json.dumps(
            {
                "erp_po_number": po_no,
                "warehouse_code": "WH01",
                "supplier_code": "SUPP-001",
                "lines": [
                    {
                        "line_number": 1,
                        "sku_code": "SKU-GEN-008",
                        "uom_code": "SET",
                        "qty_ordered": 10,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    so_file.write_text(
        json.dumps(
            {
                "erp_order_number": so_no,
                "order_type": "SO",
                "warehouse_code": "WH01",
                "customer_code": "CUST-001",
                "cutoff_time": "2099-12-31T17:00:00+07:00",
                "lines": [{"line_number": 1, "sku_code": "SKU-GEN-008", "qty_ordered": 2}],
            }
        ),
        encoding="utf-8",
    )

    d.step = "ERP gửi PO (gói tin kèm tệp)"
    d.login("admin")
    erp = d.screen("erp")
    erp.set_file(po_file)
    erp._send()
    d.wait()

    d.login("nv_nhan")
    d.step = "nv_nhan mở GRN, ghi số đếm lệch, chốt đếm"
    s = d.screen("inbound")
    s._create_grn()
    dlg = d.dialog()
    d.fill(dlg, po_id=po_no)
    d.submit(dlg)
    d.wait(lambda: s.grn is not None)
    grn_no = s.grn["grn_number"]
    s._add_line()
    d.wait()
    dlg = d.dialog()
    d.fill(dlg, line="SKU-GEN-008", qty_actual="8", qty_damaged="1", reason_code="DAMAGED_TRANSIT")
    d.submit(dlg)
    d.wait(lambda: len(s.grn.get("lines") or []) == 1)
    s._submit()
    d.wait(lambda: s.grn["status"] == "PENDING_D1")

    d.login("thukho")
    d.step = "thukho duyệt lệch nhận hàng"
    a = d.screen("approvals")
    d.pick(a.panel, "object_ref", grn_no, pending=True)
    d.wait(lambda: a.detail is not None and str(a.btn_approve["state"]) == "normal")
    a._approve()
    dlg = d.dialog()
    d.fill(dlg, note="Đồng ý nhận 8 tốt, 1 hư")
    d.submit(dlg)

    d.login("nv_nhan")
    d.step = "nv_nhan hoàn tất nhập tồn"
    s = d.screen("inbound")
    d.pick(s.grn_panel, "grn_number", grn_no)
    d.wait(lambda: s.grn is not None and s.grn["status"] == "APPROVED")
    s._complete()
    d.wait(lambda: s.grn["status"] == "CLOSED")

    d.login("nv_cat")
    d.step = "nv_cat cất pallet vào vị trí gợi ý"
    s = d.screen("inbound")
    d.pick(s.pallet_panel, "pallet_code", f"{grn_no}-P01")
    d.wait(lambda: bool(s.pallet_panel.lines.rows))
    s._putaway()
    dlg = d.dialog()
    location_code = dlg.widgets["location_id"].get().split(" ")[0]
    d.submit(dlg)
    assert "Đã cất" in s.notice.cget("text")

    d.login("thukho")
    d.step = "thukho tạo phiếu kiểm kê vị trí vừa cất"
    c = d.screen("cycle_count")
    c._create()
    d.wait()
    dlg = d.dialog()
    d.fill(dlg, locations=[location_code])
    d.submit(dlg)
    d.wait(lambda: c.sheet is not None)
    sheet_no = c.sheet["sheet_number"]

    d.login("nv_kiemke")
    d.step = "nv_kiemke đếm mù (không thấy số sổ sách)"
    c = d.screen("cycle_count")
    d.pick(c.panel, "sheet_number", sheet_no)
    d.wait(lambda: c.sheet is not None)
    assert all(ln.get("system_qty_snapshot") is None for ln in c.sheet["lines"])
    c._count()
    dlg = d.dialog()
    d.fill(dlg, qty="2")  # lệch 6 bộ: vượt dung sai, phải qua duyệt
    d.submit(dlg)

    d.login("thukho")
    d.step = "thukho duyệt lệch kiểm kê, đóng phiếu"
    a = d.screen("approvals")
    d.pick(a.panel, "object_ref", f"{sheet_no} / {location_code}", pending=True)
    d.wait(lambda: a.detail is not None and str(a.btn_approve["state"]) == "normal")
    a._approve()
    dlg = d.dialog()
    d.fill(dlg, note="Điều chỉnh theo số đếm")
    d.submit(dlg)
    c = d.screen("cycle_count")
    d.pick(c.panel, "sheet_number", sheet_no)
    d.wait(lambda: c.sheet is not None)
    c._close()
    d.wait(lambda: "Đã đóng" in c.notice.cget("text"))

    d.step = "ERP gửi SO"
    d.login("admin")
    erp = d.screen("erp")
    erp.set_file(so_file)
    erp._send()
    d.wait()

    d.login("thukho")
    d.step = "thukho cấp phát FEFO, giao nv_soan soạn"
    o = d.screen("outbound")
    d.pick(o.order_panel, "erp_order_number", so_no)
    d.wait(lambda: o.order is not None)
    o._allocate()
    dlg = d.dialog()
    d.fill(dlg, strategy="FEFO")
    d.submit(dlg)
    d.wait(lambda: any(float(ln["qty_allocated"]) > 0 for ln in o.order["lines"]))
    o._create_pick()
    d.wait()
    dlg = d.dialog()
    d.fill(dlg, picker="nv_soan")
    d.submit(dlg)
    d.wait(lambda: o.order["status"] == "PICKING")

    d.login("nv_soan")
    d.step = "nv_soan xác nhận soạn từng dòng"
    o = d.screen("outbound")
    assert o.pick_panel.table.rows, "nv_soan không thấy phiên soạn được giao"
    o.pick_panel.table.tree.selection_set("0")
    d.wait(lambda: o.session is not None)
    while any(ln["status"] != "PICKED" for ln in o.session["lines"]):
        o._confirm_line()
        d.submit(d.dialog())
        d.wait(lambda: o.session is not None)

    d.login("nv_dongoi")
    d.step = "nv_dongoi đóng gói, lập phiếu xuất, xác nhận xuất"
    o = d.screen("outbound")
    d.pick(o.order_panel, "erp_order_number", so_no)
    d.wait(lambda: o.order is not None and o.order["status"] == "PICKED")
    o._package()
    d.wait()
    dlg = d.dialog()
    d.fill(dlg, weight_kg="6.5")
    d.submit(dlg)
    d.wait(lambda: o.order["status"] == "READY_TO_SHIP")
    o._create_gi()
    d.wait()
    d.submit(d.dialog())
    d.wait(lambda: o._gi(o.order) is not None)
    o._confirm_gi()
    dlg = d.dialog()
    d.fill(dlg, driver="Nguyễn Văn Tài")
    d.submit(dlg)
    d.wait(lambda: "Đã xuất kho" in o.notice.cget("text"))


def test_main_flow_through_desktop_ui(
    addr: tuple[str, int], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tk = pytest.importorskip("tkinter")
    from desktop import app as app_module
    from desktop.screens import cycle_count, inbound

    monkeypatch.setattr(app_module, "SETTINGS_FILE", tmp_path / "settings.json")
    for module in (inbound, cycle_count):  # hộp xác nhận Có/Không của hệ điều hành
        monkeypatch.setattr(module, "confirm", lambda *a, **k: True)
    try:
        app = app_module.DesktopApp(*addr)
    except tk.TclError as exc:  # máy CI không có màn hình
        pytest.skip(f"không mở được cửa sổ Tk: {exc}")
    driver = Driver(app)
    try:
        app._connect()
        driver.wait(lambda: driver.app.net.connected and hasattr(driver.app, "user_entry"))
        _flow(driver, tmp_path)
        packets = int(app.packet_log.count)
    finally:
        app.close()
        del app, driver.app
        gc.collect()  # hủy đối tượng Tk ngay trên luồng chính (xem test_desktop_client)

    assert driver.errors == []
    assert packets > 100
