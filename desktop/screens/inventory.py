"""Tồn kho: số dư theo SKU, vị trí, lô, hạn dùng; lịch sử biến động tồn."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from tkinter import ttk
from typing import Any

from common.formatting import TX_LABELS, VN_TZ, format_qty, format_vn_date
from desktop.screens.base import Screen
from desktop.widgets import Column, DataTable

NEAR_EXPIRY_DAYS = 30
HISTORY_ROLES = ("thukho", "quanly")  # server chỉ cho hai vai trò này xem sổ cái
ALL = "Tất cả"


def _qty(value: Any) -> Decimal:
    try:
        return Decimal(str(value or 0))
    except (InvalidOperation, ValueError):
        return Decimal(0)


def balance_rows(
    balances: list[dict[str, Any]],
    skus: dict[str, dict[str, Any]],
    locations: dict[str, dict[str, Any]],
    lots: dict[str, dict[str, Any]],
    today: date | None = None,
) -> list[dict[str, Any]]:
    """Ghép số dư (chỉ có UUID) với danh mục để hiện mã dễ đọc; bỏ dòng đã hết hàng."""
    today = today or date.today()
    rows = []
    for b in balances:
        available, allocated = _qty(b.get("qty_available")), _qty(b.get("qty_allocated"))
        counting, locked = _qty(b.get("qty_counting")), _qty(b.get("qty_locked"))
        damaged = _qty(b.get("qty_damaged"))
        on_hand = available + allocated + counting + locked
        if on_hand + damaged <= 0:
            continue
        sku = skus.get(str(b.get("sku_id")), {})
        loc = locations.get(str(b.get("location_id")), {})
        lot = lots.get(str(b.get("lot_id")), {}) if b.get("lot_id") else {}
        expiry = lot.get("expiry_date")
        days_left = (date.fromisoformat(expiry) - today).days if expiry else None
        if days_left is not None and days_left < 0:
            state = "Hết hạn"
        elif days_left is not None and days_left <= NEAR_EXPIRY_DAYS:
            state = "Cận date"
        elif counting > 0 or locked > 0:
            state = "Đang khóa"
        else:
            state = "Sẵn sàng"
        rows.append(
            {
                "sku_id": str(b.get("sku_id")),
                "location_id": str(b.get("location_id")),
                "sku_code": sku.get("sku_code") or str(b.get("sku_id"))[:8],
                "sku_name": sku.get("sku_name", ""),
                "uom": sku.get("base_uom", ""),
                "location_code": loc.get("location_code") or str(b.get("location_id"))[:8],
                "lot_number": lot.get("lot_number") or "–",
                "expiry_date": expiry,
                "days_left": days_left,
                "available": available,
                "allocated": allocated,
                "damaged": damaged,
                "on_hand": on_hand,
                "state": state,
            }
        )
    rows.sort(key=lambda r: (r["sku_code"], r["expiry_date"] or "9999", r["location_code"]))
    return rows


def _expiry(value: Any, row: dict[str, Any]) -> str:
    if not value:
        return "–"
    days = row.get("days_left")
    return (
        f"{format_vn_date(value)} (còn {days} ngày)"
        if days is not None and days >= 0
        else (
            f"{format_vn_date(value)} (quá {-days} ngày)"
            if days is not None
            else format_vn_date(value)
        )
    )


def _tone(row: dict[str, Any]) -> str | None:
    return {"Hết hạn": "danger", "Cận date": "warn", "Đang khóa": "info"}.get(row["state"])


def _when(value: Any) -> str:
    if not value:
        return ""
    try:
        return datetime.fromisoformat(str(value)).astimezone(VN_TZ).strftime("%d/%m %H:%M")
    except ValueError:
        return str(value)


class InventoryScreen(Screen):
    title = "Bảng cân đối tồn kho"
    subtitle = "Tồn theo SKU, vị trí, lô và hạn dùng; lịch sử biến động tồn."

    def build(self) -> None:
        filters = ttk.Frame(self.body, style="Card.TFrame", padding=12)
        filters.pack(fill="x", pady=(0, 10))
        ttk.Label(filters, text="SKU", style="CardMuted.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(filters, text="Vị trí", style="CardMuted.TLabel").grid(
            row=0, column=1, sticky="w"
        )
        self.sku_box = ttk.Combobox(filters, state="readonly", width=40, values=[ALL])
        self.loc_box = ttk.Combobox(filters, state="readonly", width=20, values=[ALL])
        self.sku_box.set(ALL)
        self.loc_box.set(ALL)
        self.sku_box.grid(row=1, column=0, sticky="ew", padx=(0, 10))
        self.loc_box.grid(row=1, column=1, sticky="ew", padx=(0, 10))
        ttk.Button(filters, text="Lọc", style="Primary.TButton", command=self.refresh).grid(
            row=1, column=2, padx=(0, 6)
        )
        ttk.Button(filters, text="Xóa lọc", command=self._clear).grid(row=1, column=3)
        filters.columnconfigure(0, weight=2)
        filters.columnconfigure(1, weight=1)

        tabs = ttk.Notebook(self.body)
        tabs.pack(fill="both", expand=True)
        self.balances = DataTable(
            tabs,
            [
                Column("sku_code", "Mã SKU", 120),
                Column("sku_name", "Tên sản phẩm", 240, stretch=True),
                Column("location_code", "Vị trí", 110),
                Column("lot_number", "Lô", 110),
                Column("expiry_date", "Hạn dùng", 170, fmt=_expiry),
                Column("available", "Khả dụng", 80, "e", fmt=lambda v, r: format_qty(v)),
                Column("allocated", "Đã giữ", 70, "e", fmt=lambda v, r: format_qty(v)),
                Column("damaged", "Hư", 60, "e", fmt=lambda v, r: format_qty(v)),
                Column(
                    "on_hand", "Tổng tồn", 90, "e", fmt=lambda v, r: f"{format_qty(v)} {r['uom']}"
                ),
                Column("state", "Trạng thái", 100),
            ],
            tone_of=_tone,
            empty_text="Không có tồn kho phù hợp bộ lọc",
        )
        self.history = DataTable(
            tabs,
            [
                Column("performed_at", "Thời điểm", 110, fmt=lambda v, r: _when(v)),
                Column("tx_type", "Loại", 150, fmt=lambda v, r: TX_LABELS.get(str(v), str(v))),
                Column("sku_code", "SKU", 120),
                Column("lot_number", "Lô", 110),
                Column("from_code", "Từ", 110),
                Column("to_code", "Đến", 110),
                Column("qty_change", "Số lượng", 90, "e"),
                Column("ref_doc_type", "Chứng từ", 140, stretch=True),
            ],
            tone_of=lambda r: (
                "ok" if not str(r.get("qty_change", "")).startswith("-") else "danger"
            ),
        )
        tabs.add(self.balances, text="Số dư")
        self.show_history = self.has_role(*HISTORY_ROLES)
        if self.show_history:
            tabs.add(self.history, text="Lịch sử giao dịch")
        self.skus: dict[str, dict[str, Any]] = {}
        self.locations: dict[str, dict[str, Any]] = {}
        self.lots: dict[str, dict[str, Any]] = {}

    def _clear(self) -> None:
        self.sku_box.set(ALL)
        self.loc_box.set(ALL)
        self.refresh()

    def refresh(self) -> None:
        if not self.skus:
            self._load_lookups()
            return
        params: dict[str, Any] = {}
        sku_id = self._picked(self.sku_box.get(), self.skus, "sku_code")
        loc_id = self._picked(self.loc_box.get(), self.locations, "location_code")
        if sku_id:
            params["sku_id"] = sku_id
        if loc_id:
            params["location_id"] = loc_id
        self.call("INV_BALANCES", params, on_ok=self._balances_loaded)
        if not self.show_history:
            return
        hist: dict[str, Any] = {"limit": 100}
        if sku_id:
            hist["sku_id"] = sku_id
        self.call("INV_TRANSACTIONS", hist, on_ok=self._history_loaded)

    @staticmethod
    def _picked(label: str, table: dict[str, dict[str, Any]], key: str) -> str | None:
        if not label or label == ALL:
            return None
        code = label.split(" · ")[0]
        return next((i for i, row in table.items() if row.get(key) == code), None)

    def _load_lookups(self) -> None:
        pending = {"skus", "locations", "lots"}

        def done(name: str) -> None:
            pending.discard(name)
            if not pending:
                self.sku_box.configure(
                    values=[ALL]
                    + sorted(
                        f"{s['sku_code']} · {s.get('sku_name', '')}" for s in self.skus.values()
                    )
                )
                self.loc_box.configure(
                    values=[ALL] + sorted(loc["location_code"] for loc in self.locations.values())
                )
                if self.skus:
                    self.refresh()

        def keep(name: str, key: str, target: dict[str, dict[str, Any]]) -> Any:
            def on_ok(data: Any, reply: dict[str, Any]) -> None:
                target.update({str(row[key]): row for row in data or []})
                done(name)

            return on_ok

        self.call(
            "MD_LIST",
            {"resource": "skus", "page_size": 100},
            on_ok=keep("skus", "sku_id", self.skus),
        )
        self.call(
            "MD_LIST",
            {"resource": "locations", "page_size": 100},
            on_ok=keep("locations", "location_id", self.locations),
        )
        self.call("LOT_LIST", on_ok=keep("lots", "lot_id", self.lots))

    def _balances_loaded(self, data: Any, reply: dict[str, Any]) -> None:
        self.balances.set_rows(balance_rows(data or [], self.skus, self.locations, self.lots))

    def _history_loaded(self, data: Any, reply: dict[str, Any]) -> None:
        def code(loc_id: Any) -> str:
            if not loc_id:
                return "–"
            return str(self.locations.get(str(loc_id), {}).get("location_code") or str(loc_id)[:8])

        rows = []
        for t in data or []:
            qty = _qty(t.get("qty_change"))
            lot = self.lots.get(str(t.get("lot_id")), {}) if t.get("lot_id") else {}
            rows.append(
                {
                    **t,
                    "sku_code": self.skus.get(str(t.get("sku_id")), {}).get("sku_code")
                    or str(t.get("sku_id"))[:8],
                    "lot_number": lot.get("lot_number") or "–",
                    "from_code": code(t.get("from_location_id")),
                    "to_code": code(t.get("to_location_id")),
                    "qty_change": ("+" if qty > 0 else "") + format_qty(qty),
                }
            )
        self.history.set_rows(rows)
