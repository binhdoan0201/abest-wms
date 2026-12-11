"""Thành phần giao diện dùng chung: bảng dữ liệu, thẻ số liệu, khung có tiêu đề."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from tkinter import ttk
from typing import Any

from desktop import theme

Formatter = Callable[[Any, dict[str, Any]], str]


@dataclass(frozen=True)
class Column:
    """Một cột của bảng: khóa dữ liệu, tiêu đề, độ rộng, căn lề, hàm định dạng."""

    key: str
    title: str
    width: int = 120
    anchor: str = "w"
    fmt: Formatter | None = None
    stretch: bool = False


class DataTable(ttk.Frame):
    """Bảng dữ liệu cuộn được, hiện dòng "Không có dữ liệu" khi trống.

    ``tone_of(row)`` trả về một khóa trong ``theme.TONES`` để tô màu chữ cả dòng.
    """

    def __init__(
        self,
        master: tk.Misc,
        columns: Sequence[Column],
        *,
        height: int = 12,
        on_select: Callable[[dict[str, Any]], None] | None = None,
        on_open: Callable[[dict[str, Any]], None] | None = None,
        tone_of: Callable[[dict[str, Any]], str | None] | None = None,
        empty_text: str = "Không có dữ liệu",
    ) -> None:
        super().__init__(master, style="Card.TFrame")
        self.columns = list(columns)
        self.on_select, self.on_open, self.tone_of = on_select, on_open, tone_of
        self.rows: list[dict[str, Any]] = []
        self.tree = ttk.Treeview(
            self,
            columns=[c.key for c in self.columns],
            show="headings",
            height=height,
            selectmode="browse",
        )
        for c in self.columns:
            self.tree.heading(c.key, text=c.title.upper(), anchor=c.anchor)  # type: ignore[call-overload]
            self.tree.column(
                c.key,
                width=c.width,
                minwidth=60,
                anchor=c.anchor,  # type: ignore[call-overload]
                stretch=c.stretch,
            )
        for tone, color in theme.TONES.items():
            self.tree.tag_configure(tone, foreground=color)
        self.tree.tag_configure("odd", background="#f8fafc")
        yscroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        xscroll = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.empty = ttk.Label(self, text=empty_text, style="CardMuted.TLabel")
        self.tree.bind("<<TreeviewSelect>>", self._selected)
        self.tree.bind("<Double-1>", self._opened)
        self.tree.bind("<Return>", self._opened)
        self.set_rows([])

    def _fit_columns(self, cells: list[list[str]]) -> None:
        """Giãn cột cho vừa tiêu đề và nội dung (chữ to theo DPI màn hình); chỉ giãn, không co.

        Đo bằng lệnh Tcl ``font measure``, không tạo ``tkinter.font.Font``: đối tượng Font bị
        thu gom rác trên luồng mạng sẽ gọi Tcl từ luồng khác và treo luồng đó.
        """
        call = self.tk.call
        body, head = (theme.FAMILY, 10), (theme.FAMILY, 9, "bold")

        def measure(font: tuple[Any, ...], text: str) -> int:
            return int(call("font", "measure", font, text))

        for i, c in enumerate(self.columns):
            need = measure(head, c.title.upper()) + 26
            for row in cells[:200]:
                need = max(need, measure(body, row[i]) + 22)
            limit = c.width * 2 if c.stretch else max(c.width * 2, c.width + 80)
            self.tree.column(c.key, width=max(c.width, min(need, limit)))

    def set_rows(self, rows: Sequence[dict[str, Any]]) -> None:
        self.rows = list(rows)
        self.tree.delete(*self.tree.get_children())
        cells = [[self._cell(c, row) for c in self.columns] for row in self.rows]
        self._fit_columns(cells)
        for i, row in enumerate(self.rows):
            values = cells[i]
            tags = ["odd"] if i % 2 else []
            tone = self.tone_of(row) if self.tone_of else None
            if tone:
                tags.append(tone)
            self.tree.insert("", "end", iid=str(i), values=values, tags=tags)
        if self.rows:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.5, anchor="center")

    def selected(self) -> dict[str, Any] | None:
        sel = self.tree.selection()
        return self.rows[int(sel[0])] if sel else None

    @staticmethod
    def _cell(col: Column, row: dict[str, Any]) -> str:
        value = row.get(col.key)
        if col.fmt is not None:
            return col.fmt(value, row)
        return "" if value is None else str(value)

    def _selected(self, _event: object) -> None:
        row = self.selected()
        if row is not None and self.on_select:
            self.on_select(row)

    def _opened(self, _event: object) -> None:
        row = self.selected()
        if row is not None and self.on_open:
            self.on_open(row)


class Card(ttk.Frame):
    """Khung nền trắng có tiêu đề; nội dung đặt vào ``self.body``."""

    def __init__(self, master: tk.Misc, title: str = "", padding: int = 14) -> None:
        super().__init__(master, style="Card.TFrame", padding=padding)
        if title:
            ttk.Label(self, text=title, style="Section.TLabel").pack(anchor="w", pady=(0, 8))
        self.body = ttk.Frame(self, style="Card.TFrame")
        self.body.pack(fill="both", expand=True)


class StatCard(tk.Frame):
    """Thẻ số liệu: nhãn nhỏ, số lớn, dòng phụ."""

    def __init__(self, master: tk.Misc, title: str) -> None:
        super().__init__(
            master,
            background=theme.CARD,
            highlightbackground=theme.BORDER,
            highlightthickness=1,
            padx=14,
            pady=10,
        )
        tk.Label(
            self,
            text=title.upper(),
            background=theme.CARD,
            foreground=theme.MUTED,
            font=(theme.FAMILY, 8, "bold"),
        ).pack(anchor="w")
        self.value = tk.Label(
            self,
            text="–",
            background=theme.CARD,
            foreground=theme.TEXT,
            font=(theme.FAMILY, 20, "bold"),
        )
        self.value.pack(anchor="w")
        self.sub = tk.Label(
            self,
            text="",
            background=theme.CARD,
            foreground=theme.MUTED,
            font=(theme.FAMILY, 9),
        )
        self.sub.pack(anchor="w")

    def set(self, value: str, sub: str = "", tone: str | None = None) -> None:
        self.value.configure(text=value, foreground=theme.TONES.get(tone or "", theme.TEXT))
        self.sub.configure(text=sub)


def labeled(master: tk.Misc, text: str, widget_factory: Callable[[tk.Misc], tk.Widget]) -> Any:
    """Tạo cặp nhãn + ô nhập xếp dọc trong một khung; trả về ô nhập."""
    box = ttk.Frame(master, style="Card.TFrame")
    ttk.Label(
        box, text=text.upper(), style="CardMuted.TLabel", font=(theme.FAMILY, 8, "bold")
    ).pack(anchor="w")
    widget = widget_factory(box)
    widget.pack(fill="x", pady=(2, 0))
    box.pack(side="left", padx=(0, 10), fill="x", expand=True)
    return widget
