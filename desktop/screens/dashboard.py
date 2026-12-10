"""Tổng quan: nhiệm vụ, tồn kho, đơn hàng trong ngày và cảnh báo (tự làm mới mỗi 60 giây)."""

from __future__ import annotations

import time
import tkinter as tk
from functools import partial
from tkinter import ttk
from typing import Any

from common.formatting import format_qty, format_vn_date
from desktop import theme
from desktop.screens.base import Screen
from desktop.widgets import Card, Column, DataTable, StatCard

ALERT_ORDER = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}
ALERT_TEXT = {"CRITICAL": "NGHIÊM TRỌNG", "WARNING": "CHÚ Ý", "INFO": "THÔNG TIN"}
ALERT_TONE = {"CRITICAL": theme.DANGER, "WARNING": theme.WARNING, "INFO": theme.INFO}
SECTIONS = (("tasks", "DASH_TASKS"), ("inventory", "DASH_INVENTORY"), ("orders", "DASH_ORDERS"))


def _rate(value: Any) -> str:
    return "–" if value is None else f"{value}%"


class DashboardScreen(Screen):
    title = "Bảng điều hành kho"
    subtitle = "Nhiệm vụ, tồn kho và đơn trong ngày. Tự làm mới mỗi 60 giây."
    auto_refresh_ms = 60_000
    scrollable = True

    def build(self) -> None:
        self.updated = ttk.Label(self.actions, text="", style="Muted.TLabel")
        self.updated.pack(side="right", padx=10)
        canvas_host = self.body

        self.alert_box = ttk.Frame(canvas_host)
        self.alert_box.pack(fill="x", pady=(0, 10))
        self.error = ttk.Label(canvas_host, text="", foreground=theme.DANGER)

        self.cards: dict[str, StatCard] = {}
        for section, items in (
            (
                "Nhiệm vụ",
                (
                    ("open", "Đang mở"),
                    ("doing", "Đang làm"),
                    ("overdue", "Quá hạn"),
                    ("done", "Xong hôm nay"),
                ),
            ),
            (
                "Tồn kho",
                (
                    ("skus", "SKU đang có tồn"),
                    ("available", "Tồn khả dụng"),
                    ("occupancy", "Lấp đầy vị trí"),
                    ("expiry", "Lô hết hạn / sắp hết"),
                ),
            ),
            (
                "Đơn hàng hôm nay",
                (
                    ("fulfill", "Hoàn tất đơn hôm nay"),
                    ("open_orders", "Đơn xuất đang mở"),
                    ("gi", "Phiếu xuất (GI) hôm nay"),
                    ("grn", "Phiếu nhận hoàn tất"),
                ),
            ),
        ):
            ttk.Label(canvas_host, text=section, font=(theme.FAMILY, 10, "bold")).pack(
                anchor="w", pady=(6, 4)
            )
            row = ttk.Frame(canvas_host)
            row.pack(fill="x")
            for i, (key, label) in enumerate(items):
                card = StatCard(row, label)
                card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
                row.columnconfigure(i, weight=1, uniform="cards")
                self.cards[key] = card

        tables = ttk.Frame(canvas_host)
        tables.pack(fill="both", expand=True, pady=(12, 0))
        left = Card(tables, "Lô hết hạn hoặc sắp hết hạn")
        left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        self.expiring = DataTable(
            left.body,
            [
                Column("sku_code", "SKU", 120),
                Column("lot_number", "Lô", 120),
                Column("expiry_date", "Hạn", 100, fmt=lambda v, r: format_vn_date(v)),
                Column("days_left", "Còn (ngày)", 90, "e"),
                Column("qty_on_hand", "Tồn", 80, "e", fmt=lambda v, r: format_qty(v)),
            ],
            height=6,
            tone_of=lambda r: "danger" if (r.get("days_left") or 0) < 0 else "warn",
        )
        self.expiring.pack(fill="both", expand=True)
        right = Card(tables, "SKU dưới mức tồn tối thiểu")
        right.pack(side="left", fill="both", expand=True)
        self.below_min = DataTable(
            right.body,
            [
                Column("sku_code", "SKU", 120),
                Column("sku_name", "Tên", 220, stretch=True),
                Column("qty_available", "Khả dụng", 90, "e", fmt=lambda v, r: format_qty(v)),
                Column("min_stock_level", "Tối thiểu", 90, "e", fmt=lambda v, r: format_qty(v)),
            ],
            height=6,
        )
        self.below_min.pack(fill="both", expand=True)
        self.data: dict[str, Any] = {}
        self.errors: dict[str, str] = {}

    def refresh(self) -> None:
        self.data, self.errors = {}, {}
        for section, cmd in SECTIONS:
            self.call(
                cmd,
                on_ok=partial(self._loaded, section),
                on_err=partial(self._failed, section),
            )

    def _failed(self, section: str, err: dict[str, Any]) -> None:
        self.errors[section] = err.get("message", "")
        self._render()

    def _loaded(self, section: str, data: Any, reply: dict[str, Any]) -> None:
        self.data[section] = data
        self._render()

    def _render(self) -> None:
        if not self.winfo_exists():
            return
        if self.errors:
            self.error.configure(text=" · ".join(self.errors.values()))
            self.error.pack(fill="x", before=self.alert_box)
        else:
            self.error.pack_forget()
        tasks = self.data.get("tasks") or {}
        inv = self.data.get("inventory") or {}
        orders = self.data.get("orders") or {}
        c = self.cards
        if tasks:
            c["open"].set(
                str(tasks.get("open_tasks", 0)), f"{tasks.get('unassigned_tasks', 0)} chưa giao"
            )
            c["doing"].set(str(tasks.get("in_progress_tasks", 0)))
            overdue = tasks.get("overdue_tasks", 0)
            c["overdue"].set(
                str(overdue),
                f"{tasks.get('urgent_open_tasks', 0)} task khẩn đang mở",
                "danger" if overdue else None,
            )
            c["done"].set(
                str(tasks.get("completed_today", 0)),
                f"Đúng hạn {_rate(tasks.get('on_time_rate_today'))}",
                "ok",
            )
        if inv:
            qty = inv.get("quantities") or {}
            locs = inv.get("locations") or {}
            c["skus"].set(
                str(inv.get("skus_in_stock", 0)), f"{inv.get('pallets_in_stock', 0)} pallet"
            )
            c["available"].set(
                format_qty(qty.get("available")),
                f"Hết hạn {format_qty(qty.get('expired'))} · "
                f"Hư hỏng {format_qty(qty.get('damaged'))}",
            )
            c["occupancy"].set(
                _rate(locs.get("occupancy_rate")),
                f"{locs.get('occupied', 0)}/{locs.get('total', 0)} vị trí, "
                f"khóa {locs.get('locked', 0)}",
            )
            expired, near = inv.get("expired_lots", 0), inv.get("near_expiry_lots", 0)
            c["expiry"].set(
                f"{expired} / {near}",
                f"Trong {inv.get('near_expiry_days', 30)} ngày tới",
                "danger" if expired else ("warn" if near else None),
            )
            self.expiring.set_rows(inv.get("expiring_list") or [])
            self.below_min.set_rows(inv.get("below_min_stock_list") or [])
        if orders:
            out = orders.get("outbound") or {}
            inb = orders.get("inbound") or {}
            c["fulfill"].set(
                _rate(out.get("fulfillment_rate_today")),
                f"{out.get('due_today_shipped', 0)}/{out.get('due_today', 0)} đơn đến hạn",
                "ok",
            )
            c["open_orders"].set(
                str(out.get("open_orders", 0)),
                f"{out.get('urgent_open', 0)} khẩn · {out.get('late', 0)} trễ",
            )
            c["gi"].set(str(out.get("gi_confirmed_today", 0)))
            c["grn"].set(
                str(inb.get("grns_closed_today", 0)),
                f"{inb.get('grns_pending_approval', 0)} phiếu chờ duyệt",
            )
        self._render_alerts()
        self.updated.configure(text=f"Cập nhật lúc {time.strftime('%H:%M:%S')}")

    def _render_alerts(self) -> None:
        for w in self.alert_box.winfo_children():
            w.destroy()
        alerts = [
            a
            for s in ("tasks", "inventory", "orders")
            for a in (self.data.get(s) or {}).get("alerts", [])
        ]
        alerts.sort(key=lambda a: ALERT_ORDER.get(a.get("level", "INFO"), 9))
        if not alerts:
            return
        ttk.Label(self.alert_box, text="Cảnh báo", font=(theme.FAMILY, 10, "bold")).pack(
            anchor="w", pady=(0, 4)
        )
        grid = ttk.Frame(self.alert_box)
        grid.pack(fill="x")
        for i, a in enumerate(alerts):
            level = a.get("level", "INFO")
            color = ALERT_TONE.get(level, theme.INFO)
            box = tk.Frame(
                grid, background="#ffffff", highlightbackground=color, highlightthickness=1
            )
            box.grid(row=i // 3, column=i % 3, sticky="nsew", padx=(0, 8), pady=(0, 6))
            grid.columnconfigure(i % 3, weight=1, uniform="alerts")
            tk.Label(
                box,
                text=f"{ALERT_TEXT.get(level, level)}  {a.get('message', '')}",
                background="#ffffff",
                foreground=color,
                font=(theme.FAMILY, 9, "bold"),
                anchor="w",
                justify="left",
                wraplength=250,
            ).pack(side="left", fill="x", expand=True, padx=8, pady=6)
            tk.Label(
                box,
                text=str(a.get("count", "")),
                background="#ffffff",
                foreground=color,
                font=(theme.MONO, 11, "bold"),
            ).pack(side="right", padx=8)
