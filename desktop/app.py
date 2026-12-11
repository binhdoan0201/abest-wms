"""Cửa sổ chính của client desktop: kết nối server → đăng nhập → làm việc theo vai trò.

Bố cục: phần trên là màn hình hiện tại; phần dưới (kéo được) là Nhật ký gói tin; dưới cùng là
thanh trạng thái (server, cổng client, số lệnh đang chờ).
"""

from __future__ import annotations

import json
import tkinter as tk
from functools import partial
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any

from desktop import theme
from desktop.menu import home_screen, visible_menu
from desktop.net import NETWORK_ERROR, NetWorker
from desktop.packet_log import PacketLog
from desktop.screens.approvals import ApprovalsScreen
from desktop.screens.base import Screen
from desktop.screens.cycle_count import CycleCountScreen
from desktop.screens.dashboard import DashboardScreen
from desktop.screens.erp import ErpScreen
from desktop.screens.inbound import InboundScreen
from desktop.screens.inventory import InventoryScreen
from desktop.screens.lists import MasterDataScreen, TasksScreen
from desktop.screens.outbound import OutboundScreen
from netproto import DEFAULT_PORT
from netproto.client import Exchange

SCREENS: dict[str, type[Screen]] = {
    "dashboard": DashboardScreen,
    "inventory": InventoryScreen,
    "inbound": InboundScreen,
    "outbound": OutboundScreen,
    "tasks": TasksScreen,
    "cycle_count": CycleCountScreen,
    "approvals": ApprovalsScreen,
    "master_data": MasterDataScreen,
    "erp": ErpScreen,
}
DEMO_ACCOUNTS = (
    "bgd",
    "quanly",
    "thukho",
    "nv_nhan",
    "nv_nhan2",
    "nv_cat",
    "nv_soan",
    "nv_dongoi",
    "nv_kiemke",
    "admin",
)
DEMO_PASSWORD = "Demo@123456"
SETTINGS_FILE = Path.home() / ".abest_wms_desktop.json"
PUMP_MS = 20


def load_settings() -> dict[str, Any]:
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(**values: Any) -> None:
    try:
        SETTINGS_FILE.write_text(
            json.dumps({**load_settings(), **values}, ensure_ascii=False), encoding="utf-8"
        )
    except OSError:
        pass


class DesktopApp(tk.Tk):
    def __init__(self, host: str | None = None, port: int | None = None) -> None:
        super().__init__()
        self.title("ABEST WMS – Client (TCP socket)")
        self.geometry("1360x880")
        self.minsize(1100, 720)
        theme.setup_style(self)
        saved = load_settings()
        self.server = (
            host or saved.get("host") or "127.0.0.1",
            port or saved.get("port") or DEFAULT_PORT,
        )
        self.local: tuple[str, int] | None = None
        self.user: dict[str, Any] | None = None
        self.busy = 0
        self.cache: dict[str, Any] = {}  # danh mục tra cứu của phiên đăng nhập hiện tại
        self.net = NetWorker(
            on_exchange=self._on_exchange,
            on_disconnect=self._on_disconnect,
            on_busy=self._on_busy,
        )

        self.split = ttk.PanedWindow(self, orient="vertical")
        self.split.pack(fill="both", expand=True)
        self.view = ttk.Frame(self.split)
        self.packet_log = PacketLog(self.split)
        self.split.add(self.view, weight=4)
        self.split.add(self.packet_log, weight=1)
        self.status = tk.Label(
            self,
            text="",
            anchor="w",
            background=theme.PRIMARY_DEEP,
            foreground="#e0e7ff",
            font=(theme.FAMILY, 9),
            padx=10,
            pady=3,
        )
        self.status.pack(fill="x", side="bottom")
        self.current: Screen | None = None
        self.screens: dict[str, Screen] = {}
        self.nav_buttons: dict[str, tk.Button] = {}
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(PUMP_MS, self._pump)
        self.after(150, self._place_sash)
        self.show_connect()

    # ------------------------------------------------------------------ hạ tầng
    def _place_sash(self) -> None:
        """Nhật ký gói tin chiếm khoảng 1/4 cửa sổ; người dùng kéo vạch ngăn để đổi."""
        height = self.split.winfo_height()
        if height > 1:
            self.split.sashpos(0, max(int(height * 0.74), height - 260))

    def _pump(self) -> None:
        self.net.pump()
        self.after(PUMP_MS, self._pump)

    def _on_exchange(self, ex: Exchange) -> None:
        self.packet_log.add(ex)

    def _on_busy(self, count: int) -> None:
        self.busy = count
        self._update_status()

    def _update_status(self) -> None:
        if self.net.connected and self.local:
            text = (
                f"Đã kết nối server {self.server[0]}:{self.server[1]} (TCP) · "
                f"cổng client {self.local[1]}"
            )
            if self.user:
                text += f" · {self.user.get('username')} ({self.user.get('role_code')})"
        else:
            text = "Chưa kết nối server"
        if self.busy:
            text += " · đang chờ server…"
        self.status.configure(text=text)

    def _on_disconnect(self, message: str) -> None:
        self.user = None
        self.local = None
        messagebox.showerror(
            "Mất kết nối", f"{message}\n\nHãy kết nối lại tới server.", parent=self
        )
        self.show_connect()

    def show_error(self, err: dict[str, Any]) -> None:
        if err.get("code") == NETWORK_ERROR and not self.net.connected:
            return  # đã báo qua _on_disconnect
        details = err.get("details") or {}
        extra = ""
        if isinstance(details, dict) and details.get("errors"):
            extra = "\n\n" + "\n".join(str(e) for e in details["errors"][:8])
        messagebox.showerror(
            f"Lỗi {err.get('code', '')}", f"{err.get('message', '')}{extra}", parent=self
        )

    def close(self) -> None:
        self.net.shutdown()
        # cắt vòng tham chiếu luồng mạng → cửa sổ để Tk được giải phóng ngay trên luồng này
        self.net.on_exchange = self.net.on_disconnect = self.net.on_busy = None
        self.destroy()

    def _clear_view(self) -> None:
        if self.current is not None:
            self.current.on_hide()
        self.current = None
        for screen in self.screens.values():
            screen.on_hide()
        self.screens.clear()
        self.nav_buttons.clear()
        for child in self.view.winfo_children():
            child.destroy()

    # ------------------------------------------------------------------ kết nối
    def show_connect(self) -> None:
        self._clear_view()
        self._update_status()
        card = self._center_card("ABEST WMS", "Kết nối tới máy chủ qua TCP socket")
        ttk.Label(card, text="ĐỊA CHỈ IP MÁY CHỦ", style="CardMuted.TLabel").pack(anchor="w")
        self.host_entry = ttk.Entry(card, width=32)
        self.host_entry.insert(0, str(self.server[0]))
        self.host_entry.pack(fill="x", pady=(2, 10))
        ttk.Label(card, text="CỔNG", style="CardMuted.TLabel").pack(anchor="w")
        self.port_entry = ttk.Entry(card, width=10)
        self.port_entry.insert(0, str(self.server[1]))
        self.port_entry.pack(fill="x", pady=(2, 14))
        self.connect_btn = ttk.Button(
            card, text="Kết nối", style="Primary.TButton", command=self._connect
        )
        self.connect_btn.pack(fill="x")
        self.connect_msg = ttk.Label(card, text="", style="Error.TLabel", wraplength=300)
        self.connect_msg.pack(anchor="w", pady=(10, 0))
        self.host_entry.bind("<Return>", lambda _e: self._connect())
        self.port_entry.bind("<Return>", lambda _e: self._connect())
        self.host_entry.focus_set()

    def _connect(self) -> None:
        host = self.host_entry.get().strip()
        try:
            port = int(self.port_entry.get().strip())
        except ValueError:
            self.connect_msg.configure(text="Cổng phải là số, ví dụ 9000")
            return
        self.server = (host, port)
        self.connect_btn.configure(state="disabled", text="Đang kết nối…")
        self.connect_msg.configure(text="")

        def ok(local: tuple[str, int]) -> None:
            self.local = local
            save_settings(host=host, port=port)
            self.show_login()

        def fail(err: dict[str, Any]) -> None:
            if self.connect_btn.winfo_exists():
                self.connect_btn.configure(state="normal", text="Kết nối")
                self.connect_msg.configure(text=err.get("message", ""))

        self.net.connect(host, port, ok, fail)

    # ------------------------------------------------------------------ đăng nhập
    def show_login(self) -> None:
        self._clear_view()
        self._update_status()
        card = self._center_card(
            "Đăng nhập",
            f"Máy chủ {self.server[0]}:{self.server[1]} · "
            f"cổng client {self.local[1] if self.local else '?'}",
        )
        ttk.Label(card, text="TÊN ĐĂNG NHẬP", style="CardMuted.TLabel").pack(anchor="w")
        self.user_entry = ttk.Entry(card, width=32)
        self.user_entry.insert(0, str(load_settings().get("username", "")))
        self.user_entry.pack(fill="x", pady=(2, 10))
        ttk.Label(card, text="MẬT KHẨU", style="CardMuted.TLabel").pack(anchor="w")
        self.pass_entry = ttk.Entry(card, width=32, show="•")
        self.pass_entry.pack(fill="x", pady=(2, 14))
        self.login_btn = ttk.Button(
            card, text="Đăng nhập", style="Primary.TButton", command=self._login
        )
        self.login_btn.pack(fill="x")
        self.login_msg = ttk.Label(card, text="", style="Error.TLabel", wraplength=300)
        self.login_msg.pack(anchor="w", pady=(8, 0))

        ttk.Label(
            card,
            text=f"Tài khoản demo (mật khẩu {DEMO_PASSWORD}):",
            style="CardMuted.TLabel",
        ).pack(anchor="w", pady=(12, 4))
        chips = ttk.Frame(card, style="Card.TFrame")
        chips.pack(fill="x")
        for i, name in enumerate(DEMO_ACCOUNTS):
            tk.Button(
                chips,
                text=name,
                relief="flat",
                background="#eef2ff",
                foreground=theme.PRIMARY_DARK,
                activebackground="#e0e7ff",
                font=(theme.FAMILY, 9),
                cursor="hand2",
                command=partial(self._pick_account, name),
            ).grid(row=i // 5, column=i % 5, padx=2, pady=2, sticky="ew")
        ttk.Button(card, text="Ngắt kết nối", command=self._disconnect).pack(
            anchor="e", pady=(12, 0)
        )
        self.pass_entry.bind("<Return>", lambda _e: self._login())
        self.user_entry.bind("<Return>", lambda _e: self.pass_entry.focus_set())
        (self.pass_entry if self.user_entry.get() else self.user_entry).focus_set()

    def _pick_account(self, name: str) -> None:
        self.user_entry.delete(0, "end")
        self.user_entry.insert(0, name)
        self.pass_entry.delete(0, "end")
        self.pass_entry.insert(0, DEMO_PASSWORD)
        self.login_btn.focus_set()

    def _login(self) -> None:
        username = self.user_entry.get().strip()
        password = self.pass_entry.get()
        if not username or not password:
            self.login_msg.configure(text="Nhập tên đăng nhập và mật khẩu")
            return
        self.login_btn.configure(state="disabled", text="Đang đăng nhập…")
        self.login_msg.configure(text="")

        def ok(data: Any, reply: dict[str, Any]) -> None:
            self.user = data["user"]
            self.cache = {}
            save_settings(username=username)
            self.show_main()

        def fail(err: dict[str, Any]) -> None:
            if self.login_btn.winfo_exists():
                self.login_btn.configure(state="normal", text="Đăng nhập")
                self.login_msg.configure(text=err.get("message", ""))

        self.net.call(
            "LOGIN", {"body": {"username": username, "password": password}}, on_ok=ok, on_err=fail
        )

    def _disconnect(self) -> None:
        self.net.disconnect()
        self.local = None
        self.after(50, self.show_connect)

    def logout(self) -> None:
        self.net.call("LOGOUT")
        self.user = None
        self.show_login()

    # ------------------------------------------------------------------ làm việc
    def show_main(self) -> None:
        self._clear_view()
        user = self.user or {}
        top = tk.Frame(self.view, background=theme.PRIMARY_DARK, padx=16, pady=8)
        top.pack(fill="x")
        tk.Label(
            top,
            text="WMS",
            background="#ffffff",
            foreground=theme.PRIMARY_DARK,
            font=(theme.FAMILY, 10, "bold"),
            padx=6,
        ).pack(side="left")
        tk.Label(
            top,
            text=" ABEST",
            background=theme.PRIMARY_DARK,
            foreground="#ffffff",
            font=(theme.FAMILY, 13, "bold"),
        ).pack(side="left")
        tk.Button(
            top,
            text="Đăng xuất",
            command=self.logout,
            relief="flat",
            background=theme.PRIMARY_DEEP,
            foreground="#ffffff",
            activebackground=theme.DANGER,
            activeforeground="#ffffff",
            padx=10,
            cursor="hand2",
        ).pack(side="right")
        tk.Label(
            top,
            text=f"{user.get('full_name') or user.get('username')}  ·  "
            f"{str(user.get('role_code')).upper()}",
            background=theme.PRIMARY_DEEP,
            foreground="#ffffff",
            font=(theme.FAMILY, 9, "bold"),
            padx=10,
            pady=3,
        ).pack(side="right", padx=10)

        nav = tk.Frame(self.view, background=theme.PRIMARY, padx=12, pady=4)
        nav.pack(fill="x")
        for item in visible_menu(user):
            btn = tk.Button(
                nav,
                text=item.title,
                relief="flat",
                background=theme.PRIMARY,
                foreground="#ffffff",
                activebackground=theme.PRIMARY_DEEP,
                activeforeground="#ffffff",
                font=(theme.FAMILY, 10, "bold"),
                padx=12,
                pady=4,
                cursor="hand2",
                command=partial(self.open_screen, item.id),
            )
            btn.pack(side="left", padx=2)
            self.nav_buttons[item.id] = btn
        self.content = ttk.Frame(self.view)
        self.content.pack(fill="both", expand=True)
        self._update_status()
        home = home_screen(user)
        if home:
            self.open_screen(home)
        else:
            ttk.Label(self.content, text="Vai trò này chưa có màn hình nào.").pack(pady=40)

    def open_screen(self, screen_id: str) -> None:
        if self.current is not None:
            self.current.on_hide()
            self.current.pack_forget()
        screen = self.screens.get(screen_id)
        if screen is None:
            screen = SCREENS[screen_id](self.content, self)
            self.screens[screen_id] = screen
        screen.pack(fill="both", expand=True)
        self.current = screen
        for sid, btn in self.nav_buttons.items():
            btn.configure(background=theme.PRIMARY_DEEP if sid == screen_id else theme.PRIMARY)
        screen.on_show()

    # ------------------------------------------------------------------ tiện ích
    def _center_card(self, title: str, subtitle: str) -> ttk.Frame:
        outer = ttk.Frame(self.view)
        outer.pack(fill="both", expand=True)
        card = ttk.Frame(outer, style="Card.TFrame", padding=28)
        card.place(relx=0.5, rely=0.5, anchor="center")
        tk.Label(
            card,
            text="WMS",
            background=theme.PRIMARY,
            foreground="#ffffff",
            font=(theme.FAMILY, 12, "bold"),
            padx=10,
            pady=4,
        ).pack(pady=(0, 10))
        ttk.Label(card, text=title, style="Card.TLabel", font=(theme.FAMILY, 18, "bold")).pack()
        ttk.Label(card, text=subtitle, style="CardMuted.TLabel").pack(pady=(2, 18))
        return card
