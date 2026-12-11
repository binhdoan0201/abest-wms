"""Khung chứng từ: danh sách bên trái, chi tiết chứng từ đang chọn và nút thao tác bên phải.

    panel = DocPanel(
        parent,
        key="grn_id",
        list_columns=[Column("grn_number", "Số GRN")],
        line_columns=[Column("sku_code", "SKU")],
        statuses=("COUNTING", "PENDING_D1"),
        on_select=self._open_grn,
    )
    submit = panel.add_action("Chốt đếm", self._submit, primary=True)
    ...
    panel.set_rows(rows)                      # giữ dòng đang chọn sau khi tải lại
    panel.show_detail("GRN-001", "Đang đếm · PO-01", lines, facts=[("Đếm lại", "0 lần")])
    panel.enable(submit, grn["status"] == "COUNTING")
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import ttk
from typing import Any

from common.formatting import vi_label
from desktop import theme
from desktop.widgets import Column, DataTable

ALL = "Tất cả trạng thái"
Row = dict[str, Any]


class DocPanel(ttk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        *,
        key: str,
        list_columns: Sequence[Column],
        line_columns: Sequence[Column],
        on_select: Callable[[Row], None],
        on_filter: Callable[[], None] | None = None,
        statuses: Sequence[str] = (),
        status_context: str | None = None,
        list_title: str = "",
        lines_title: str = "Các dòng",
        row_tone: Callable[[Row], str | None] | None = None,
        line_tone: Callable[[Row], str | None] | None = None,
        on_line_open: Callable[[Row], None] | None = None,
        empty_text: str = "Chưa có chứng từ",
        hint: str = "Chọn một chứng từ bên trái để xem chi tiết và thao tác.",
    ) -> None:
        super().__init__(master)
        self.key = key
        self.on_select_cb = on_select
        self.statuses = tuple(statuses)
        self.current: Row | None = None
        split = ttk.PanedWindow(self, orient="horizontal")
        split.pack(fill="both", expand=True)

        # ---- bên trái: danh sách
        left = ttk.Frame(split, style="Card.TFrame", padding=10)
        bar = ttk.Frame(left, style="Card.TFrame")
        bar.pack(fill="x", pady=(0, 6))
        if list_title:
            ttk.Label(bar, text=list_title, style="Section.TLabel").pack(side="left", padx=(0, 8))
        self.filter: ttk.Combobox | None = None
        if self.statuses:
            values = [ALL] + [vi_label(s, status_context) for s in self.statuses]
            self.filter = ttk.Combobox(bar, state="readonly", values=values, width=22)
            self.filter.set(ALL)
            self.filter.pack(side="left")
            if on_filter is not None:
                self.filter.bind("<<ComboboxSelected>>", lambda _e: on_filter())
        self.list_buttons = ttk.Frame(bar, style="Card.TFrame")
        self.list_buttons.pack(side="right")
        self.count = ttk.Label(left, text="", style="CardMuted.TLabel")
        self.count.pack(side="bottom", anchor="e", pady=(4, 0))
        self.table = DataTable(
            left, list_columns, on_select=self._selected, tone_of=row_tone, empty_text=empty_text
        )
        self.table.pack(fill="both", expand=True)
        split.add(left, weight=4)

        # ---- bên phải: chi tiết
        right = ttk.Frame(split, style="Card.TFrame", padding=(14, 10))
        self.title = ttk.Label(
            right,
            text="Chưa chọn chứng từ",
            style="Section.TLabel",
            font=(theme.FAMILY, 13, "bold"),
        )
        self.title.pack(anchor="w")
        self.hint_label = ttk.Label(right, text=hint, style="CardMuted.TLabel", wraplength=560)
        self.hint_label.pack(anchor="w", pady=(2, 6))
        self.facts = ttk.Frame(right, style="Card.TFrame")
        self.facts.pack(fill="x")
        self.actions = ttk.Frame(right, style="Card.TFrame")
        self.actions.pack(fill="x", pady=(8, 2))
        self.actions.bind("<Configure>", self._flow)
        self.lines_label = ttk.Label(right, text=lines_title.upper(), style="CardMuted.TLabel")
        self.lines_label.pack(anchor="w")
        self.lines = DataTable(
            right,
            line_columns,
            height=6,
            tone_of=line_tone,
            on_open=on_line_open,
            empty_text="Chưa có dòng nào",
        )
        self.lines.pack(fill="both", expand=True, pady=(2, 0))
        split.add(right, weight=5)
        self._buttons: list[ttk.Button] = []
        self._layout: list[tuple[int, int]] = []
        self._split = split
        self.bind("<Map>", self._place_sash, add="+")

    def _place_sash(self, _event: object = None) -> None:
        width = self._split.winfo_width()
        if width > 1 and not getattr(self, "_sash_placed", False):
            self._sash_placed = True
            self._split.sashpos(0, int(width * 0.42))

    # ------------------------------------------------------------------ nút thao tác
    def add_action(
        self, text: str, command: Callable[[], None], *, primary: bool = False, danger: bool = False
    ) -> ttk.Button:
        style = "Primary.TButton" if primary else ("Danger.TButton" if danger else "TButton")
        btn = ttk.Button(self.actions, text=text, command=command, style=style, state="disabled")
        self._buttons.append(btn)
        self._flow()
        return btn

    def _flow(self, _event: object = None) -> None:
        """Xếp nút theo hàng, hết chỗ thì xuống hàng (khung chi tiết hẹp khi cửa sổ nhỏ).

        Chỉ grid lại khi vị trí nút thay đổi: grid gây ``<Configure>``, grid lại vô điều kiện
        sẽ thành vòng lặp sự kiện làm treo giao diện.
        """
        width = self.actions.winfo_width()
        if width <= 1:
            width = 640
        row = col = used = 0
        layout: list[tuple[int, int]] = []
        for btn in self._buttons:
            need = btn.winfo_reqwidth() + 6
            if col and used + need > width:
                row, col, used = row + 1, 0, 0
            layout.append((row, col))
            col, used = col + 1, used + need
        if layout == self._layout:
            return
        self._layout = layout
        for btn, (r, c) in zip(self._buttons, layout, strict=True):
            btn.grid(row=r, column=c, padx=(0, 6), pady=(0, 6), sticky="w")

    def add_list_button(
        self, text: str, command: Callable[[], None], *, primary: bool = True
    ) -> ttk.Button:
        btn = ttk.Button(
            self.list_buttons,
            text=text,
            command=command,
            style="Primary.TButton" if primary else "TButton",
        )
        btn.pack(side="right", padx=(6, 0))
        return btn

    @staticmethod
    def enable(button: ttk.Button | None, condition: bool) -> None:
        if button is not None:
            button.configure(state="normal" if condition else "disabled")

    # ------------------------------------------------------------------ danh sách
    def status_filter(self) -> str | None:
        if self.filter is None or self.filter.get() == ALL:
            return None
        return self.statuses[self.filter.current() - 1]

    def set_rows(self, rows: Sequence[Row], total: int | None = None) -> None:
        keep = self.current.get(self.key) if self.current else None
        self.table.set_rows(rows)
        self.count.configure(
            text=f"{len(rows)} dòng" + (f" / tổng {total}" if total and total != len(rows) else "")
        )
        if keep is not None and not self.select(keep):
            # chứng từ vừa xử lý đã sang bước của người khác (vd. đã duyệt, đã xuất)
            self.clear_detail(
                "Chứng từ vừa xử lý không còn trong danh sách đang lọc: đã chuyển sang bước tiếp "
                "theo hoặc thuộc việc của người khác."
            )

    def select(self, value: Any) -> bool:
        """Chọn lại dòng có ``key`` = ``value`` (vd. chứng từ vừa tạo)."""
        for i, row in enumerate(self.table.rows):
            if str(row.get(self.key)) == str(value):
                self.table.tree.selection_set(str(i))
                self.table.tree.see(str(i))
                return True
        return False

    def _selected(self, row: Row) -> None:
        self.current = row
        self.on_select_cb(row)

    # ------------------------------------------------------------------ chi tiết
    def show_detail(
        self,
        title: str,
        info: str,
        lines: Sequence[Row],
        facts: Sequence[tuple[str, str]] = (),
        tone: str | None = None,
    ) -> None:
        self.title.configure(text=title, foreground=theme.TONES.get(tone or "", theme.TEXT))
        self.hint_label.configure(text=info)
        for child in self.facts.winfo_children():
            child.destroy()
        for i, (label, value) in enumerate(facts):
            cell = ttk.Frame(self.facts, style="Card.TFrame")
            cell.grid(row=i // 3, column=i % 3, sticky="w", padx=(0, 22), pady=(0, 4))
            ttk.Label(
                cell, text=label.upper(), style="CardMuted.TLabel", font=(theme.FAMILY, 8, "bold")
            ).pack(anchor="w")
            ttk.Label(cell, text=value or "–", style="Card.TLabel").pack(anchor="w")
        self.lines.set_rows(lines)

    def clear_detail(self, hint: str = "Chọn một chứng từ bên trái để xem chi tiết.") -> None:
        self.current = None
        self.show_detail("Chưa chọn chứng từ", hint, [])
        for btn in self._buttons:
            self.enable(btn, False)
