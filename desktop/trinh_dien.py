"""Trình diễn luồng chính trên client desktop: tự đăng nhập, bấm nút, điền hộp thoại.

    python -m desktop.trinh_dien                       # một máy làm mọi vai trò
    python -m desktop.trinh_dien --host 192.168.1.3 --may A    # máy A: văn phòng kho
    python -m desktop.trinh_dien --host 192.168.1.3 --may B    # máy B: nhân viên kho

Mở cửa sổ client desktop thật cùng một bảng điều khiển trình diễn. Mỗi bước, chương trình đăng
nhập đúng vai trò, bấm đúng nút trên màn hình và điền hộp thoại như người dùng; mọi lệnh đi qua
socket server thật nên console server ghi từng gói tin. Người trình bày bấm **Bước tiếp** (hoặc F8)
để chạy từng bước, hoặc bật **Tự chạy**.

Phần 5 chạy các trường hợp xấu ngoài luồng chính: gõ sai mật khẩu đến khi tài khoản bị khóa, gõ đúng
khi đã khóa, đăng nhập bằng tài khoản không tồn tại. Sau đó admin mở **Nhật ký hệ thống** cho người
xem thấy mỗi lần thất bại đều được ghi (giờ, tài khoản, IP, lần sai thứ mấy), rồi mở khóa tài khoản
và xem Tổng quan (admin chỉ được xem, không có quyền nghiệp vụ).

Phần 6 gây sự cố thật ở tầng giao thức, mạng và CSDL: gọi lệnh không đủ quyền, lệnh lạ, thiếu tham
số; một chương trình lạ gửi gói tin rác; client bị đứt mạng đột ngột rồi kết nối lại; tắt CSDL
(``docker stop``) cho client nhận lỗi 503 rồi bật lại. Server không sập; màn hình theo dõi server
(``--gui``) ghi từng sự cố vào tab "Sự cố & CSDL". Bước tắt CSDL chạy trên máy A (máy có Docker).

Phần 7 chạy các ngoại lệ còn lại giữa client và server: gửi lệnh khi đã đăng xuất (phiên gắn
với kết nối); kết nối tới địa chỉ không có server; hai máy cùng sửa một nhiệm vụ và cùng xử lý một
hồ sơ duyệt (máy chậm hơn nhận 409 ``VERSION_CONFLICT``); gửi lại tệp PO đã gửi; gửi tệp PO sai dữ
liệu. "Máy khác" là một kết nối socket thứ hai mở ngay trong bước, đăng nhập cùng tài khoản.

Chạy hai máy: mỗi máy chỉ làm bước của mình; bước của máy kia hiện "Máy A làm" hoặc "Máy B làm",
bấm Bước tiếp khi máy kia đã xong. Kịch bản cần dữ liệu demo mới nạp (``scripts/chuan_bi_demo.ps1``
hoặc ``reset_db.sh`` + ``load_demo``): mỗi số chứng từ ERP chỉ gửi được một lần.
"""

from __future__ import annotations

import argparse
import json
import socket
import struct
import subprocess
import time
import tkinter as tk
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from tkinter import ttk
from typing import Any

from desktop import theme
from netproto.client import SocketClient

Row = dict[str, Any]
SAMPLE_DIR = Path(__file__).resolve().parents[1] / "docs" / "demo" / "socket"
PO_FILE = SAMPLE_DIR / "po-demo-001.json"
SO_FILE = SAMPLE_DIR / "so-demo-001.json"
BAD_PO_FILE = SAMPLE_DIR / "po-loi-du-lieu.json"  # tệp PO sai dữ liệu cho phần 7
PASSWORD = "Demo@123456"  # mật khẩu chung của tài khoản demo (dữ liệu thử, không phải bí mật)
COUNT_LOCATION = "LOC-A02-04"


class StepFailed(Exception):
    """Bước trình diễn không chạy được (lỗi server, giao diện chờ quá lâu)."""


@dataclass(frozen=True)
class Step:
    part: str
    machine: str  # "A" hoặc "B"
    who: str
    action: str
    expect: str
    run: Callable[[Player], None]


# ====================================================================== bảng điều khiển
class ControlPanel(tk.Toplevel):
    """Cửa sổ nhỏ luôn nổi: danh sách bước, bước đang chạy, kết quả mong đợi, nút Bước tiếp."""

    def __init__(self, master: tk.Misc, steps: list[Step], machine: str | None) -> None:
        super().__init__(master)
        self.title("Trình diễn ABEST WMS")
        self.configure(background=theme.CARD)
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self._stop)
        self.go = False
        self.skip = False
        self.stopped = False
        self.auto = tk.BooleanVar(value=False)

        box = ttk.Frame(self, style="Card.TFrame", padding=12)
        box.pack(fill="both", expand=True)
        who = f"máy {machine}" if machine else "một máy, mọi vai trò"
        ttk.Label(
            box,
            text="Demo ABEST WMS",
            style="Section.TLabel",
            font=(theme.FAMILY, 13, "bold"),
        ).pack(anchor="w")
        ttk.Label(box, text=f"Chạy trên {who} · F8: bước tiếp", style="CardMuted.TLabel").pack(
            anchor="w"
        )

        # đóng gói phần dưới trước: cửa sổ thấp thì danh sách bước co lại, nút vẫn hiện
        bar = ttk.Frame(box, style="Card.TFrame")
        bar.pack(side="bottom", fill="x", pady=(10, 0))
        self.next_btn = ttk.Button(
            bar, text="Bước tiếp ▶", style="Primary.TButton", command=self._next
        )
        self.next_btn.pack(side="right")
        self.skip_btn = ttk.Button(bar, text="Bỏ qua bước", command=self._skip)
        ttk.Checkbutton(bar, text="Tự chạy", variable=self.auto).pack(side="left")
        self.error = ttk.Label(box, text="", style="Error.TLabel", wraplength=430, justify="left")
        self.error.pack(side="bottom", anchor="w", fill="x", pady=(4, 0))
        self.detail = ttk.Label(
            box, text="", style="CardMuted.TLabel", wraplength=430, justify="left"
        )
        self.detail.pack(side="bottom", anchor="w", fill="x", pady=(2, 0))
        self.caption = ttk.Label(
            box,
            text="",
            style="Card.TLabel",
            font=(theme.FAMILY, 11, "bold"),
            wraplength=430,
            justify="left",
        )
        self.caption.pack(side="bottom", anchor="w", fill="x")

        self.tree = ttk.Treeview(
            box, columns=("may", "who", "action"), show="headings", height=12, selectmode="none"
        )
        for col, text, width in (
            ("may", "Máy", 52),
            ("who", "Tài khoản", 88),
            ("action", "Thao tác", 300),
        ):
            self.tree.heading(col, text=text, anchor="w")
            self.tree.column(col, width=width, anchor="w", stretch=col == "action")
        self.tree.tag_configure("part", font=(theme.FAMILY, 9, "bold"), foreground=theme.PRIMARY)
        self.tree.tag_configure("now", background="#fff4cc")
        self.tree.tag_configure("done", foreground=theme.MUTED)
        self.tree.tag_configure("other", foreground=theme.MUTED)
        self.tree.tag_configure("fail", foreground=theme.DANGER)
        self.tree.pack(fill="both", expand=True, pady=(8, 8))
        part = ""
        for i, step in enumerate(steps):
            if step.part != part:
                part = step.part
                self.tree.insert("", "end", iid=f"p{i}", values=("", "", part), tags=("part",))
            tags = () if machine in (None, step.machine) else ("other",)
            self.tree.insert(
                "", "end", iid=str(i), values=(step.machine, step.who, step.action), tags=tags
            )

        self.bind_all("<F8>", lambda _e: self._next())

    def place_beside(self, app: tk.Tk) -> None:
        """Đặt bảng bên phải cửa sổ client; màn hình hẹp thì nổi ở góc phải dưới."""
        self.update_idletasks()
        width = 470
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        app_w = min(1360, screen_w - width - 20)
        if app_w >= 1100:
            app.geometry(f"{app_w}x{min(880, screen_h - 80)}+0+0")
            self.geometry(f"{width}x{min(820, screen_h - 80)}+{app_w + 12}+0")
        else:
            self.geometry(f"{width}x560+{screen_w - width - 10}+{screen_h - 640}")

    def _next(self) -> None:
        self.go = True

    def _skip(self) -> None:
        self.skip = self.go = True

    def _stop(self) -> None:
        self.stopped = True
        self.destroy()

    def mark(self, index: int, tag: str) -> None:
        if tag == "now":
            self.tree.see(str(index))
        values = list(self.tree.item(str(index), "values"))
        values[0] = str(values[0]).lstrip("✓ ")
        if tag == "done":
            values[0] = f"✓ {values[0]}"
        self.tree.item(str(index), tags=(tag,), values=values)

    def show(self, caption: str, detail: str = "", error: str = "") -> None:
        self.caption.configure(text=caption)
        self.detail.configure(text=detail)
        self.error.configure(text=error)
        if error:
            self.skip_btn.pack(side="right", padx=(0, 8))
        else:
            self.skip_btn.pack_forget()


# ====================================================================== điều khiển giao diện
class Player:
    """Điều khiển ``DesktopApp`` như người dùng, chậm vừa đủ để người xem theo kịp."""

    def __init__(self, app: Any, panel: ControlPanel, slow: float, timeout: float) -> None:
        from desktop import forms
        from desktop.screens import cycle_count, inbound

        self.app = app
        self.panel = panel
        self.forms = forms
        self.slow = slow
        self.timeout = timeout
        self.errors: list[str] = []
        # số chứng từ của lượt chạy này; chạy hai máy thì máy kia không biết, chọn theo trạng thái
        self.memo: dict[str, str] = {}
        self.commands: list[Row] = []  # danh sách lệnh server trả về cho HELP
        self.note = ""  # kết quả bước vừa chạy, hiện trên bảng thay cho "Mong đợi"
        app.show_error = self._server_error
        # hộp Có/Không của hệ điều hành chặn vòng chạy: trình diễn tự chọn "Có" và ghi lên bảng
        for module in (inbound, cycle_count):
            module.confirm = self._auto_confirm  # type: ignore[attr-defined]

    # ------------------------------------------------------------------ nhịp chạy
    def pump(self, seconds: float = 0.0) -> None:
        end = time.monotonic() + seconds * self.slow
        while True:
            if self.panel.stopped:
                raise SystemExit(0)
            try:
                self.app.update()
            except tk.TclError as exc:  # người xem đóng cửa sổ client
                raise SystemExit(0) from exc
            if time.monotonic() >= end:
                return
            time.sleep(0.01)

    def wait(self, cond: Callable[[], Any] = lambda: True, what: str = "") -> None:
        end = time.monotonic() + self.timeout
        while time.monotonic() < end:
            self.pump()
            if self.errors:
                raise StepFailed(self.errors.pop())
            if self.app.busy == 0 and cond():
                return
        raise StepFailed(f"Chờ quá {self.timeout:.0f} giây: {what or 'server chưa trả lời'}")

    def wait_go(self) -> bool:
        """Chờ người trình bày bấm Bước tiếp; trả về True nếu chọn Bỏ qua."""
        self.panel.go = self.panel.skip = False
        while not self.panel.go:
            self.pump()
        return self.panel.skip

    def _server_error(self, err: dict[str, Any]) -> None:
        code, message = str(err.get("code", "")), str(err.get("message", ""))
        self.errors.append(message if message.startswith(code) else f"{code}: {message}")

    def _auto_confirm(self, _screen: Any, title: str, message: str) -> bool:
        self.panel.detail.configure(text=f"Hộp xác nhận «{title}»: chọn Có.")
        return True

    # ------------------------------------------------------------------ thao tác
    def login(self, who: str) -> None:
        app = self.app
        if app.user is not None and app.user.get("username") == who:
            return
        if app.user is not None:
            self.click("Đăng xuất", app)
            self.wait(lambda: app.user is None and hasattr(app, "user_entry"), "về màn đăng nhập")
        self.pump(0.4)
        app.user_entry.delete(0, "end")
        self.type_into(app.user_entry, who)
        app.pass_entry.delete(0, "end")
        self.type_into(app.pass_entry, PASSWORD)
        self.press(app.login_btn)
        self.wait(lambda: app.user is not None, f"đăng nhập {who}")
        self.pump(0.8)

    def attempt_login(self, who: str, password: str) -> str:
        """Gõ tài khoản, mật khẩu ở màn đăng nhập; trả về thông báo lỗi server hiện dưới nút."""
        app = self.app
        if app.user is not None:
            self.click("Đăng xuất", app)
            self.wait(lambda: app.user is None and hasattr(app, "user_entry"), "về màn đăng nhập")
        self.pump(0.4)
        app.login_msg.configure(text="")
        app.user_entry.delete(0, "end")
        self.type_into(app.user_entry, who)
        app.pass_entry.delete(0, "end")
        self.type_into(app.pass_entry, password)
        self.press(app.login_btn)
        self.wait(
            lambda: app.user is not None or bool(app.login_msg.cget("text")),
            f"server trả lời đăng nhập {who}",
        )
        if app.user is not None:
            raise StepFailed(f"Server cho {who} đăng nhập, không chặn như mong đợi")
        message = str(app.login_msg.cget("text"))
        self.pump(1.2)
        return message

    def screen(self, screen_id: str, tab: str | None = None) -> Any:
        app = self.app
        btn = app.nav_buttons.get(screen_id)
        if btn is None:
            raise StepFailed(f"Vai trò hiện tại không có màn {screen_id}")
        self.press(btn)
        self.wait(what="tải màn hình")
        screen = app.screens[screen_id]
        if tab:
            for nb in walk(screen):
                if isinstance(nb, ttk.Notebook):
                    for t in nb.tabs():
                        if nb.tab(t, "text") == tab:
                            nb.select(t)
            self.wait(what="mở tab")
        self.pump(0.7)
        return screen

    def press(self, btn: Any) -> None:
        """Nhấn nút cho người xem thấy rồi gọi đúng lệnh của nút."""
        if str(btn.cget("state")) == "disabled":
            raise StepFailed(f"Nút «{btn.cget('text')}» đang tắt ở bước này")
        if isinstance(btn, ttk.Button):
            btn.state(["pressed", "focus"])
            self.pump(0.35)
            btn.state(["!pressed"])
        else:
            relief = btn.cget("relief")
            btn.configure(relief="sunken")
            self.pump(0.35)
            btn.configure(relief=relief)
        btn.invoke()

    def click(self, text: str, within: Any) -> None:
        for w in walk(within):
            if (
                isinstance(w, ttk.Button | tk.Button)
                and w.cget("text") == text
                and w.winfo_ismapped()
            ):
                self.pump(0.3)
                self.press(w)
                return
        raise StepFailed(f"Không thấy nút «{text}» trên màn hình")

    def type_into(self, widget: Any, text: str) -> None:
        widget.focus_set()
        for ch in text:
            widget.insert("end", ch)
            self.pump(0.035)

    def dialog(self) -> Any:
        self.wait(what="mở hộp thoại")
        for _ in range(100):
            found = [
                d
                for d in walk(self.app)
                if isinstance(d, self.forms.FormDialog) and d.winfo_exists()
            ]
            if found:
                self.pump(0.5)
                return found[-1]
            self.pump(0.02)
        raise StepFailed("Hộp thoại không mở")

    def fill(self, d: Any, **values: Any) -> None:
        fields = {f.key: f for f in d.fields}
        for key, val in values.items():
            f, w = fields[key], d.widgets[key]
            if f.kind == "choice":
                idx = next(
                    (i for i, c in enumerate(f.choices) if c[0] == val or str(val) in c[1]), None
                )
                if idx is None:
                    raise StepFailed(f"Hộp thoại không có lựa chọn «{val}» ở ô {f.label}")
                w.focus_set()
                w.current(idx)
                w.event_generate("<<ComboboxSelected>>")
            elif f.kind == "multi":
                for i, c in enumerate(f.choices):
                    if any(v in c[1] for v in val):
                        w.selection_set(i)
                        w.see(i)
            elif f.kind == "note":
                w.delete("1.0", "end")
                w.focus_set()
                w.insert("1.0", val)
            else:
                w.delete(0, "end")
                self.type_into(w, str(val))
            self.pump(0.35)

    def submit(self, d: Any, expect_error: bool = False) -> str:
        """Bấm nút xác nhận của hộp thoại; trả về lỗi hiện trong hộp thoại (nếu chờ lỗi)."""
        self.press(d.ok)
        self.wait(lambda: not d.winfo_exists() or str(d.ok["state"]) != "disabled", "gửi")
        if not d.winfo_exists():
            if expect_error:
                raise StepFailed("Server không chặn như mong đợi")
            return ""
        message = str(d.error.cget("text"))
        if not expect_error:
            raise StepFailed(message or "Hộp thoại chưa đóng")
        return message

    def pick(self, panel: Any, match: Callable[[Row], bool], what: str) -> Row:
        """Chọn dòng đầu tiên khớp trong danh sách chứng từ (danh sách mới nhất ở trên)."""
        self.wait(what="tải danh sách")
        rows: list[Row] = list(panel.table.rows)
        for i, row in enumerate(rows):
            if match(row):
                panel.table.tree.selection_set(str(i))
                panel.table.tree.see(str(i))
                self.wait(what=f"mở {what}")
                self.pump(0.6)
                return row
        raise StepFailed(f"Không thấy {what} trong danh sách")


def walk(widget: Any) -> Iterator[Any]:
    for child in widget.winfo_children():
        yield child
        yield from walk(child)


def sample(kind: str) -> Path:
    """Tệp chứng từ mẫu, đọc lúc chạy (test thay bằng tệp có số chứng từ riêng)."""
    return PO_FILE if kind == "po" else SO_FILE


def doc_number(kind: str) -> str:
    key = "erp_po_number" if kind == "po" else "erp_order_number"
    return str(json.loads(sample(kind).read_text(encoding="utf-8"))[key])


def ours(p: Player, key: str, value: Any, fallback: bool) -> bool:
    """Dòng thuộc lượt chạy này (đã nhớ số chứng từ), hoặc điều kiện dự phòng khi chưa nhớ."""
    known = p.memo.get(key)
    return str(value or "").startswith(known) if known else fallback


# ====================================================================== kịch bản
def _dashboard(p: Player) -> None:
    s = p.screen("dashboard")
    p.click("Làm mới", s)
    p.wait(what="tải tổng quan")


def _push_file(p: Player, path: Path) -> str:
    """Chọn tệp ở màn Tích hợp ERP, bấm Gửi; trả về dòng kết quả server hiện dưới nút."""
    s = p.screen("erp")
    s.set_file(path)
    p.pump(1.0)
    p.click("Gửi file sang server", s)
    p.wait(lambda: "Đang gửi" not in s.push_result.cget("text"), "server nhận file")
    return str(s.push_result.cget("text"))


def _erp_push(kind: str) -> Callable[[Player], None]:
    def run(p: Player) -> None:
        result = _push_file(p, sample(kind))
        if "Server nhận" not in result:
            raise StepFailed(f"{result}. Chạy lại bước chuẩn bị dữ liệu demo rồi thử lại.")
        p.pump(1.0)

    return run


def _grn_open(p: Player) -> None:
    s = p.screen("inbound", "Phiếu nhận hàng (GRN)")
    p.click("Mở GRN từ PO", s)
    d = p.dialog()
    p.fill(d, po_id=doc_number("po"))
    p.submit(d)
    p.wait(lambda: s.grn is not None, "mở phiếu nhận")
    p.memo["grn"] = str(s.grn.get("grn_number"))


def _grn_row(p: Player, s: Any, match: Callable[[Row], bool], what: str) -> None:
    p.pick(s.grn_panel, lambda r: ours(p, "grn", r.get("grn_number"), match(r)), what)
    p.wait(lambda: s.grn is not None, f"mở {what}")


def _grn_count(p: Player) -> None:
    s = p.screen("inbound", "Phiếu nhận hàng (GRN)")
    _grn_row(p, s, lambda r: r.get("status") in ("DRAFT", "COUNTING"), "phiếu đang đếm")
    p.click("Ghi số đếm", s)
    d = p.dialog()
    p.fill(d, line="SKU-GEN-008", qty_actual="8", qty_damaged="1", reason_code="DAMAGED_TRANSIT")
    p.submit(d)
    p.wait(lambda: s.grn is not None and len(s.grn.get("lines") or []) >= 1, "ghi số đếm")
    p.pump(0.8)
    p.click("Chốt đếm", s)
    p.wait(lambda: s.grn is not None and s.grn.get("status") == "PENDING_D1", "chốt đếm")


def _approval_open(p: Player, key: str, prefix: str) -> Any:
    s = p.screen("approvals")
    p.pick(
        s.panel,
        lambda r: str(r.get("status")).startswith("PENDING")
        and ours(p, key, r.get("object_ref"), str(r.get("object_ref", "")).startswith(prefix)),
        "hồ sơ chờ duyệt",
    )
    p.wait(lambda: s.detail is not None and str(s.btn_approve["state"]) == "normal", "khóa hồ sơ")
    return s


def _request_recount(p: Player) -> None:
    s = _approval_open(p, "grn", "GRN")
    p.click("Yêu cầu đếm lại", s)
    d = p.dialog()
    p.fill(d, note="Lệch 1 bộ và 1 bộ hư: đề nghị đếm lại toàn bộ")
    p.submit(d)
    p.pump(0.8)


def _recount(qty: str, blocked: bool) -> Callable[[Player], None]:
    def run(p: Player) -> None:
        s = p.screen("inbound", "Phiếu nhận hàng (GRN)")
        _grn_row(p, s, lambda r: bool(r.get("can_recount")), "phiếu được yêu cầu đếm lại")
        p.click("Đếm lại", s)
        d = p.dialog()
        p.fill(d, qty_0=qty, dmg_0="0")
        message = p.submit(d, expect_error=blocked)
        if blocked:
            p.panel.show(p.panel.caption.cget("text"), f"Server chặn: {message}")
            d.grab_release()
            p.pump(4.0)
            d.destroy()
        else:
            # phiếu đã duyệt rời danh sách của nv_nhan2 (chỉ thấy phiếu của mình), xem thông báo
            p.wait(lambda: "Đã đếm lại" in s.notice.cget("text"), "đếm lại")
            if "Đã duyệt" not in s.notice.cget("text"):
                raise StepFailed(f"Phiếu chưa tự duyệt: {s.notice.cget('text')}")
            p.pump(0.8)

    return run


def _grn_complete(p: Player) -> None:
    s = p.screen("inbound", "Phiếu nhận hàng (GRN)")
    _grn_row(p, s, lambda r: r.get("status") == "APPROVED", "phiếu đã duyệt")
    p.click("Hoàn tất nhập tồn", s)
    p.wait(lambda: s.grn is not None and s.grn.get("status") == "CLOSED", "nhập tồn")
    p.pump(0.8)


def _putaway(p: Player) -> None:
    s = p.screen("inbound", "Cất hàng")
    p.pick(s.pallet_panel, lambda r: ours(p, "grn", r.get("pallet_code"), True), "pallet chờ cất")
    p.wait(lambda: bool(s.pallet_panel.lines.rows), "gợi ý vị trí")
    p.pump(1.0)
    p.click("Cất vào vị trí đã chọn", s)
    d = p.dialog()
    p.pump(1.0)
    p.submit(d)
    p.pump(1.0)


def _order(p: Player) -> Any:
    s = p.screen("outbound", "Đơn xuất")
    so_no = doc_number("so")
    p.pick(s.order_panel, lambda r: r.get("erp_order_number") == so_no, f"đơn {so_no}")
    p.wait(lambda: s.order is not None, "mở đơn xuất")
    return s


def _allocate(p: Player) -> None:
    s = _order(p)
    p.click("Cấp phát tồn", s)
    d = p.dialog()
    p.fill(d, strategy="FEFO")
    p.submit(d)
    p.wait(
        lambda: any(float(ln.get("qty_allocated") or 0) > 0 for ln in s.order.get("lines") or []),
        "cấp phát",
    )
    p.pump(1.0)
    p.click("Giao soạn hàng", s)
    d = p.dialog()
    p.fill(d, picker="nv_soan")
    p.submit(d)
    p.wait(lambda: s.order.get("status") == "PICKING", "giao soạn hàng")
    p.pump(0.8)


def _pick(p: Player) -> None:
    s = p.screen("outbound", "Soạn hàng của tôi")
    so_no = doc_number("so")
    rows: list[Row] = list(s.pick_panel.table.rows)
    for i in range(len(rows)):  # phiên soạn có dòng của đơn demo
        setattr(s, "session", None)  # noqa: B010 - để chờ phiên vừa chọn tải xong
        s.pick_panel.table.tree.selection_set(str(i))
        p.wait(lambda: s.session is not None, "mở phiên soạn")
        if any(ln.get("erp_order_number") == so_no for ln in s.session.get("lines") or []):
            break
    else:
        raise StepFailed(f"Không thấy phiên soạn của đơn {so_no}")
    p.pump(0.6)
    for _ in range(20):
        lines = s.session.get("lines") or []
        if all(ln.get("status") == "PICKED" for ln in lines):
            break
        p.click("Xác nhận soạn dòng", s)
        d = p.dialog()
        p.pump(0.8)
        p.submit(d)
        p.wait(lambda: s.session is not None, "xác nhận soạn")
        p.pump(0.6)


def _pack_and_issue(p: Player) -> None:
    s = _order(p)
    p.click("Đóng gói", s)
    d = p.dialog()
    p.fill(d, weight_kg="6.5")
    p.submit(d)
    p.wait(lambda: s.order.get("status") == "READY_TO_SHIP", "đóng gói")
    p.pump(0.8)
    p.click("Lập phiếu xuất", s)
    d = p.dialog()
    p.pump(0.8)
    p.submit(d)
    p.wait(lambda: s._gi(s.order) is not None, "lập phiếu xuất")
    p.pump(1.0)


def _ship(p: Player) -> None:
    s = _order(p)
    p.click("Xác nhận xuất", s)
    d = p.dialog()
    p.fill(d, driver="Nguyễn Văn Tài")
    p.submit(d)
    p.wait(lambda: "Đã xuất kho" in s.notice.cget("text"), "xác nhận xuất")
    p.pump(1.0)


def _sync_queue(p: Player) -> None:
    s = p.screen("erp")
    p.click("Chạy hàng đợi", s)
    p.wait(what="chạy hàng đợi")
    p.pump(1.5)


def _cc_create(p: Player) -> None:
    s = p.screen("cycle_count")
    p.click("Tạo phiếu kiểm kê", s)
    d = p.dialog()
    p.fill(d, locations=[COUNT_LOCATION])
    p.submit(d)
    p.wait(lambda: s.sheet is not None, "tạo phiếu kiểm kê")
    p.memo["cc"] = str(s.sheet.get("sheet_number"))
    p.pump(0.8)


def _cc_sheet(p: Player) -> Any:
    s = p.screen("cycle_count")
    p.pick(
        s.panel,
        lambda r: ours(
            p, "cc", r.get("sheet_number"), r.get("status") not in ("CLOSED", "CANCELLED")
        ),
        "phiếu kiểm kê",
    )
    p.wait(lambda: s.sheet is not None, "mở phiếu kiểm kê")
    return s


def _cc_count(p: Player) -> None:
    s = _cc_sheet(p)
    rows = s.panel.lines.rows
    idx = next((i for i, r in enumerate(rows) if r.get("location_code") == COUNT_LOCATION), 0)
    s.panel.lines.tree.selection_set(str(idx))
    p.pump(0.6)
    p.click("Ghi số đếm", s)
    d = p.dialog()
    p.fill(d, qty="37")
    p.submit(d)
    p.pump(1.0)


def _cc_approve(p: Player) -> None:
    s = _approval_open(p, "cc", "CC")
    p.click("Duyệt", s)
    d = p.dialog()
    p.fill(d, note="Điều chỉnh tồn theo số đếm thực tế")
    p.submit(d)
    p.pump(0.8)


def _cc_close(p: Player) -> None:
    s = _cc_sheet(p)
    p.click("Đóng phiếu", s)
    p.wait(lambda: "Đã đóng" in s.notice.cget("text"), "đóng phiếu")
    p.pump(1.0)


# ---------------------------------------------------------------------- phần 5: trường hợp xấu
LOCK_USER = "nv_kiemke"  # tài khoản bị khóa thử (đã xong việc ở phần 4)
UNKNOWN_USER = "khach_la"  # tên không có trong hệ thống
WRONG_PASSWORD = "nham-mat-khau"
LOCKED_TEXT = "đã bị khóa"


def _wrong_password_once(p: Player) -> None:
    message = p.attempt_login(LOCK_USER, WRONG_PASSWORD)
    if LOCKED_TEXT in message:
        raise StepFailed(
            f"{LOCK_USER} đang bị khóa từ lần chạy trước: admin mở khóa ở Dữ liệu nguồn → "
            "Người dùng rồi chạy lại bước này"
        )
    if "Còn" not in message:
        raise StepFailed(f"Server không báo số lần thử còn lại: {message}")
    p.note = f"Server từ chối (401): {message}\nConsole server ghi gói LOGIN trả 401."


def _wrong_password_until_locked(p: Player) -> None:
    tries: list[str] = []
    for _ in range(10):
        message = p.attempt_login(LOCK_USER, WRONG_PASSWORD)
        tries.append(message)
        p.panel.detail.configure(text=f"Lần gõ sai tiếp theo: {message}")
        if LOCKED_TEXT in message:
            break
    else:
        raise StepFailed("Gõ sai 10 lần mà tài khoản chưa bị khóa")
    p.note = f"Gõ sai thêm {len(tries)} lần. Lần cuối (403): {tries[-1]}"


def _correct_password_while_locked(p: Player) -> None:
    message = p.attempt_login(LOCK_USER, PASSWORD)
    if LOCKED_TEXT not in message:
        raise StepFailed(f"Server không báo tài khoản bị khóa: {message}")
    p.note = f"Mật khẩu đúng vẫn bị chặn (403): {message}"


def _unknown_user(p: Player) -> None:
    message = p.attempt_login(UNKNOWN_USER, WRONG_PASSWORD)
    p.note = (
        f"Server từ chối (401): {message}\n"
        "Giống hệt sai mật khẩu với tài khoản thật, nên không đoán được tên nào có thật;\n"
        "server vẫn ghi lại tên đã gõ và IP."
    )


def _audit_tab(p: Player) -> tuple[Any, int]:
    from desktop.screens.lists import AUDIT_TAB

    s = p.screen("master_data", AUDIT_TAB)
    return s, [t.title for t in s.visible].index(AUDIT_TAB)


def _audit_view(p: Player) -> None:
    s, i = _audit_tab(p)
    box = s.filters[i]
    box.focus_set()
    box.current(1)  # Lỗi đăng nhập & khóa tài khoản
    box.event_generate("<<ComboboxSelected>>")
    p.pump(0.3)
    p.wait(what="tải nhật ký")
    rows: list[Row] = list(s.tables[i].rows)

    def about(r: Row, name: str) -> bool:
        values = r.get("new_values")
        typed = values.get("username") if isinstance(values, dict) else None
        return name in (r.get("target_username"), typed)

    # chỉ đếm lượt chạy này: lần khóa mới nhất, các lần sai 1..N trước nó và mọi dòng sau nó
    mine = [r for r in rows if about(r, LOCK_USER)]  # mới nhất trước
    lock_at = next(
        (n for n, r in enumerate(mine) if r.get("action_code") == "ACCOUNT_LOCKED"), None
    )
    if lock_at is None:
        raise StepFailed(f"Nhật ký chưa có dòng khóa tài khoản của {LOCK_USER}")
    run = mine[: lock_at + 1]
    for r in mine[lock_at + 1 :]:
        if r.get("action_code") != "LOGIN_FAILED":
            break  # lần khóa của lượt chạy trước
        run.append(r)
        values = r.get("new_values")
        if isinstance(values, dict) and values.get("failed_login_attempts") == 1:
            break
    locked = [mine[lock_at]]
    failed = [r for r in run if r.get("action_code") == "LOGIN_FAILED"]
    since = int(locked[0].get("audit_id") or 0)
    unknown = [r for r in rows if about(r, UNKNOWN_USER) and int(r.get("audit_id") or 0) > since]
    idx = rows.index(locked[0])
    s.tables[i].tree.selection_set(str(idx))
    s.tables[i].tree.see(str(idx))
    p.pump(1.5)
    ips = sorted({str(r.get("ip_address")) for r in failed if r.get("ip_address")})
    p.note = (
        f"Nhật ký (bảng audit_logs, lệnh AUDIT_LIST):\n"
        f"  • {len(failed)} dòng Đăng nhập thất bại của {LOCK_USER}"
        " (sai mật khẩu, gõ khi đã khóa)\n"
        f"  • {len(locked)} dòng Khóa tài khoản, người thao tác: Hệ thống (tô đỏ)\n"
        f"  • {len(unknown)} dòng tên không tồn tại «{UNKNOWN_USER}»\n"
        f"Mỗi dòng có giờ, IP máy gửi ({', '.join(ips) or 'không rõ'}), lần sai thứ mấy."
    )


def _unlock(p: Player) -> None:
    from desktop.screens.lists import USERS_TAB

    s = p.screen("master_data", USERS_TAB)
    table = s.users_table
    p.wait(what="tải người dùng")
    rows: list[Row] = list(table.rows)
    idx = next((n for n, r in enumerate(rows) if r.get("username") == LOCK_USER), None)
    if idx is None:
        raise StepFailed(f"Không thấy {LOCK_USER} trong danh sách người dùng")
    if rows[idx].get("status") == "ACTIVE":
        raise StepFailed(f"{LOCK_USER} không ở trạng thái khóa")
    table.tree.selection_set(str(idx))
    table.tree.see(str(idx))
    p.pump(0.8)
    p.press(s.unlock_btn)

    def unlocked() -> bool:
        return any(
            r.get("username") == LOCK_USER
            and r.get("status") == "ACTIVE"
            and not r.get("failed_login_attempts")
            for r in table.rows
        )

    p.wait(unlocked, "mở khóa")
    p.note = (
        f"{LOCK_USER}: Đang hoạt động, sai mật khẩu về 0; nhật ký ghi thêm dòng Sửa người dùng."
    )
    p.pump(1.0)


def _login_again(p: Player) -> None:
    p.note = f"{LOCK_USER} đăng nhập lại được sau khi admin mở khóa."
    p.pump(1.0)


def _dashboard_admin(p: Player) -> None:
    s = p.screen("dashboard")
    p.click("Làm mới", s)
    p.wait(what="tải tổng quan")
    p.note = (
        "Admin thấy cùng số liệu như ban giám đốc (quyền QL-8.1, chỉ xem). "
        "Các màn nghiệp vụ khác vẫn bị chặn: admin không xem tồn kho chi tiết, không duyệt, "
        "không xuất nhập."
    )
    p.pump(1.0)


# ---------------------------------------------------------------------- phần 6: sự cố
DB_CONTAINER = "abest-wms-postgres"


def _docker(*args: str) -> str:
    try:
        done = subprocess.run(
            ["docker", *args], capture_output=True, text=True, timeout=60, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise StepFailed(
            f"Không chạy được docker ({exc}). Bước này chạy trên máy A, máy có CSDL Docker."
        ) from exc
    if done.returncode != 0:
        raise StepFailed(f"docker {' '.join(args)}: {done.stderr.strip() or done.stdout.strip()}")
    return done.stdout.strip()


def db_stop() -> None:
    """Tắt CSDL thật (container PostgreSQL); dữ liệu nằm trong volume nên không mất."""
    _docker("stop", "-t", "5", DB_CONTAINER)


def db_start() -> None:
    _docker("start", DB_CONTAINER)
    end = time.monotonic() + 60
    while time.monotonic() < end:
        if _docker("inspect", "-f", "{{.State.Health.Status}}", DB_CONTAINER) == "healthy":
            return
        time.sleep(1)
    raise StepFailed("CSDL chưa sẵn sàng sau 60 giây: xem docker ps trên máy A")


# test thay bằng hàm giả lập CSDL tắt/bật trong tiến trình
DB_STOP: Callable[[], None] = db_stop
DB_START: Callable[[], None] = db_start


def _calls(p: Player, calls: list[tuple[str, dict[str, Any]]]) -> list[Row]:
    """Gửi lần lượt các lệnh qua kết nối của client; trả về phản hồi (lỗi hoặc thành công)."""
    got: list[Row] = []
    for cmd, data in calls:
        p.app.net.call(
            cmd,
            data,
            on_ok=lambda _d, r, cmd=cmd: got.append({"cmd": cmd, "status": r.get("status")}),
            on_err=lambda e, cmd=cmd: got.append({"cmd": cmd, **e}),
        )
    p.wait(lambda: len(got) == len(calls), "server trả lời")
    return got


def _bad_requests(p: Player) -> None:
    got = _calls(
        p,
        [
            ("AUDIT_LIST", {}),  # chỉ admin (AD-1)
            ("XOA_TOAN_BO_KHO", {}),  # lệnh không tồn tại
            ("GRN_GET", {}),  # thiếu grn_id
        ],
    )
    codes = [str(r.get("code")) for r in got]
    if codes != ["FORBIDDEN", "UNKNOWN_COMMAND", "VALIDATION_ERROR"]:
        raise StepFailed(f"Server trả mã khác mong đợi: {codes}")
    lines = [f"  • {r['cmd']}: {r['code']}: {r.get('message', '')}" for r in got]
    p.note = (
        "Server từ chối cả ba, kết nối vẫn mở:\n"
        + "\n".join(lines)
        + "\nKhung Nhật ký gói tin ở client có đủ ba lượt hỏi đáp."
    )
    p.pump(1.5)


def _garbage_packet(p: Player) -> None:
    host, port = p.app.server
    with socket.create_connection((str(host), int(port)), timeout=10) as raw:
        body = b"day khong phai JSON"
        raw.sendall(struct.pack("!I", len(body)) + body)
        head = raw.recv(4)
        size = struct.unpack("!I", head)[0] if len(head) == 4 else 0
        data = b""
        while len(data) < size:
            chunk = raw.recv(size - len(data))
            if not chunk:
                break
            data += chunk
        closed = raw.recv(1) == b""
    reply = json.loads(data.decode("utf-8")) if data else {}
    code = (reply.get("error") or {}).get("code")
    if code != "PROTOCOL_ERROR" or not closed:
        raise StepFailed(f"Server không trả PROTOCOL_ERROR rồi đóng kết nối: {reply}")
    ok = _calls(p, [("PING", {})])
    if ok[0].get("status") != 200:
        raise StepFailed(f"Client đang dùng bị ảnh hưởng: {ok[0]}")
    p.note = (
        f"Chương trình lạ gửi {len(body)} byte không phải JSON. Server trả {code} "
        f"({reply['error'].get('message', '')}) rồi đóng riêng kết nối đó.\n"
        "Client đang dùng vẫn chạy bình thường (PING trả 200)."
    )
    p.pump(1.5)


def _network_drop(p: Player) -> None:
    app = p.app
    client = app.net.client
    sock = getattr(client, "_sock", None)
    if sock is None:
        raise StepFailed("Client chưa kết nối")
    lost: list[str] = []

    def on_disconnect(message: str) -> None:  # thay hộp thoại "Mất kết nối" bằng dòng trên bảng
        lost.append(message)
        app.user = None
        app.local = None
        app.show_connect()

    saved = app.net.on_disconnect
    app.net.on_disconnect = on_disconnect
    try:
        # đóng kiểu "rút dây mạng": gửi RST thay vì chào tạm biệt, server thấy kết nối bị cắt
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        sock.close()
        app.net.call("PING")
        p.wait(lambda: bool(lost), "client phát hiện mất kết nối")
    finally:
        app.net.on_disconnect = saved
    p.note = (
        f"Client báo: {lost[0]}. Cửa sổ quay về màn Kết nối, không văng.\n"
        "Server ghi: client ngắt kết nối đột ngột (ConnectionResetError); "
        "các client khác chạy tiếp."
    )
    p.pump(1.5)


def _reconnect(p: Player) -> None:
    app = p.app
    if app.net.connected:
        raise StepFailed("Client vẫn đang kết nối, không cần kết nối lại")
    p.press(app.connect_btn)
    p.wait(lambda: app.local is not None and hasattr(app, "user_entry"), "kết nối lại")
    p.pump(0.6)
    p.login(RECONNECT_USER)
    p.note = f"Kết nối mới (cổng client {app.local[1]}), {RECONNECT_USER} đăng nhập và làm tiếp."
    p.pump(1.0)


def _refresh_errors(p: Player) -> list[str]:
    """Bấm Làm mới Tổng quan; trả về lỗi server (màn hiện dòng chữ đỏ phía trên cảnh báo)."""
    s = p.screen("dashboard")
    p.click("Làm mới", s)
    p.wait(what="server trả lời")
    p.pump(0.5)
    return list(s.errors.values())


DB_DOWN_TEXT = "Máy chủ CSDL không phản hồi"


def server_is_local(host: str) -> bool:
    """Server chạy trên chính máy này (được điều khiển Docker của CSDL)?"""
    try:
        ip = socket.gethostbyname(host)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect((ip, 9))  # UDP connect không gửi gói nào, chỉ chọn đường đi
            return bool(ip.startswith("127.") or probe.getsockname()[0] == ip)
    except OSError:
        return False


def _db_control(p: Player, action: Callable[[], None], command: str) -> None:
    """Tắt/bật CSDL: tự làm nếu server ở máy này, không thì nhờ người trình bày gõ trên máy A."""
    if server_is_local(str(p.app.server[0])):
        p.panel.detail.configure(text=f"Đang chạy: {command} …")
        p.pump(0.2)
        action()
        return
    p.panel.show(
        f"Trên máy A (máy server), gõ: {command}",
        "Trình diễn đang chạy ở máy khác máy server nên không tự điều khiển được Docker của CSDL. "
        "Gõ lệnh trên vào PowerShell máy A, đợi lệnh chạy xong (bật lại thì chờ thêm khoảng 5 "
        "giây cho CSDL sẵn sàng) rồi bấm Bước tiếp.",
    )
    p.wait_go()


def _db_down(p: Player) -> None:
    _db_control(p, DB_STOP, f"docker stop {DB_CONTAINER}")
    errors = _refresh_errors(p)
    if not errors or not all(DB_DOWN_TEXT in e for e in errors):
        raise StepFailed(f"Mong đợi lỗi DB_UNAVAILABLE, server trả: {errors or 'thành công'}")
    p.note = (
        f"CSDL đã tắt. Client nhận 503 DB_UNAVAILABLE, hiện chữ đỏ trên Tổng quan: {errors[0]}\n"
        "Server vẫn chạy, không văng; tab Sự cố & CSDL trên màn hình server ghi lỗi kèm cách xử lý."
    )
    p.pump(1.5)


def _db_up(p: Player) -> None:
    _db_control(p, DB_START, f"docker start {DB_CONTAINER}")
    errors = _refresh_errors(p)
    if errors:
        raise StepFailed(f"CSDL bật lại nhưng server vẫn báo lỗi: {errors[0]}")
    p.note = "CSDL chạy lại; Làm mới thành công, không cần khởi động lại server hay client."
    p.pump(1.0)


RECONNECT_USER = "nv_soan"


# ---------------------------------------------------------------- phần 7: ngoại lệ client-server
def _ask(p: Player, cmd: str, data: Row | None = None) -> Row:
    """Gửi một lệnh qua kết nối của client; trả về ``{"ok", "data"}`` hoặc lỗi server."""
    got: list[Row] = []
    p.app.net.call(
        cmd,
        data or {},
        on_ok=lambda d, _r: got.append({"ok": True, "data": d}),
        on_err=lambda e: got.append({"ok": False, **e}),
    )
    p.wait(lambda: bool(got), f"server trả lời {cmd}")
    return got[0]


def _other_client(p: Player, who: str) -> SocketClient:
    """Kết nối socket thứ hai tới cùng server: đóng vai một máy khác dùng cùng tài khoản."""
    host, port = p.app.server
    other = SocketClient(str(host), int(port), timeout=30)
    other.connect()
    reply = other.login(who, PASSWORD)
    if not reply.get("ok"):
        other.close()
        raise StepFailed(f"Máy khác không đăng nhập được {who}: {reply.get('error')}")
    return other


def _logout(p: Player) -> None:
    app = p.app
    if app.user is not None:
        p.click("Đăng xuất", app)
        p.wait(lambda: app.user is None and hasattr(app, "user_entry"), "về màn đăng nhập")
        p.pump(0.6)


def _not_logged_in(p: Player) -> None:
    _logout(p)
    got = _calls(p, [("TASK_LIST", {}), ("INV_BALANCES", {})])
    codes = [str(r.get("code")) for r in got]
    if codes != ["AUTH_REQUIRED", "AUTH_REQUIRED"]:
        raise StepFailed(f"Server không chặn lệnh khi chưa đăng nhập: {codes}")
    port = p.app.local[1] if p.app.local else "?"
    p.note = (
        f"Kết nối vẫn mở (cổng client {port}) nhưng phiên đăng nhập gắn với kết nối đã bị xóa khi "
        f"đăng xuất. Cả hai lệnh nhận 401 AUTH_REQUIRED: {got[0].get('message', '')}.\n"
        "Không cần token: server biết ai đang dùng nhờ kết nối, đăng xuất là hết quyền ngay."
    )
    p.pump(1.5)


def _free_port() -> int:
    """Một cổng trên máy này không có chương trình nào nghe."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _set_entry(p: Player, entry: Any, value: str) -> None:
    entry.delete(0, "end")
    p.type_into(entry, value)


def _no_server(p: Player) -> None:
    app = p.app
    _logout(p)
    p.click("Ngắt kết nối", app)
    p.wait(lambda: app.local is None and app.connect_btn.winfo_exists(), "về màn Kết nối")
    p.pump(0.6)
    port = _free_port()
    _set_entry(p, app.host_entry, "127.0.0.1")
    _set_entry(p, app.port_entry, str(port))
    p.press(app.connect_btn)
    p.wait(lambda: bool(app.connect_msg.cget("text")), "client báo lỗi kết nối")
    if app.local is not None:
        raise StepFailed(f"Có chương trình đang nghe ở 127.0.0.1:{port}")
    p.note = (
        f"Không có server nào ở 127.0.0.1:{port}. Client báo: {app.connect_msg.cget('text')}\n"
        "Cửa sổ vẫn ở màn Kết nối, không treo, không văng; sửa địa chỉ là kết nối lại được."
    )
    p.pump(1.5)


def _connect_back(p: Player) -> None:
    from desktop.app import load_settings

    app = p.app
    saved = load_settings()  # địa chỉ của lần kết nối thành công gần nhất
    if not saved.get("host") or not saved.get("port"):
        raise StepFailed("Không biết địa chỉ server: gõ lại IP, cổng rồi bấm Bước tiếp")
    _set_entry(p, app.host_entry, str(saved["host"]))
    _set_entry(p, app.port_entry, str(saved["port"]))
    _reconnect(p)


def _task_conflict(p: Player) -> None:
    created = _ask(
        p,
        "TASK_CREATE",
        {
            "body": {
                "task_type": "INTERNAL_MOVE",
                "stage": "CAT_HANG",
                "ref_doc_type": "DEMO",
                "ref_doc_id": str(uuid.uuid4()),
            }
        },
    )
    if not created["ok"]:
        raise StepFailed(f"Không tạo được nhiệm vụ thử: {created.get('message')}")
    task_id, version = created["data"]["task_id"], created["data"]["version_no"]
    with _other_client(p, str(p.app.user["username"])) as other:
        first = other.request(
            "TASK_PRIORITY",
            {"task_id": task_id, "body": {"priority": "URGENT", "version_no": version}},
        )
    if not first.get("ok"):
        raise StepFailed(f"Máy khác không đổi được ưu tiên: {first.get('error')}")
    late = _ask(
        p,
        "TASK_PRIORITY",
        {"task_id": task_id, "body": {"priority": "HIGH", "version_no": version}},
    )
    if late.get("code") != "VERSION_CONFLICT":
        raise StepFailed(f"Mong đợi VERSION_CONFLICT, server trả: {late}")
    fresh = _ask(p, "TASK_GET", {"task_id": task_id})["data"]
    retry = _ask(
        p,
        "TASK_PRIORITY",
        {"task_id": task_id, "body": {"priority": "HIGH", "version_no": fresh["version_no"]}},
    )
    if not retry["ok"]:
        raise StepFailed(f"Tải lại rồi sửa vẫn lỗi: {retry.get('message')}")
    _ask(  # dọn nhiệm vụ thử
        p,
        "TASK_CANCEL",
        {
            "task_id": task_id,
            "body": {
                "cancel_reason": "Nhiệm vụ thử của phần trình diễn",
                "version_no": retry["data"]["version_no"],
            },
        },
    )
    current = (late.get("details") or {}).get("current_version_no")
    p.note = (
        f"Hai máy cùng mở nhiệm vụ ở phiên bản {version}. Máy kia lưu trước (Khẩn, phiên bản "
        f"{current}); máy này lưu sau nhận 409 VERSION_CONFLICT: {late.get('message')}.\n"
        f"Tải lại thấy phiên bản {fresh['version_no']} rồi sửa thì được; không ai ghi đè ai. "
        "Nhiệm vụ thử đã được hủy."
    )
    p.pump(1.5)


def _propose_adjustment(p: Player) -> str:
    """Thủ kho (máy khác) đề xuất giảm 1 đơn vị tồn: tạo hồ sơ chờ quản lý duyệt."""
    with _other_client(p, "thukho") as tk_client:
        rows = tk_client.request("INV_BALANCES", {"limit": 50}).get("data") or []
        for row in rows:
            if float(row.get("qty_available") or 0) < 1:
                continue
            reply = tk_client.request(
                "STOCK_ADJ_PROPOSE",
                {
                    "body": {
                        "adjustment_type": "ADJUSTMENT",
                        "location_id": row["location_id"],
                        "sku_id": row["sku_id"],
                        "lot_id": row.get("lot_id"),
                        "qty_adjustment": "-1",
                        "reason_code": "DISCREPANCY_SHORT",
                    }
                },
            )
            if reply.get("ok"):
                return str(reply["data"]["approval_id"])
    raise StepFailed("Không tạo được đề xuất điều chỉnh tồn để duyệt thử")


def _approval_conflict(p: Player) -> None:
    approval_id = _propose_adjustment(p)
    s = p.screen("approvals")
    p.click("Làm mới", s)
    p.pick(s.panel, lambda r: str(r.get("approval_id")) == approval_id, "hồ sơ vừa đề xuất")
    p.wait(lambda: s.detail is not None and str(s.btn_approve["state"]) == "normal", "khóa hồ sơ")
    version = s.detail["version_no"]
    with _other_client(p, str(p.app.user["username"])) as other:
        first = other.request(
            "APPROVAL_REJECT",
            {
                "approval_id": approval_id,
                "body": {"rejection_reason": "Máy khác trả hồ sơ về", "version_no": version},
            },
        )
    if not first.get("ok"):
        raise StepFailed(f"Máy khác không xử lý được hồ sơ: {first.get('error')}")
    p.click("Duyệt", s)
    d = p.dialog()
    p.fill(d, note="Đồng ý điều chỉnh")
    message = p.submit(d, expect_error=True)
    p.panel.show(p.panel.caption.cget("text"), f"Server chặn: {message}")
    d.grab_release()
    p.pump(3.0)
    d.destroy()
    p.click("Làm mới", s)  # hồ sơ đã từ chối rời hàng chờ
    p.wait(what="tải lại hàng chờ")
    if any(str(r.get("approval_id")) == approval_id for r in s.panel.table.rows):
        if str((s.detail or {}).get("status", "")).startswith("PENDING"):
            raise StepFailed("Hồ sơ vẫn ở trạng thái chờ duyệt sau khi máy kia đã từ chối")
    p.note = (
        f"Máy kia đã từ chối hồ sơ trước. Bấm Duyệt trên máy này, server trả 409: {message}\n"
        "Hồ sơ không bị xử lý hai lần, tồn kho không bị điều chỉnh; Làm mới thì hồ sơ rời hàng chờ."
    )
    p.pump(1.0)


def _po_again(p: Player) -> None:
    result = _push_file(p, sample("po"))
    if "INBOUND_PO_DUPLICATE" not in result:
        raise StepFailed(f"Mong đợi INBOUND_PO_DUPLICATE, server trả: {result}")
    p.note = (
        f"Server từ chối: {result}\nKhông tạo phiếu thứ hai; dòng nhật ký đồng bộ vẫn ghi lần "
        "nhận lỗi để đối soát với ERP."
    )
    p.pump(1.5)


def _po_bad(p: Player) -> None:
    result = _push_file(p, BAD_PO_FILE)
    if "VALIDATION_ERROR" not in result and "không hợp lệ" not in result:
        raise StepFailed(f"Mong đợi lỗi dữ liệu, server trả: {result}")
    p.note = f"Server kiểm tra tệp trước khi ghi, trả 422 kèm từng trường sai:\n{result}"
    p.pump(1.5)


# ---------------------------------------------------------------------- phần 0: giới thiệu
def _help(p: Player) -> None:
    """Gói HELP: server tự liệt kê lệnh, nhóm theo phân hệ (không cần đăng nhập)."""
    got: list[Row] = []
    p.app.net.call("HELP", on_ok=lambda data, _r: got.extend(data or []))
    p.wait(lambda: bool(got), "server trả danh sách lệnh")
    p.commands = got
    groups: dict[str, int] = {}
    for c in got:
        groups[str(c.get("group"))] = groups.get(str(c.get("group")), 0) + 1
    p.note = f"Server hỗ trợ {len(got)} lệnh: " + ", ".join(f"{g} {n}" for g, n in groups.items())
    p.pump(1.0)


def _subsystem(group: str, screen_id: str | None, functions: str, modules: str) -> Any:
    """Một phân hệ: mở màn hình trên client, ghi chức năng, mô đun, lệnh socket lên bảng."""

    def run(p: Player) -> None:
        if screen_id is not None:
            p.screen(screen_id)
        cmds = [str(c.get("cmd")) for c in p.commands if c.get("group") == group]
        mod, server_file, client_file = modules.split(" · ")
        p.note = (
            f"Chức năng: {functions}\n"
            f"Mô đun {mod}\n"
            f"  • server: {server_file}\n"
            f"  • client: {client_file}\n"
            f"Lệnh socket ({len(cmds)}): {', '.join(cmds) or 'gửi HELP để xem'}"
        )
        p.panel.detail.configure(text=p.note)
        p.pump(1.5)

    return run


H = "server/socket_app/handlers/"
D = "desktop/screens/"
SUBSYSTEMS: list[tuple[str, str, str | None, str, str]] = [
    # (phân hệ, tài khoản, màn hình, chức năng, mô đun) — theo bảng 8.6 (mục 8.5) của báo cáo
    (
        "Xác thực",
        "thukho",
        None,
        "đăng nhập, phiên theo kết nối, đổi mật khẩu, khóa tài khoản khi sai mật khẩu, "
        "nhật ký kiểm toán",
        f"MOD-10 · {H}auth.py · desktop/app.py",
    ),
    (
        "Nhập kho",
        "thukho",
        "inbound",
        "mở phiếu nhận từ PO, đếm mù, chốt đếm, đếm lại, nhập tồn, gợi ý vị trí, cất pallet",
        f"MOD-01, MOD-02 · {H}inbound.py · {D}inbound.py",
    ),
    (
        "Xuất kho",
        "thukho",
        "outbound",
        "cấp phát FEFO/FIFO, phiên soạn, xác nhận soạn, ngoại lệ, đóng gói, phiếu xuất",
        f"MOD-03 · {H}outbound.py · {D}outbound.py",
    ),
    (
        "Kiểm kê",
        "thukho",
        "cycle_count",
        "tạo phiếu khóa vị trí, đếm mù, đếm lại, đóng phiếu, ghi điều chỉnh tồn",
        f"MOD-05 · {H}cycle_count.py · {D}cycle_count.py",
    ),
    (
        "Phê duyệt",
        "thukho",
        "approvals",
        "hồ sơ lệch D1/D2/D3, khóa xem, duyệt, yêu cầu đếm lại, chuyển cấp, từ chối",
        f"MOD-07 · {H}approvals.py · {D}approvals.py",
    ),
    (
        "Nhiệm vụ",
        "thukho",
        "tasks",
        "task của tôi và toàn kho, giao, nhận, đổi ưu tiên, tự giao",
        f"MOD-06 · {H}tasks.py · {D}lists.py",
    ),
    (
        "Tồn kho",
        "thukho",
        "inventory",
        "số dư theo SKU, vị trí, lô, hạn dùng; lịch sử giao dịch; pallet",
        f"MOD-05 · {H}inventory.py · {D}inventory.py",
    ),
    (
        "Tổng quan",
        "thukho",
        "dashboard",
        "số liệu task, tồn kho, đơn hàng; cảnh báo lô sắp hết hạn",
        f"MOD-09 · {H}dashboard.py · {D}dashboard.py",
    ),
    (
        "Tích hợp ERP/TMS",
        "admin",
        "erp",
        "ERP gửi PO, ASN, SO bằng tệp JSON; giả lập lỗi hệ thống ngoài; hàng đợi đồng bộ",
        f"MOD-11 · {H}integrations.py · {D}erp.py",
    ),
    (
        "Dữ liệu nguồn",
        "admin",
        "master_data",
        "11 danh mục (kho, khu, vị trí, SKU, NCC, khách hàng…), cấu hình kho, người dùng",
        f"MOD-10 · {H}master_data.py · {D}lists.py",
    ),
]

P0 = "Phần 0 · Phân hệ → chức năng → mô đun"
P1, P2, P3, P4, P5, P6, P7 = (
    "Phần 1 · Ban giám đốc mở đầu",
    "Phần 2 · Nhập kho có lệch",
    "Phần 3 · Xuất kho",
    "Phần 4 · Kiểm kê",
    "Phần 5 · Trường hợp xấu: hệ thống ghi nhật ký",
    "Phần 6 · Sự cố giao thức, mạng và CSDL",
    "Phần 7 · Ngoại lệ client-server và tệp ERP",
)

STEPS: list[Step] = [
    Step(
        P0,
        "A",
        "",
        "Gửi HELP: server liệt kê lệnh theo phân hệ",
        "Danh sách 93 lệnh, nhóm theo 10 phân hệ và lệnh hệ thống",
        _help,
    ),
    *(
        Step(
            P0,
            "A",
            who,
            f"Phân hệ {group}",
            f"Màn {group} trên client; chức năng, mô đun, lệnh socket của phân hệ",
            _subsystem(group, screen_id, functions, modules),
        )
        for group, who, screen_id, functions, modules in SUBSYSTEMS
    ),
    Step(
        P1,
        "A",
        "bgd",
        "Xem Tổng quan",
        "Cảnh báo lô hết hạn, lô cận hạn, SKU dưới tồn tối thiểu",
        _dashboard,
    ),
    Step(
        P2,
        "A",
        "admin",
        "ERP gửi đơn mua: gói tin kèm file po-demo-001.json",
        "Server nhận PO-DEMO-001 (10 bộ SKU-GEN-008)",
        _erp_push("po"),
    ),
    Step(
        P2,
        "B",
        "nv_nhan",
        "Mở phiếu nhận hàng từ PO-DEMO-001",
        "Phiếu mới, không hiện số lượng đặt (đếm mù)",
        _grn_open,
    ),
    Step(
        P2,
        "B",
        "nv_nhan",
        "Ghi số đếm: tốt 8, hư 1 → Chốt đếm",
        "Lệch so với PO: phiếu chờ Thủ kho duyệt",
        _grn_count,
    ),
    Step(
        P2,
        "A",
        "thukho",
        "Phê duyệt → Yêu cầu đếm lại",
        "Hồ sơ mở lại để đếm lại",
        _request_recount,
    ),
    Step(
        P2,
        "B",
        "nv_nhan",
        "Thử tự đếm lại phiếu của mình",
        "Server chặn: người đếm lại phải khác người đếm trước",
        _recount("10", blocked=True),
    ),
    Step(
        P2,
        "B",
        "nv_nhan2",
        "Đếm lại: tốt 10, hư 0",
        "Khớp đủ 10: phiếu tự duyệt",
        _recount("10", blocked=False),
    ),
    Step(P2, "B", "nv_nhan", "Hoàn tất nhập tồn", "Tồn tăng, tạo pallet chờ cất", _grn_complete),
    Step(P2, "B", "nv_cat", "Cất pallet vào vị trí gợi ý", "Pallet đã cất vào kệ", _putaway),
    Step(
        P3,
        "A",
        "admin",
        "ERP gửi đơn xuất: gói tin kèm file so-demo-001.json",
        "Server nhận SO-DEMO-001",
        _erp_push("so"),
    ),
    Step(
        P3,
        "A",
        "thukho",
        "Cấp phát tồn (FEFO) → Giao soạn hàng cho nv_soan",
        "Hàng được giữ cho đơn, đơn đang soạn",
        _allocate,
    ),
    Step(P3, "B", "nv_soan", "Xác nhận soạn từng dòng", "Đơn đã soạn xong", _pick),
    Step(
        P3,
        "B",
        "nv_dongoi",
        "Đóng gói → Lập phiếu xuất",
        "Có phiếu xuất và mã vận đơn TMS",
        _pack_and_issue,
    ),
    Step(P3, "B", "nv_dongoi", "Xác nhận xuất, tài xế ký nhận", "Đã xuất kho, tồn bị trừ", _ship),
    Step(
        P3,
        "A",
        "quanly",
        "Chạy hàng đợi gửi ERP",
        "Phiếu nhận, phiếu xuất gửi sang ERP",
        _sync_queue,
    ),
    Step(P3, "A", "bgd", "Tổng quan → Làm mới", "Số phiếu nhận, đơn xuất hôm nay tăng", _dashboard),
    Step(
        P4,
        "A",
        "thukho",
        f"Tạo phiếu kiểm kê vị trí {COUNT_LOCATION}",
        "Vị trí bị khóa trong lúc kiểm",
        _cc_create,
    ),
    Step(
        P4,
        "B",
        "nv_kiemke",
        "Đếm mù: ghi 37",
        "Không thấy số sổ sách (40); lệch 3 tạo hồ sơ duyệt",
        _cc_count,
    ),
    Step(P4, "A", "thukho", "Phê duyệt hồ sơ kiểm kê", "Hồ sơ đã duyệt", _cc_approve),
    Step(
        P4, "A", "thukho", "Đóng phiếu kiểm kê", "Tồn điều chỉnh 40 → 37, vị trí mở khóa", _cc_close
    ),
    Step(
        P5,
        "B",
        "",
        f"{LOCK_USER} gõ sai mật khẩu",
        "Server từ chối, báo còn 4 lần thử trước khi khóa",
        _wrong_password_once,
    ),
    Step(
        P5,
        "B",
        "",
        "Gõ sai tiếp đến khi bị khóa",
        "Lần sai thứ 5: tài khoản bị khóa",
        _wrong_password_until_locked,
    ),
    Step(
        P5,
        "B",
        "",
        "Gõ đúng mật khẩu khi đã bị khóa",
        "Vẫn bị chặn: tài khoản đã khóa, liên hệ quản trị viên",
        _correct_password_while_locked,
    ),
    Step(
        P5,
        "B",
        "",
        f"Đăng nhập bằng tài khoản không tồn tại «{UNKNOWN_USER}»",
        "Từ chối, không lộ tài khoản có tồn tại hay không",
        _unknown_user,
    ),
    Step(
        P5,
        "A",
        "admin",
        "Dữ liệu nguồn → Nhật ký hệ thống: lọc lỗi đăng nhập",
        "Mỗi lần thất bại một dòng: giờ, tài khoản, IP, lần sai; dòng khóa tô đỏ",
        _audit_view,
    ),
    Step(
        P5,
        "A",
        "admin",
        f"Người dùng → chọn {LOCK_USER} → Mở khóa tài khoản",
        "Trạng thái Đang hoạt động, đếm sai mật khẩu về 0",
        _unlock,
    ),
    Step(
        P5,
        "A",
        "admin",
        "Tổng quan → Làm mới",
        "Admin cũng xem được Tổng quan như ban giám đốc, quản lý (chỉ xem)",
        _dashboard_admin,
    ),
    Step(
        P5,
        "B",
        LOCK_USER,
        "Đăng nhập lại bằng mật khẩu đúng",
        "Vào được hệ thống",
        _login_again,
    ),
    Step(
        P6,
        "A",
        "thukho",
        "Gọi lệnh không đủ quyền, lệnh không tồn tại, lệnh thiếu tham số",
        "Server trả 403, 404, 422 kèm thông báo; kết nối vẫn mở",
        _bad_requests,
    ),
    Step(
        P6,
        "B",
        "",
        "Một chương trình lạ gửi gói tin rác vào cổng server",
        "Server trả PROTOCOL_ERROR, đóng riêng kết nối đó; client đang dùng không bị ảnh hưởng",
        _garbage_packet,
    ),
    Step(
        P6,
        "B",
        "",
        "Mạng của client bị đứt đột ngột",
        "Client báo mất kết nối, về màn Kết nối; server ghi client ngắt đột ngột",
        _network_drop,
    ),
    Step(
        P6,
        "B",
        "",
        f"Bấm Kết nối lại, {RECONNECT_USER} đăng nhập",
        "Kết nối mới, làm việc tiếp",
        _reconnect,
    ),
    Step(
        P6,
        "A",
        "thukho",
        f"Tắt CSDL (docker stop {DB_CONTAINER}) → Tổng quan → Làm mới",
        "Client nhận 503 DB_UNAVAILABLE; server không sập, ghi sự cố CSDL",
        _db_down,
    ),
    Step(
        P6,
        "A",
        "thukho",
        "Bật lại CSDL (docker start) → Làm mới",
        "Chạy bình thường, không cần khởi động lại server hay client",
        _db_up,
    ),
    Step(
        P7,
        "B",
        "",
        "Đăng xuất rồi vẫn gửi lệnh trên kết nối cũ",
        "Server trả 401 AUTH_REQUIRED: phiên gắn với kết nối đã hết",
        _not_logged_in,
    ),
    Step(
        P7,
        "B",
        "",
        "Ngắt kết nối, kết nối tới địa chỉ không có server",
        "Client báo không kết nối được, vẫn ở màn Kết nối",
        _no_server,
    ),
    Step(
        P7,
        "B",
        "",
        f"Sửa lại địa chỉ server, kết nối, {RECONNECT_USER} đăng nhập",
        "Kết nối lại bình thường",
        _connect_back,
    ),
    Step(
        P7,
        "A",
        "thukho",
        "Hai máy cùng đổi ưu tiên một nhiệm vụ",
        "Máy lưu sau nhận 409 VERSION_CONFLICT; tải lại rồi sửa thì được",
        _task_conflict,
    ),
    Step(
        P7,
        "A",
        "quanly",
        "Hai máy cùng xử lý một hồ sơ duyệt: máy kia từ chối trước, máy này bấm Duyệt",
        "Server chặn 409, hồ sơ không bị xử lý hai lần",
        _approval_conflict,
    ),
    Step(
        P7,
        "A",
        "admin",
        "Tích hợp ERP: gửi lại tệp po-demo-001.json",
        "Server trả INBOUND_PO_DUPLICATE, không tạo phiếu thứ hai",
        _po_again,
    ),
    Step(
        P7,
        "A",
        "admin",
        "Tích hợp ERP: gửi tệp po-loi-du-lieu.json (số lượng âm, thiếu trường)",
        "Server trả 422 VALIDATION_ERROR kèm từng trường sai",
        _po_bad,
    ),
]


# ====================================================================== chạy
def play(p: Player, steps: list[Step], machine: str | None, stop_on_error: bool = False) -> int:
    """Chạy kịch bản; trả về số bước lỗi bị bỏ qua (``stop_on_error``: ném lỗi luôn, cho test)."""
    panel, skipped = p.panel, 0
    for i, step in enumerate(steps):
        panel.mark(i, "now")
        title = f"{step.who}: {step.action}" if step.who else step.action
        if machine is not None and step.machine != machine:
            panel.show(
                f"Máy {step.machine} làm · {title}",
                f"Mong đợi: {step.expect}. Bấm Bước tiếp khi máy {step.machine} đã xong.",
            )
            p.wait_go()
            panel.mark(i, "other")
            continue
        panel.show(title, f"Mong đợi: {step.expect}")
        if panel.auto.get():
            p.pump(1.5)
        else:
            p.wait_go()
        while True:
            panel.show(title, f"Mong đợi: {step.expect}")
            try:
                p.note = ""
                if step.who:
                    p.login(step.who)
                step.run(p)
                break
            except StepFailed as exc:
                if stop_on_error:
                    raise StepFailed(f"{title}: {exc}") from exc
                panel.mark(i, "fail")
                panel.auto.set(False)
                panel.show(
                    title,
                    "Bấm Bước tiếp để chạy lại bước này, hoặc Bỏ qua bước để đi tiếp.",
                    f"Lỗi: {exc}",
                )
                if p.wait_go():
                    skipped += 1
                    break
                panel.mark(i, "now")
        panel.mark(i, "done")
        panel.show(f"Xong · {title}", p.note or f"Kết quả: {step.expect}")
    panel.show(
        "Hết luồng demo",
        "Đóng cửa sổ này để kết thúc; cửa sổ client vẫn dùng tiếp được."
        + (f" Có {skipped} bước bị bỏ qua." if skipped else ""),
    )
    return skipped


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Trình diễn luồng chính ABEST WMS trên client desktop (TCP socket)"
    )
    parser.add_argument("--host", default="127.0.0.1", help="IP máy chủ (mặc định 127.0.0.1)")
    parser.add_argument("--port", type=int, default=9000, help="cổng socket server")
    parser.add_argument(
        "--may",
        choices=("A", "B"),
        help="chỉ chạy bước của máy này (A: văn phòng kho, B: nhân viên kho); bỏ trống: mọi bước",
    )
    parser.add_argument("--tu-dong", action="store_true", help="tự sang bước sau, không chờ bấm")
    parser.add_argument("--cham", type=float, default=1.0, help="hệ số chậm (2 = chậm gấp đôi)")
    parser.add_argument(
        "--cho", type=float, default=30.0, help="số giây tối đa chờ server mỗi thao tác"
    )
    args = parser.parse_args(argv)
    theme.enable_dpi_awareness()

    from desktop import app as app_module

    app = app_module.DesktopApp(args.host, args.port)
    panel = ControlPanel(app, STEPS, args.may)
    panel.auto.set(args.tu_dong)
    panel.place_beside(app)
    player = Player(app, panel, max(args.cham, 0.0), args.cho)
    try:
        panel.show("Đang kết nối tới server…", f"{args.host}:{args.port}")
        app._connect()
        player.wait(
            lambda: app.net.connected and hasattr(app, "user_entry"),
            f"kết nối {args.host}:{args.port}",
        )
        play(player, STEPS, args.may)
        while not panel.stopped:
            player.pump()
    except StepFailed as exc:
        panel.show("Không kết nối được server", "", str(exc))
        while not panel.stopped:
            player.pump()
    except SystemExit:
        pass
    try:
        app.close()
    except tk.TclError:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
