"""Lớp cơ sở cho mọi màn hình nghiệp vụ của client desktop.

Viết một màn hình mới:

    class GrnScreen(Screen):
        title = "Nhập kho"
        subtitle = "Phiếu nhận hàng, đếm mù, cất hàng"

        def build(self) -> None:          # dựng giao diện trong self.body
            self.table = DataTable(self.body, [Column("grn_number", "Số GRN")])
            self.table.pack(fill="both", expand=True)

        def refresh(self) -> None:        # gọi khi mở màn hình và khi bấm "Làm mới"
            self.call("GRN_LIST", {"status": "PENDING_D1"}, on_ok=self._loaded)

        def _loaded(self, data, reply) -> None:
            self.table.set_rows(data)

``self.call`` gửi lệnh ở luồng nền; ``on_ok`` chạy lại trên luồng giao diện. Lỗi (mã + thông
điệp tiếng Việt từ server) tự hiện bằng hộp thoại nếu không truyền ``on_err``.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import ttk
from typing import TYPE_CHECKING, Any

from desktop import theme
from desktop.menu import permission_access, permission_codes
from desktop.net import ErrCallback, OkCallback

if TYPE_CHECKING:
    from desktop.app import DesktopApp


# Danh mục tra cứu: tên → (lệnh, tham số)
LOOKUPS: dict[str, tuple[str, dict[str, Any]]] = {
    "skus": ("MD_LIST", {"resource": "skus", "page_size": 100}),
    "locations": ("MD_LIST", {"resource": "locations", "page_size": 100}),
    "reason-codes": ("MD_LIST", {"resource": "reason-codes", "page_size": 100}),
    "box-types": ("MD_LIST", {"resource": "box-types", "page_size": 100}),
    "vehicles": ("MD_LIST", {"resource": "vehicles", "page_size": 100}),
    "users": ("USER_LIST", {"page_size": 100}),
}


class Screen(ttk.Frame):
    title = ""
    subtitle = ""
    auto_refresh_ms = 0  # > 0: tự làm mới định kỳ khi đang mở
    scrollable = False  # True: nội dung dài cuộn dọc (bảng tự co giãn thì để False)

    def __init__(self, master: tk.Misc, app: DesktopApp) -> None:
        super().__init__(master, padding=(20, 16))
        self.app = app
        self._timer: str | None = None
        self._wheel: Callable[[tk.Event], None] | None = None
        head = ttk.Frame(self)
        head.pack(fill="x", pady=(0, 12))
        titles = ttk.Frame(head)
        titles.pack(side="left", fill="x", expand=True)
        ttk.Label(titles, text=self.title, style="Title.TLabel").pack(anchor="w")
        if self.subtitle:
            ttk.Label(titles, text=self.subtitle, style="Muted.TLabel").pack(anchor="w")
        self.actions = ttk.Frame(head)
        self.actions.pack(side="right")
        ttk.Button(self.actions, text="Làm mới", command=self.refresh).pack(side="right")
        self.notice = ttk.Label(
            head, text="", style="Muted.TLabel", font=(theme.FAMILY, 10, "bold")
        )
        self.notice.pack(side="right", padx=(0, 14))
        self._notice_timer: str | None = None
        self.body = self._scroll_body() if self.scrollable else ttk.Frame(self)
        if not self.scrollable:
            self.body.pack(fill="both", expand=True)
        self.build()

    # ------------------------------------------------------------------ cho lớp con
    def build(self) -> None:
        """Dựng giao diện trong ``self.body``."""

    def refresh(self) -> None:
        """Tải lại dữ liệu."""

    # ------------------------------------------------------------------ tiện ích
    @property
    def user(self) -> dict[str, Any]:
        return self.app.user or {}

    def has_perm(self, *codes: str) -> bool:
        perms = permission_codes(self.user)
        return any(c in perms for c in codes)

    def can(self, code: str, *access: str) -> bool:
        """Có quyền ``code`` với một trong các kiểu truy cập (X làm, G giao việc, V xem...)."""
        granted = permission_access(self.user).get(code)
        return granted is not None and (not access or granted in access)

    def has_role(self, *roles: str) -> bool:
        role = str(self.user.get("role_code") or "").replace("_", "-")
        return role in {r.replace("_", "-") for r in roles}

    def call(
        self,
        cmd: str,
        data: dict[str, Any] | None = None,
        *,
        on_ok: OkCallback | None = None,
        on_err: ErrCallback | None = None,
        file_path: str | Path | None = None,
    ) -> None:
        self.app.net.call(
            cmd,
            data,
            on_ok=self._alive(on_ok) if on_ok else None,
            on_err=on_err or self.app.show_error,
            file_path=file_path,
        )

    def lookup(self, kind: str, on_ready: Callable[[list[dict[str, Any]]], None]) -> None:
        """Danh mục để hiện mã, tên (SKU, vị trí, lý do...); tải một lần mỗi phiên."""
        cache = self.app.cache
        if kind in cache:
            on_ready(cache[kind])
            return
        cmd, params = LOOKUPS[kind]

        def done(data: Any, _reply: dict[str, Any] | None = None) -> None:
            cache[kind] = [r for r in (data or []) if isinstance(r, dict)]
            if self.winfo_exists():
                on_ready(cache[kind])

        self.app.net.call(cmd, params, on_ok=done, on_err=lambda _err: done([]))

    def flash(self, text: str, tone: str = "ok") -> None:
        """Thông báo ngắn cạnh tiêu đề màn hình (vd. "Đã chốt đếm GRN-...")."""
        if self._notice_timer is not None:
            self.after_cancel(self._notice_timer)
        self.notice.configure(text=f"✓ {text}" if tone == "ok" else text)
        self.notice.configure(foreground=theme.TONES.get(tone, theme.TEXT))
        self._notice_timer = self.after(8000, lambda: self.notice.configure(text=""))

    def _alive(self, callback: OkCallback) -> OkCallback:
        """Bỏ qua kết quả về muộn nếu màn hình đã bị hủy (đăng xuất, đổi người dùng)."""

        def wrapped(data: Any, reply: dict[str, Any]) -> None:
            if self.winfo_exists():
                callback(data, reply)

        return wrapped

    def _scroll_body(self) -> ttk.Frame:
        """Khung nội dung cuộn dọc: canvas + thanh cuộn, bề ngang luôn khớp cửa sổ."""
        host = ttk.Frame(self)
        host.pack(fill="both", expand=True)
        canvas = tk.Canvas(host, highlightthickness=0, borderwidth=0, background=theme.BG)
        bar = ttk.Scrollbar(host, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        inner = ttk.Frame(canvas)
        item = canvas.create_window(0, 0, window=inner, anchor="nw")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(item, width=e.width))

        def wheel(event: tk.Event) -> None:
            under = self.winfo_containing(event.x_root, event.y_root)
            if under is None or not str(under).startswith(str(host)):
                return  # con trỏ ở ngoài màn này (vd. nhật ký gói tin)
            if under.winfo_class() in ("Treeview", "Text"):
                return  # bảng, ô chữ tự cuộn
            if inner.winfo_height() > canvas.winfo_height():
                canvas.yview_scroll(int(-event.delta / 120), "units")

        self._wheel = wheel
        return inner

    # ------------------------------------------------------------------ vòng đời
    def on_show(self) -> None:
        if self._wheel is not None:
            self.bind_all("<MouseWheel>", self._wheel)
        self.refresh()
        self._schedule()

    def on_hide(self) -> None:
        if self._wheel is not None:
            self.unbind_all("<MouseWheel>")
        if self._timer is not None:
            self.after_cancel(self._timer)
            self._timer = None

    def _schedule(self) -> None:
        if self.auto_refresh_ms > 0:
            self._timer = self.after(self.auto_refresh_ms, self._tick)

    def _tick(self) -> None:
        self.refresh()
        self._schedule()
