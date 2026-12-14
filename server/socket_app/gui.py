"""Màn hình theo dõi socket server (Tkinter): ``python -m server.socket_app --gui``.

Ba tab nhật ký, mỗi tab trả lời một câu hỏi:

1. "Kết nối & yêu cầu" (access log): client nào gửi lệnh gì, kết quả ra sao, mất bao lâu?
2. "Sự cố & CSDL" (error log): hệ thống hỏng ở đâu, vì sao, nên làm gì?
3. "Hoạt động người dùng" (audit log): ai đã làm gì, lúc nào, trên dữ liệu nào?

Các luồng phục vụ client chỉ đẩy sự kiện vào hàng đợi; màn hình lấy ra mỗi 100 ms trên luồng
chính (Tkinter không cho cập nhật giao diện từ luồng khác).
"""

from __future__ import annotations

import json
import logging
import queue
import sys
import time
import tkinter as tk
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from typing import Any

from server.socket_app.events import (
    AuditEvent,
    ConnectionEvent,
    ProblemEvent,
    ProblemLogHandler,
    RequestEvent,
    ServerEvent,
    bus,
)
from server.socket_app.server import WmsSocketServer

# ---------------------------------------------------------------------- màu, chữ
BG = "#F4F6F9"
CARD = "#FFFFFF"
BORDER = "#E5E7EB"
TEXT = "#1F2937"
MUTED = "#4B5563"
SUBTLE = "#F9FAFB"
BLUE = "#1D4ED8"
BLUE_BG = "#E8F0FF"
GREEN = "#166534"
GREEN_DOT = "#16A34A"
RED = "#B91C1C"
RED_BG = "#FEF2F2"
AMBER = "#B45309"
AMBER_BG = "#FFF7ED"
CODE_BG = "#0F172A"
CODE_FG = "#E2E8F0"
CODE_ERR = "#FCA5A5"

FAMILY = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
MONO = "Consolas" if sys.platform == "win32" else "DejaVu Sans Mono"

MAX_ROWS = 2000
SPARK_MINUTES = 15

# ---------------------------------------------------------------------- nhãn tiếng Việt
ACTION_LABELS = {
    "LOGIN": "Đăng nhập",
    "LOGIN_FAILED": "Đăng nhập sai mật khẩu",
    "TOKEN_REFRESH": "Gia hạn phiên đăng nhập",
    "CHANGE_PASSWORD": "Đổi mật khẩu",
    "USER_CREATE": "Tạo tài khoản",
    "USER_UPDATE": "Sửa tài khoản",
    "USER_DEACTIVATE": "Khóa tài khoản",
    "USER_RESET_PASSWORD": "Đặt lại mật khẩu",
    "MASTER_DATA_CREATE": "Thêm danh mục",
    "MASTER_DATA_UPDATE": "Sửa danh mục",
    "MASTER_DATA_DEACTIVATE": "Ngưng dùng danh mục",
    "WAREHOUSE_CONFIG_UPDATE": "Sửa cấu hình kho",
    "CREATE_DOC": "Tạo chứng từ",
    "SUBMIT_DOC": "Gửi chứng từ",
    "APPROVE_DOC": "Duyệt chứng từ",
    "REJECT_DOC": "Từ chối chứng từ",
    "RECOUNT_DOC": "Yêu cầu đếm lại",
    "COMPLETE_DOC": "Hoàn tất chứng từ",
    "CLOSE_DOC": "Đóng chứng từ",
    "APPROVAL_CREATE": "Tạo yêu cầu phê duyệt",
    "APPROVAL_RESUBMIT": "Gửi lại yêu cầu phê duyệt",
    "APPROVAL_SUPERSEDED": "Yêu cầu phê duyệt bị thay thế",
    "APPROVAL_EXEC_STATUS_UPDATED": "Cập nhật kết quả thực thi phê duyệt",
    "INVENTORY_MOVEMENT": "Biến động tồn kho",
    "ALLOCATE_ORDER": "Phân bổ đơn xuất",
    "CREATE_PICK_SESSION": "Tạo phiên soạn hàng",
    "CONFIRM_PICK_LINE": "Xác nhận soạn hàng",
    "PICK_LINE_EXCEPTION": "Báo ngoại lệ khi soạn",
    "CREATE_PACKAGE": "Đóng gói",
    "CREATE_GOODS_ISSUE": "Tạo phiếu xuất kho",
    "CONFIRM_GOODS_ISSUE": "Xác nhận xuất kho",
    "ERP_ORDER_CHANGE": "ERP đổi/hủy đơn",
    "INTEGRATION_PROCESS": "Xử lý đồng bộ ERP",
    "INTEGRATION_RETRY": "Thử lại đồng bộ ERP",
    "INTEGRATION_RESOLVE": "Giải quyết lỗi đồng bộ ERP",
    "TASK_CREATE": "Tạo công việc",
    "TASK_ASSIGN": "Giao công việc",
    "TASK_AUTO_ASSIGN": "Tự động giao công việc",
    "TASK_REASSIGN": "Giao lại công việc",
    "TASK_ACCEPT": "Nhận công việc",
    "TASK_REJECT": "Từ chối công việc",
    "TASK_COMPLETE": "Hoàn thành công việc",
    "TASK_CANCEL": "Hủy công việc",
    "TASK_UPDATE_PRIORITY": "Đổi độ ưu tiên công việc",
}

ENTITY_LABELS = {
    "users": "tài khoản",
    "grns": "phiếu nhập",
    "goods_issues": "phiếu xuất",
    "outbound_orders": "đơn xuất",
    "pick_sessions": "phiên soạn hàng",
    "pick_lines": "dòng soạn hàng",
    "packages": "kiện hàng",
    "pallets": "pallet",
    "tasks": "công việc",
    "approval_requests": "yêu cầu phê duyệt",
    "cycle_count_sheets": "phiếu kiểm kê",
    "integration_sync_logs": "lượt đồng bộ ERP",
    "order_change_requests": "yêu cầu đổi đơn",
    "warehouse_configs": "cấu hình kho",
}

# Mã quyền phê duyệt (TK-3.2, QL-7.2...) được ghi thẳng làm action_code
APPROVAL_PREFIXES = ("TK-", "QL-", "BGD-", "GD-")


def action_label(code: str) -> str:
    if code in ACTION_LABELS:
        return ACTION_LABELS[code]
    if code.startswith(APPROVAL_PREFIXES):
        return f"Phê duyệt ({code})"
    return code


def audit_category(code: str) -> str:
    """Nhóm để lọc và tô màu: security | docs | stock | other."""
    if code.startswith(("LOGIN", "TOKEN", "USER_")) or code == "CHANGE_PASSWORD":
        return "security"
    if (
        code.endswith("_DOC")
        or code.startswith(("APPROVAL_", "ERP_", "INTEGRATION_"))
        or code.startswith(APPROVAL_PREFIXES)
    ):
        return "docs"
    if code.startswith("TASK_") or code in (
        "INVENTORY_MOVEMENT",
        "ALLOCATE_ORDER",
        "CREATE_PICK_SESSION",
        "CONFIRM_PICK_LINE",
        "PICK_LINE_EXCEPTION",
        "CREATE_PACKAGE",
        "CREATE_GOODS_ISSUE",
        "CONFIRM_GOODS_ISSUE",
    ):
        return "stock"
    return "other"


def entity_label(name: str) -> str:
    return ENTITY_LABELS.get(name, name)


def _clock(ts: float) -> str:
    return time.strftime("%H:%M:%S", time.localtime(ts))


def _size(n: int) -> str:
    return f"{n} B" if n < 1024 else f"{n / 1024:.1f} KB"


def _duration(seconds: float) -> str:
    seconds = int(seconds)
    if seconds < 60:
        return f"{seconds} giây"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} phút"
    return f"{minutes // 60} giờ {minutes % 60} phút"


def _pretty(value: Any, limit: int = 20000) -> str:
    text = json.dumps(value, ensure_ascii=False, indent=2, default=str)
    if len(text) > limit:
        text = text[:limit] + f"\n… (đã cắt, gói dài {len(text):,} ký tự)"
    return text


def _peer(peer: tuple[str, int] | None) -> str:
    return f"{peer[0]}:{peer[1]}" if peer else ""


def _short_id(value: str | None) -> str:
    return value.split("-")[0] if value and len(value) > 12 else (value or "")


# ---------------------------------------------------------------------- kiểu ttk
def _enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def setup_style(root: tk.Tk) -> None:
    root.configure(background=BG)
    style = ttk.Style(root)
    style.theme_use("clam")
    base = (FAMILY, 10)
    style.configure(".", background=BG, foreground=TEXT, font=base, bordercolor=BORDER)
    style.configure("TFrame", background=BG)
    style.configure("Card.TFrame", background=CARD)
    style.configure("Subtle.TFrame", background=SUBTLE)
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Card.TLabel", background=CARD, foreground=TEXT)
    style.configure("CardMuted.TLabel", background=CARD, foreground=MUTED)
    style.configure("Title.TLabel", background=CARD, foreground=TEXT, font=(FAMILY, 15, "bold"))
    style.configure("Section.TLabel", background=CARD, foreground=TEXT, font=(FAMILY, 11, "bold"))
    style.configure("Running.TLabel", background=CARD, foreground=GREEN, font=(FAMILY, 10, "bold"))
    style.configure("Stopped.TLabel", background=CARD, foreground=RED, font=(FAMILY, 10, "bold"))
    style.configure("StatTitle.TLabel", background=CARD, foreground=MUTED)
    style.configure("StatValue.TLabel", background=CARD, foreground=TEXT, font=(FAMILY, 20, "bold"))
    style.configure("StatWarn.TLabel", background=CARD, foreground=AMBER, font=(FAMILY, 20, "bold"))
    style.configure("StatSub.TLabel", background=CARD, foreground=MUTED, font=(FAMILY, 9))
    style.configure("StatSubOk.TLabel", background=CARD, foreground=GREEN, font=(FAMILY, 9))
    style.configure("StatSubWarn.TLabel", background=CARD, foreground=AMBER, font=(FAMILY, 9))
    style.configure("Mono.TLabel", background=CARD, foreground=TEXT, font=(MONO, 9))
    style.configure("Hint.TLabel", background=SUBTLE, foreground=MUTED, font=(FAMILY, 9))

    style.configure("TButton", padding=(12, 5), width=-4, background=CARD, bordercolor="#D7DBE2")
    style.map("TButton", background=[("active", "#EEF2F7")])
    style.configure(
        "Danger.TButton",
        padding=(14, 5),
        background=RED_BG,
        foreground=RED,
        bordercolor="#FECACA",
        font=(FAMILY, 10, "bold"),
    )
    style.map("Danger.TButton", background=[("active", "#FEE2E2")])
    style.configure(
        "Filter.Toolbutton",
        padding=(12, 4),
        background=CARD,
        foreground="#374151",
        bordercolor="#D7DBE2",
        relief="solid",
    )
    style.map(
        "Filter.Toolbutton",
        background=[("selected", TEXT), ("active", "#EEF2F7")],
        foreground=[("selected", "#FFFFFF")],
    )
    style.configure("TEntry", padding=5, fieldbackground="#FFFFFF", bordercolor="#D7DBE2")

    style.configure("Log.TNotebook", background=CARD, borderwidth=0, tabmargins=(8, 8, 8, 0))
    style.configure(
        "Log.TNotebook.Tab",
        padding=(14, 7),
        background=CARD,
        foreground=MUTED,
        bordercolor=CARD,
        lightcolor=CARD,
        font=(FAMILY, 10),
    )
    style.map(
        "Log.TNotebook.Tab",
        background=[("selected", BLUE_BG)],
        foreground=[("selected", BLUE)],
        font=[("selected", (FAMILY, 10, "bold"))],
    )
    style.configure(
        "Log.Treeview",
        background=CARD,
        fieldbackground=CARD,
        foreground=TEXT,
        rowheight=26,
        bordercolor=BORDER,
        font=base,
    )
    style.map("Log.Treeview", background=[("selected", "#DBEAFE")], foreground=[("selected", TEXT)])
    style.configure(
        "Log.Treeview.Heading",
        background=SUBTLE,
        foreground=MUTED,
        relief="flat",
        font=(FAMILY, 9, "bold"),
        padding=(6, 5),
    )
    style.configure("Side.Treeview", background=CARD, fieldbackground=CARD, rowheight=24)
    style.configure("Side.Treeview.Heading", background=CARD, foreground=MUTED, relief="flat")
    style.configure("TPanedwindow", background=BG)


# ---------------------------------------------------------------------- một dòng nhật ký
@dataclass
class Row:
    values: tuple[str, ...]
    tag: str
    kinds: set[str]
    search: str
    event: Any
    export: str
    iid: str = ""
    resolved: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


class LogTab(ttk.Frame):
    """Khung chung của một tab: thanh lọc, bảng dòng nhật ký, khung chi tiết dòng đang chọn."""

    columns: tuple[tuple[str, str, int, str, bool], ...] = ()
    filters: tuple[tuple[str, str], ...] = (("all", "Tất cả"),)
    tag_colors: dict[str, str] = {}
    placeholder = "Chọn một dòng để xem chi tiết."

    def __init__(self, master: tk.Misc, on_change: Callable[[], None]) -> None:
        super().__init__(master, style="Card.TFrame")
        self.on_change = on_change
        self.rows: list[Row] = []
        self.by_iid: dict[str, Row] = {}
        self.seq = 0
        self.pending = 0

        bar = ttk.Frame(self, style="Subtle.TFrame", padding=(12, 8))
        bar.pack(fill="x")
        ttk.Label(bar, text="Tìm:", style="Hint.TLabel").pack(side="left")
        self.search = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.search, width=20)
        entry.pack(side="left", padx=(6, 12))
        self._search_job: str | None = None
        self.search.trace_add("write", lambda *_: self._debounce_refilter())

        self.filter = tk.StringVar(value="all")
        for key, label in self.filters:
            ttk.Radiobutton(
                bar,
                text=label,
                value=key,
                variable=self.filter,
                style="Filter.Toolbutton",
                command=self.refilter,
            ).pack(side="left", padx=(0, 4))

        ttk.Button(bar, text="Xóa", command=self.clear).pack(side="right")
        self.paused = tk.BooleanVar(value=False)
        self.pause_btn = ttk.Checkbutton(
            bar,
            text="Dừng cuộn",
            variable=self.paused,
            style="Filter.Toolbutton",
            command=self._toggle_pause,
        )
        self.pause_btn.pack(side="right", padx=(0, 8))
        # Hàng nút thao tác riêng của tab (chỉ hiện khi tab có nút), nằm dưới thanh lọc
        self.actions = ttk.Frame(self, style="Subtle.TFrame", padding=(12, 0, 12, 8))

        pane = ttk.PanedWindow(self, orient="vertical")
        pane.pack(fill="both", expand=True)
        self.pane = pane

        table = ttk.Frame(pane, style="Card.TFrame")
        keys = [c[0] for c in self.columns]
        self.tree = ttk.Treeview(table, columns=keys, show="headings", style="Log.Treeview")
        for key, title, width, anchor, stretch in self.columns:
            self.tree.heading(key, text=title, anchor=anchor)  # type: ignore[call-overload]
            self.tree.column(  # type: ignore[call-overload]
                key, width=width, minwidth=40, anchor=anchor, stretch=stretch
            )
        for tag, color in self.tag_colors.items():
            self.tree.tag_configure(tag, foreground=color)
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        pane.add(table, weight=3)

        holder = ttk.Frame(pane, style="Card.TFrame")
        self.detail = tk.Text(
            holder,
            height=10,
            wrap="word",
            font=(FAMILY, 10),
            background=CARD,
            foreground=TEXT,
            relief="flat",
            padx=16,
            pady=12,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=BORDER,
        )
        self.detail.tag_configure("title", font=(FAMILY, 12, "bold"), spacing3=6)
        self.detail.tag_configure("h", font=(FAMILY, 10, "bold"), spacing1=8, spacing3=2)
        self.detail.tag_configure("label", font=(FAMILY, 10, "bold"))
        self.detail.tag_configure("muted", foreground=MUTED)
        self.detail.tag_configure("ok", foreground=GREEN, font=(FAMILY, 10, "bold"))
        self.detail.tag_configure("err", foreground=RED, font=(FAMILY, 10, "bold"))
        self.detail.tag_configure("warn", foreground=AMBER, font=(FAMILY, 10, "bold"))
        self.detail.tag_configure("old", foreground=RED, overstrike=True)
        self.detail.tag_configure("new", foreground=GREEN, font=(FAMILY, 10, "bold"))
        self.detail.tag_configure(
            "code",
            font=(MONO, 9),
            background=CODE_BG,
            foreground=CODE_FG,
            lmargin1=8,
            lmargin2=8,
            rmargin=8,
            wrap="none",
        )
        self.detail.tag_configure("code_err", foreground=CODE_ERR)
        dscroll = ttk.Scrollbar(holder, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=dscroll.set, state="disabled")
        self.detail.pack(side="left", fill="both", expand=True)
        dscroll.pack(side="right", fill="y")
        pane.add(holder, weight=2)

        self.tree.bind("<<TreeviewSelect>>", self._show_selected)
        self._write([(self.placeholder, "muted")])

    # -------------------------------------------------------------- dữ liệu
    def add(self, row: Row) -> None:
        self.seq += 1
        row.iid = f"r{self.seq}"
        self.rows.append(row)
        self.by_iid[row.iid] = row
        if len(self.rows) > MAX_ROWS:
            old = self.rows.pop(0)
            self.by_iid.pop(old.iid, None)
            if self.tree.exists(old.iid):
                self.tree.delete(old.iid)
        if self.paused.get():
            self.pending += 1
            self.pause_btn.configure(text=f"Tiếp tục (+{self.pending} mới)")
        elif self._matches(row):
            self._insert(row)
        self.on_change()

    def _insert(self, row: Row) -> None:
        self.tree.insert("", 0, iid=row.iid, values=row.values, tags=(row.tag,))

    def _matches(self, row: Row) -> bool:
        key = self.filter.get()
        if key != "all" and key not in row.kinds:
            return False
        needle = self.search.get().strip().lower()
        return not needle or needle in row.search

    def refilter(self) -> None:
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for row in self.rows:
            if self._matches(row):
                self._insert(row)
        keep = [iid for iid in selected if self.tree.exists(iid)]
        if keep:
            self.tree.selection_set(keep)

    def _debounce_refilter(self) -> None:
        if self._search_job is not None:
            self.after_cancel(self._search_job)
        self._search_job = self.after(200, self._run_refilter)

    def _run_refilter(self) -> None:
        self._search_job = None
        self.refilter()

    def _toggle_pause(self) -> None:
        if not self.paused.get():
            self.pending = 0
            self.pause_btn.configure(text="Dừng cuộn")
            self.refilter()

    def clear(self) -> None:
        self.rows.clear()
        self.by_iid.clear()
        self.pending = 0
        self.tree.delete(*self.tree.get_children())
        self._write([(self.placeholder, "muted")])
        self.on_change()

    def update_row(self, row: Row) -> None:
        if self.tree.exists(row.iid):
            self.tree.item(row.iid, values=row.values, tags=(row.tag,))

    def selected_rows(self) -> list[Row]:
        return [self.by_iid[i] for i in self.tree.selection() if i in self.by_iid]

    def export_lines(self) -> list[str]:
        return [row.export for row in self.rows]

    # -------------------------------------------------------------- khung chi tiết
    def _show_selected(self, _event: object = None) -> None:
        rows = self.selected_rows()
        if rows:
            self._write(self.render_detail(rows[0]))

    def render_detail(self, row: Row) -> list[tuple[str, str]]:
        return [(row.export, "")]

    def _write(self, parts: list[tuple[str, str]]) -> None:
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        for text, tag in parts:
            self.detail.insert("end", text, tag or ())
        self.detail.configure(state="disabled")


# ---------------------------------------------------------------------- tab 1
class RequestTab(LogTab):
    columns = (
        ("time", "Giờ", 72, "w", False),
        ("conn", "#", 40, "e", False),
        ("peer", "Máy client", 130, "w", False),
        ("user", "Người dùng", 110, "w", False),
        ("what", "Nội dung", 300, "w", True),
        ("result", "Kết quả", 200, "w", False),
        ("ms", "Thời gian", 80, "e", False),
    )
    filters = (("all", "Tất cả"), ("ok", "Thành công"), ("err", "Có lỗi"), ("conn", "Kết nối"))
    tag_colors = {
        "ok": TEXT,
        "warn": AMBER,
        "err": RED,
        "open": GREEN,
        "close": MUTED,
    }
    placeholder = (
        "Chọn một dòng để xem gói tin client gửi lên và gói server trả về "
        "(mật khẩu, token đã được che)."
    )

    def add_connection(self, ev: ConnectionEvent) -> None:
        if ev.kind == "open":
            what = f"Máy {ev.peer[0]} kết nối tới server"
            result = f"đang mở {ev.open_count} kết nối"
            tag = "open"
        else:
            what = f"Máy {ev.peer[0]} ngắt kết nối sau {ev.packets} yêu cầu"
            result = ev.reason
            tag = "close"
        values = (_clock(ev.at), str(ev.conn_no), _peer(ev.peer), "", what, result, "")
        self.add(
            Row(
                values=values,
                tag=tag,
                kinds={"conn"},
                search=" ".join(values).lower(),
                event=ev,
                export=f"{_clock(ev.at)} #{ev.conn_no} {_peer(ev.peer)} {what} ({result})",
            )
        )

    def add_request(self, ev: RequestEvent) -> None:
        what = ev.summary or ev.cmd
        what = f"{what} ({ev.cmd})" if ev.summary else what
        if ev.file:
            what += " + file"
        result = f"{ev.status} OK" if ev.ok else f"{ev.status} {ev.error_code or 'LỖI'}"
        tag = "ok" if ev.ok else ("err" if ev.status >= 500 else "warn")
        values = (
            _clock(ev.at),
            str(ev.conn_no),
            _peer(ev.peer),
            ev.user or "chưa đăng nhập",
            what,
            result,
            f"{ev.elapsed_ms:.0f} ms",
        )
        self.add(
            Row(
                values=values,
                tag=tag,
                kinds={"ok" if ev.ok else "err"},
                search=" ".join(values).lower() + " " + (ev.error_message or "").lower(),
                event=ev,
                export=(
                    f"{_clock(ev.at)} #{ev.conn_no} {_peer(ev.peer)} [{ev.user or '-'}] "
                    f"{ev.cmd} → {result}, gửi {_size(ev.size_in)}, nhận {_size(ev.size_out)}, "
                    f"{ev.elapsed_ms:.0f} ms"
                ),
            )
        )

    def render_detail(self, row: Row) -> list[tuple[str, str]]:
        ev = row.event
        if isinstance(ev, ConnectionEvent):
            if ev.kind == "open":
                return [
                    (f"Máy {ev.peer[0]} kết nối tới server\n", "title"),
                    (f"Kết nối #{ev.conn_no} từ cổng {ev.peer[1]} lúc {_clock(ev.at)}.\n", ""),
                    (f"Sau kết nối này server đang mở {ev.open_count} kết nối.\n", "muted"),
                ]
            return [
                (f"Máy {ev.peer[0]} ngắt kết nối\n", "title"),
                (f"Kết nối #{ev.conn_no} đóng lúc {_clock(ev.at)} sau {ev.packets} yêu cầu.\n", ""),
                ("Lý do: ", "label"),
                (f"{ev.reason}\n", ""),
                (f"Còn {ev.open_count} kết nối đang mở.\n", "muted"),
            ]
        assert isinstance(ev, RequestEvent)
        status_tag = "ok" if ev.ok else ("err" if ev.status >= 500 else "warn")
        parts: list[tuple[str, str]] = [
            (f"{ev.summary or ev.cmd}\n", "title"),
            ("Lệnh ", "muted"),
            (ev.cmd, "label"),
            ("   Kết quả ", "muted"),
            (row.values[5], status_tag),
            ("\n", ""),
            (
                f"Người dùng: {ev.user or 'chưa đăng nhập'} · Máy {_peer(ev.peer)} · "
                f"Kết nối #{ev.conn_no}\n",
                "muted",
            ),
            (
                f"Gửi {_size(ev.size_in)}"
                + (f" + file {ev.file}" if ev.file else "")
                + f" · Nhận {_size(ev.size_out)} · Xử lý {ev.elapsed_ms:.0f} ms\n",
                "muted",
            ),
        ]
        if ev.error_message:
            parts += [("Thông báo lỗi trả cho client: ", "label"), (f"{ev.error_message}\n", "")]
        parts += [
            ("\n→ Gói client gửi lên\n", "h"),
            (_pretty(ev.request) + "\n", "code"),
            ("\n← Gói server trả về\n", "h"),
            (_pretty(ev.response) + "\n", "code"),
        ]
        return parts


# ---------------------------------------------------------------------- tab 2
class ProblemTab(LogTab):
    columns = (
        ("time", "Giờ", 72, "w", False),
        ("level", "Mức", 90, "w", False),
        ("source", "Nguồn", 100, "w", False),
        ("cmd", "Lệnh", 120, "w", False),
        ("user", "Người dùng", 100, "w", False),
        ("title", "Mô tả", 300, "w", True),
        ("state", "Trạng thái", 90, "w", False),
    )
    filters = (
        ("all", "Tất cả"),
        ("open", "Chưa xử lý"),
        ("error", "Lỗi"),
        ("warning", "Cảnh báo"),
    )
    tag_colors = {"error": RED, "warning": AMBER, "resolved": "#9CA3AF"}
    placeholder = (
        "Chọn một sự cố để xem: chuyện gì xảy ra, nên làm gì, và chi tiết kỹ thuật "
        "(traceback, câu SQL)."
    )

    def __init__(self, master: tk.Misc, on_change: Callable[[], None]) -> None:
        super().__init__(master, on_change)
        self.actions.pack(fill="x", before=self.pane)
        ttk.Label(self.actions, text="Sự cố đang chọn:", style="Hint.TLabel").pack(side="left")
        ttk.Button(self.actions, text="Đánh dấu đã xử lý", command=self.resolve_selected).pack(
            side="left", padx=(8, 0)
        )
        ttk.Button(self.actions, text="Sao chép lỗi", command=self.copy_selected).pack(
            side="left", padx=(6, 0)
        )
        ttk.Button(self.actions, text="Đã xử lý tất cả", command=self.resolve_all).pack(
            side="right"
        )

    @property
    def unresolved(self) -> int:
        return sum(1 for r in self.rows if not r.resolved)

    def count_level(self, level: str) -> int:
        return sum(1 for r in self.rows if not r.resolved and r.event.level == level)

    def add_problem(self, ev: ProblemEvent) -> None:
        level = "LỖI" if ev.level == "ERROR" else "CẢNH BÁO"
        values = (
            _clock(ev.at),
            level,
            ev.source,
            ev.cmd or "",
            ev.user or "",
            ev.title,
            "Mới",
        )
        kind = "error" if ev.level == "ERROR" else "warning"
        self.add(
            Row(
                values=values,
                tag=kind,
                kinds={kind, "open"},
                search=" ".join(values).lower() + " " + ev.what.lower(),
                event=ev,
                export=(
                    f"{_clock(ev.at)} [{level}] {ev.source} {ev.cmd or ''} "
                    f"[{ev.user or '-'}] {ev.title}\n    {ev.what}"
                    + ("\n    " + ev.detail.strip().replace("\n", "\n    ") if ev.detail else "")
                ),
            )
        )

    def _resolve(self, row: Row) -> None:
        if row.resolved:
            return
        row.resolved = True
        row.kinds.discard("open")
        row.tag = "resolved"
        row.values = row.values[:-1] + ("Đã xử lý",)
        self.update_row(row)

    def resolve_selected(self) -> None:
        for row in self.selected_rows():
            self._resolve(row)
        if self.filter.get() == "open":
            self.refilter()
        self.on_change()

    def resolve_all(self) -> None:
        for row in self.rows:
            self._resolve(row)
        self.refilter()
        self.on_change()

    def copy_selected(self) -> None:
        rows = self.selected_rows()
        if not rows:
            return
        self.clipboard_clear()
        self.clipboard_append("\n\n".join(r.export for r in rows))

    def render_detail(self, row: Row) -> list[tuple[str, str]]:
        ev: ProblemEvent = row.event
        level_tag = "err" if ev.level == "ERROR" else "warn"
        parts: list[tuple[str, str]] = [
            (("LỖI" if ev.level == "ERROR" else "CẢNH BÁO") + "  ", level_tag),
            (f"{ev.title}\n", "title"),
            (
                f"{_clock(ev.at)} · Nguồn: {ev.source}"
                + (f" · Lệnh {ev.cmd}" if ev.cmd else "")
                + (f" · Người dùng {ev.user}" if ev.user else "")
                + (f" · Máy {_peer(ev.peer)}" if ev.peer else "")
                + ("  · ĐÃ XỬ LÝ" if row.resolved else "")
                + "\n",
                "muted",
            ),
            ("Chuyện gì xảy ra\n", "h"),
            (f"{ev.what}\n", ""),
            ("Nên làm gì\n", "h"),
            (f"{ev.todo}\n", ""),
        ]
        if ev.detail:
            parts += [("\nChi tiết kỹ thuật\n", "h"), (ev.detail.rstrip() + "\n", "code")]
        return parts


# ---------------------------------------------------------------------- tab 3
class AuditTab(LogTab):
    columns = (
        ("time", "Giờ", 72, "w", False),
        ("user", "Người dùng", 120, "w", False),
        ("action", "Hành động", 220, "w", False),
        ("target", "Đối tượng", 260, "w", True),
        ("wh", "Kho", 90, "w", False),
        ("ip", "Máy", 120, "w", False),
    )
    filters = (
        ("all", "Tất cả"),
        ("security", "Bảo mật"),
        ("docs", "Chứng từ & duyệt"),
        ("stock", "Kho & công việc"),
    )
    tag_colors = {"security": AMBER, "docs": GREEN, "stock": BLUE, "other": TEXT}
    placeholder = "Chọn một thao tác để xem ai làm, lúc nào, và dữ liệu thay đổi từ gì thành gì."

    def add_audit(self, ev: AuditEvent) -> None:
        category = audit_category(ev.action_code)
        label = action_label(ev.action_code)
        target = entity_label(ev.entity_name)
        if ev.entity_id:
            target += f" {_short_id(ev.entity_id)}"
        values = (
            _clock(ev.at),
            ev.username or "hệ thống",
            label,
            target,
            ev.warehouse or "",
            ev.ip_address or "",
        )
        self.add(
            Row(
                values=values,
                tag=category,
                kinds={category},
                search=" ".join(values).lower() + " " + ev.action_code.lower(),
                event=ev,
                export=(
                    f"{_clock(ev.at)} {ev.username or 'hệ thống'} {ev.action_code} "
                    f"{ev.entity_name} {ev.entity_id or ''} kho={ev.warehouse or '-'} "
                    f"ip={ev.ip_address or '-'} audit_id={ev.audit_id}"
                ),
            )
        )

    @staticmethod
    def _changes(old: Any, new: Any) -> list[tuple[str, Any, Any]]:
        old_d = old if isinstance(old, dict) else ({} if old is None else {"giá trị": old})
        new_d = new if isinstance(new, dict) else ({} if new is None else {"giá trị": new})
        keys = list(dict.fromkeys([*old_d.keys(), *new_d.keys()]))
        missing = object()
        out = []
        for k in keys:
            a, b = old_d.get(k, missing), new_d.get(k, missing)
            if a != b:
                out.append((str(k), None if a is missing else a, None if b is missing else b))
        return out

    def render_detail(self, row: Row) -> list[tuple[str, str]]:
        ev: AuditEvent = row.event
        who = ev.username or "hệ thống"
        if ev.full_name:
            who += f" ({ev.full_name})"
        parts: list[tuple[str, str]] = [
            (f"{ev.username or 'Hệ thống'} — {action_label(ev.action_code)}\n", "title"),
            (
                f"{datetime.fromtimestamp(ev.at):%d/%m/%Y %H:%M:%S} · mã hành động "
                f"{ev.action_code} · audit_id {ev.audit_id}\n",
                "muted",
            ),
            ("Người thực hiện: ", "label"),
            (f"{who}\n", ""),
            ("Đối tượng: ", "label"),
            (f"{entity_label(ev.entity_name)} ({ev.entity_name})", ""),
            (f" · {ev.entity_id}\n" if ev.entity_id else "\n", "muted"),
        ]
        if ev.warehouse:
            parts += [("Kho: ", "label"), (f"{ev.warehouse}\n", "")]
        if ev.ip_address:
            parts += [("Từ máy: ", "label"), (f"{ev.ip_address}\n", "")]
        if ev.reauth_verified:
            parts += [("Đã xác thực lại bằng mật khẩu trước khi thực hiện.\n", "ok")]
        if ev.delegated:
            parts += [("Thực hiện theo ủy quyền của người khác.\n", "warn")]
        changes = self._changes(ev.old_values, ev.new_values)
        if changes:
            parts.append(("\nDữ liệu thay đổi\n", "h"))
            for key, a, b in changes:
                parts.append((f"  {key}: ", "muted"))
                if a is not None:
                    parts.append((json.dumps(a, ensure_ascii=False, default=str), "old"))
                    parts.append(("  →  ", "muted"))
                if b is not None:
                    parts.append((json.dumps(b, ensure_ascii=False, default=str), "new"))
                else:
                    parts.append(("(bỏ)", "muted"))
                parts.append(("\n", ""))
        else:
            parts.append(("\nThao tác này không ghi kèm dữ liệu cũ/mới.\n", "muted"))
        return parts


# ---------------------------------------------------------------------- ô thống kê
class StatCard(ttk.Frame):
    def __init__(self, master: tk.Misc, title: str) -> None:
        super().__init__(master, style="Card.TFrame", padding=(16, 12))
        ttk.Label(self, text=title, style="StatTitle.TLabel").pack(anchor="w")
        self.value = ttk.Label(self, text="0", style="StatValue.TLabel")
        self.value.pack(anchor="w", pady=(2, 0))
        self.sub = ttk.Label(self, text="", style="StatSub.TLabel")
        self.sub.pack(anchor="w")

    def set(self, value: str, sub: str, tone: str = "") -> None:
        self.value.configure(
            text=value, style="StatWarn.TLabel" if tone == "warn" else "StatValue.TLabel"
        )
        sub_style = {"ok": "StatSubOk.TLabel", "warn": "StatSubWarn.TLabel"}.get(
            tone, "StatSub.TLabel"
        )
        self.sub.configure(text=sub, style=sub_style)


# ---------------------------------------------------------------------- cửa sổ chính
class ServerMonitor:
    """Cửa sổ theo dõi server; tự đăng ký nghe sự kiện, hủy khi đóng."""

    def __init__(
        self,
        root: tk.Tk,
        server: WmsSocketServer,
        *,
        addresses: list[str],
        db_label: str,
    ) -> None:
        self.root = root
        self.server = server
        self.addresses = addresses
        self.db_label = db_label
        self.started = time.time()
        self.events: queue.SimpleQueue[ServerEvent] = queue.SimpleQueue()
        self.connections: dict[int, dict[str, Any]] = {}
        self.total_requests = 0
        self.total_ms = 0.0
        self.minute_counts: dict[int, int] = {}
        self.audit_day = time.strftime("%Y-%m-%d")
        self.audit_today = 0
        self.audit_docs_today = 0
        self.closed = False

        root.title("ABEST WMS – Màn hình theo dõi socket server")
        root.geometry("1360x860")
        root.minsize(1000, 640)
        setup_style(root)

        outer = ttk.Frame(root, padding=16)
        outer.pack(fill="both", expand=True)
        self._build_header(outer)
        self._build_stats(outer)

        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True, pady=(14, 0))
        side = ttk.Frame(body, width=340)  # cột phải rộng cố định, phần còn lại cho nhật ký
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        main = ttk.Frame(body, style="Card.TFrame")
        main.pack(side="left", fill="both", expand=True)

        self.notebook = ttk.Notebook(main, style="Log.TNotebook")
        self.notebook.pack(fill="both", expand=True)
        self.requests = RequestTab(self.notebook, self._refresh_counts)
        self.problems = ProblemTab(self.notebook, self._refresh_counts)
        self.audits = AuditTab(self.notebook, self._refresh_counts)
        self.notebook.add(self.requests, text="Kết nối & yêu cầu")
        self.notebook.add(self.problems, text="Sự cố & CSDL")
        self.notebook.add(self.audits, text="Hoạt động người dùng")
        self._build_side(side)

        self._unsubscribe = bus.subscribe(self.events.put)
        self._log_handler = ProblemLogHandler()
        logging.getLogger().addHandler(self._log_handler)
        root.protocol("WM_DELETE_WINDOW", self.stop)

        self._refresh_counts()
        self._refresh_clients()
        root.after(100, self._drain)
        root.after(1000, self._tick)

    # -------------------------------------------------------------- dựng giao diện
    def _build_header(self, outer: ttk.Frame) -> None:
        head = ttk.Frame(outer, style="Card.TFrame", padding=(18, 14))
        head.pack(fill="x")
        left = ttk.Frame(head, style="Card.TFrame")
        left.pack(side="left", fill="x", expand=True)
        ttk.Label(left, text="ABEST WMS · Socket Server", style="Title.TLabel").pack(anchor="w")
        line = ttk.Frame(left, style="Card.TFrame")
        line.pack(anchor="w", pady=(4, 0))
        self.dot = tk.Canvas(line, width=12, height=12, background=CARD, highlightthickness=0)
        self.dot_id = self.dot.create_oval(2, 2, 11, 11, fill=GREEN_DOT, outline="")
        self.dot.pack(side="left", padx=(0, 6))
        self.state_label = ttk.Label(line, text="Đang chạy", style="Running.TLabel")
        self.state_label.pack(side="left")
        lan = [a for a in self.addresses if not a.startswith("127.")]
        shown = lan[0] if lan else (self.addresses[0] if self.addresses else "")
        more = f" (+{len(self.addresses) - 1} địa chỉ khác)" if len(self.addresses) > 1 else ""
        ttk.Label(line, text="  ·  Địa chỉ cho client: ", style="CardMuted.TLabel").pack(
            side="left"
        )
        ttk.Label(line, text=shown, style="Mono.TLabel").pack(side="left")
        ttk.Label(line, text=more, style="CardMuted.TLabel").pack(side="left")
        ttk.Label(line, text=f"  ·  CSDL {self.db_label}", style="CardMuted.TLabel").pack(
            side="left"
        )
        self.uptime = ttk.Label(line, text="", style="CardMuted.TLabel")
        self.uptime.pack(side="left")

        right = ttk.Frame(head, style="Card.TFrame")
        right.pack(side="right")
        ttk.Button(right, text="Xuất log ra file", command=self.export).pack(side="left")
        ttk.Button(right, text="Dừng server", style="Danger.TButton", command=self.stop).pack(
            side="left", padx=(8, 0)
        )

    def _build_stats(self, outer: ttk.Frame) -> None:
        row = ttk.Frame(outer)
        row.pack(fill="x", pady=(14, 0))
        self.card_clients = StatCard(row, "Client đang kết nối")
        self.card_requests = StatCard(row, "Yêu cầu đã xử lý")
        self.card_problems = StatCard(row, "Sự cố cần xem")
        self.card_audit = StatCard(row, "Thao tác nghiệp vụ hôm nay")
        for i, card in enumerate(
            (self.card_clients, self.card_requests, self.card_problems, self.card_audit)
        ):
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 12, 0))
            row.columnconfigure(i, weight=1, uniform="stat")

    def _build_side(self, side: ttk.Frame) -> None:
        clients = ttk.Frame(side, style="Card.TFrame", padding=(14, 12))
        clients.pack(fill="both", expand=True, padx=(12, 0))
        ttk.Label(clients, text="Ai đang kết nối", style="Section.TLabel").pack(anchor="w")
        self.client_tree = ttk.Treeview(
            clients,
            columns=("user", "peer", "since"),
            show="headings",
            height=6,
            style="Side.Treeview",
        )
        for key, title, width in (
            ("user", "Người dùng", 100),
            ("peer", "Máy", 120),
            ("since", "Đã nối", 70),
        ):
            self.client_tree.heading(key, text=title, anchor="w")
            self.client_tree.column(key, width=width, minwidth=50, anchor="w")
        self.client_tree.tag_configure("anon", foreground=MUTED)
        self.client_tree.pack(fill="both", expand=True, pady=(8, 0))

        spark = ttk.Frame(side, style="Card.TFrame", padding=(14, 12))
        spark.pack(fill="x", padx=(12, 0), pady=(12, 0))
        ttk.Label(spark, text="Yêu cầu mỗi phút", style="Section.TLabel").pack(anchor="w")
        self.spark = tk.Canvas(spark, height=70, background=CARD, highlightthickness=0)
        self.spark.pack(fill="x", pady=(8, 2))
        self.spark.bind("<Configure>", lambda _e: self._draw_spark())
        legend = ttk.Frame(spark, style="Card.TFrame")
        legend.pack(fill="x")
        ttk.Label(legend, text=f"{SPARK_MINUTES} phút trước", style="StatSub.TLabel").pack(
            side="left"
        )
        ttk.Label(legend, text="bây giờ", style="StatSub.TLabel").pack(side="right")
        self.spark_peak = ttk.Label(spark, text="", style="StatSub.TLabel")
        self.spark_peak.pack(anchor="w", pady=(2, 0))

        info = ttk.Frame(side, style="Card.TFrame", padding=(14, 12))
        info.pack(fill="x", padx=(12, 0), pady=(12, 0))
        ttk.Label(info, text="Thông tin server", style="Section.TLabel").pack(anchor="w")
        host, port = str(self.server.server_address[0]), int(self.server.server_address[1])
        lines = [
            f"Lắng nghe: {host}:{port}",
            *[f"Client nối tới: {a}:{port}" for a in self.addresses],
            f"CSDL: {self.db_label}",
            f"Số lệnh hỗ trợ: {len(self.server.dispatcher.commands) + 3}",
            f"Khởi động lúc: {time.strftime('%H:%M:%S %d/%m/%Y', time.localtime(self.started))}",
        ]
        for text in lines:
            ttk.Label(info, text=text, style="CardMuted.TLabel").pack(anchor="w", pady=1)

    # -------------------------------------------------------------- nhận sự kiện
    def _drain(self) -> None:
        if self.closed:
            return
        handled = 0
        clients_changed = False
        try:
            while handled < 500:
                ev = self.events.get_nowait()
                handled += 1
                clients_changed |= self.handle(ev)
        except queue.Empty:
            pass
        if clients_changed:
            self._refresh_clients()
        if handled:
            self._refresh_counts()
        self.root.after(100, self._drain)

    def handle(self, ev: ServerEvent) -> bool:
        """Đưa một sự kiện vào đúng tab; trả về True nếu danh sách client đổi."""
        if isinstance(ev, ConnectionEvent):
            if ev.kind == "open":
                self.connections[ev.conn_no] = {"peer": ev.peer, "user": None, "since": ev.at}
            else:
                self.connections.pop(ev.conn_no, None)
            self.requests.add_connection(ev)
            return True
        if isinstance(ev, RequestEvent):
            self.total_requests += 1
            self.total_ms += ev.elapsed_ms
            minute = int(ev.at // 60)
            self.minute_counts[minute] = self.minute_counts.get(minute, 0) + 1
            self.requests.add_request(ev)
            conn = self.connections.get(ev.conn_no)
            if conn is not None:
                user = None if (ev.cmd == "LOGOUT" and ev.ok) else ev.user
                if conn["user"] != user:
                    conn["user"] = user
                    return True
            return False
        if isinstance(ev, ProblemEvent):
            self.problems.add_problem(ev)
            return False
        if isinstance(ev, AuditEvent):
            today = time.strftime("%Y-%m-%d")
            if today != self.audit_day:
                self.audit_day, self.audit_today, self.audit_docs_today = today, 0, 0
            self.audit_today += 1
            if audit_category(ev.action_code) == "docs":
                self.audit_docs_today += 1
            self.audits.add_audit(ev)
        return False

    # -------------------------------------------------------------- cập nhật số liệu
    def _refresh_counts(self) -> None:
        if not hasattr(self, "audits"):
            return
        open_count = len(self.connections)
        logged_in = sum(1 for c in self.connections.values() if c["user"])
        self.card_clients.set(
            str(open_count), f"{logged_in} đã đăng nhập", "ok" if logged_in else ""
        )
        avg = self.total_ms / self.total_requests if self.total_requests else 0
        self.card_requests.set(
            f"{self.total_requests:,}".replace(",", "."), f"trung bình {avg:.0f} ms / yêu cầu"
        )
        unresolved = self.problems.unresolved
        errors, warnings = self.problems.count_level("ERROR"), self.problems.count_level("WARNING")
        self.card_problems.set(
            str(unresolved),
            f"{errors} lỗi · {warnings} cảnh báo" if unresolved else "Không có sự cố mới",
            "warn" if unresolved else "ok",
        )
        self.card_audit.set(str(self.audit_today), f"{self.audit_docs_today} thao tác chứng từ")

        self.notebook.tab(self.requests, text=f"Kết nối & yêu cầu ({len(self.requests.rows)})")
        self.notebook.tab(
            self.problems,
            text=f"Sự cố & CSDL ({unresolved} mới)" if unresolved else "Sự cố & CSDL",
        )
        self.notebook.tab(self.audits, text=f"Hoạt động người dùng ({len(self.audits.rows)})")

    def _refresh_clients(self) -> None:
        tree = self.client_tree
        tree.delete(*tree.get_children())
        now = time.time()
        for conn_no, c in sorted(self.connections.items()):
            tree.insert(
                "",
                "end",
                iid=str(conn_no),
                values=(c["user"] or "chưa đăng nhập", c["peer"][0], _duration(now - c["since"])),
                tags=(() if c["user"] else ("anon",)),
            )

    def _draw_spark(self) -> None:
        canvas = self.spark
        canvas.delete("all")
        width = max(canvas.winfo_width(), 60)
        height = int(canvas.cget("height"))
        now_min = int(time.time() // 60)
        counts = [self.minute_counts.get(now_min - i, 0) for i in range(SPARK_MINUTES - 1, -1, -1)]
        peak = max(counts) or 1
        step = width / (len(counts) - 1)
        pts: list[float] = []
        for i, n in enumerate(counts):
            pts += [i * step, height - 6 - (height - 14) * n / peak]
        canvas.create_polygon(0, height, *pts, width, height, fill=BLUE_BG, outline="")
        canvas.create_line(*pts, fill=BLUE, width=2)
        self.spark_peak.configure(
            text=f"Phút này: {counts[-1]} · cao nhất: {max(counts)} yêu cầu/phút"
        )
        for old in [m for m in self.minute_counts if m < now_min - SPARK_MINUTES]:
            del self.minute_counts[old]

    def _tick(self) -> None:
        if self.closed:
            return
        self.uptime.configure(text=f"  ·  Chạy được {_duration(time.time() - self.started)}")
        now = time.time()
        for conn_no, c in self.connections.items():
            if self.client_tree.exists(str(conn_no)):
                self.client_tree.set(str(conn_no), "since", _duration(now - c["since"]))
        self._draw_spark()
        self.root.after(1000, self._tick)

    # -------------------------------------------------------------- nút lệnh
    def export(self) -> None:
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Xuất nhật ký server",
            defaultextension=".log",
            initialfile=f"server-log-{time.strftime('%Y%m%d-%H%M%S')}.log",
            filetypes=[("Tệp nhật ký", "*.log"), ("Văn bản", "*.txt"), ("Mọi tệp", "*.*")],
        )
        if not path:
            return
        sections = (
            ("KẾT NỐI & YÊU CẦU (client ↔ server)", self.requests),
            ("SỰ CỐ & CSDL", self.problems),
            ("HOẠT ĐỘNG NGƯỜI DÙNG (audit)", self.audits),
        )
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(f"ABEST WMS socket server · xuất lúc {time.strftime('%H:%M:%S %d/%m/%Y')}\n")
            for title, tab in sections:
                fh.write(f"\n===== {title} · {len(tab.rows)} dòng =====\n")
                fh.write("\n".join(tab.export_lines()) + "\n")
        messagebox.showinfo("Xuất nhật ký", f"Đã lưu nhật ký vào\n{path}", parent=self.root)

    def stop(self) -> None:
        if self.connections and not messagebox.askyesno(
            "Dừng server",
            f"Đang có {len(self.connections)} client kết nối; dừng server sẽ ngắt tất cả.\n"
            "Dừng server?",
            parent=self.root,
        ):
            return
        self.close()

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        self._unsubscribe()
        logging.getLogger().removeHandler(self._log_handler)
        self.root.destroy()


def run_gui(server: WmsSocketServer, *, addresses: list[str], db_label: str) -> None:
    """Mở màn hình theo dõi; server phục vụ client trên luồng nền cho tới khi đóng cửa sổ."""
    import threading

    _enable_dpi_awareness()
    root = tk.Tk()
    ServerMonitor(root, server, addresses=addresses, db_label=db_label)
    worker = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.5}, name="socket-server"
    )
    worker.daemon = True
    worker.start()
    try:
        root.mainloop()
    finally:
        server.shutdown()
        worker.join(timeout=5)
