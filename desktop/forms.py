"""Hộp thoại nhập liệu cho các thao tác nghiệp vụ (đếm, duyệt, soạn, đóng gói...).

    ask(
        screen,
        "Ghi số đếm",
        [
            Field("sku_id", "SKU", kind="choice", choices=[(id, "SKU-001 · Sữa")]),
            Field("qty_actual", "Số đếm được", kind="qty"),
            Field("expiry_date", "Hạn dùng", kind="date", required=False),
        ],
        on_submit=lambda values, done: screen.call(
            "GRN_ADD_LINE", {...}, on_ok=lambda *_: done(), on_err=done.failed
        ),
    )

Kiểm dữ liệu ngay tại hộp thoại (bắt buộc, số không âm, ngày). Bấm "Xác nhận" thì hộp thoại khóa
nút và gửi lệnh; server báo lỗi thì hộp thoại mở lại để sửa, không mất dữ liệu đã nhập.
"""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from tkinter import messagebox, ttk
from typing import Any

from desktop import theme

Choice = tuple[str, str]  # (giá trị gửi server, nhãn hiển thị)


@dataclass(frozen=True)
class Field:
    """Một ô nhập.

    ``kind``: ``text``, ``note`` (nhiều dòng), ``password``, ``qty`` (số không âm), ``int``,
    ``date`` (dd/mm/yyyy), ``choice`` (chọn một), ``multi`` (chọn nhiều), ``check``.
    """

    key: str
    label: str
    kind: str = "text"
    required: bool = True
    default: Any = None
    choices: Sequence[Choice] = field(default_factory=tuple)
    hint: str = ""
    positive: bool = False  # với qty: phải lớn hơn 0


class Done:
    """Báo kết quả gửi lệnh cho hộp thoại: ``done()`` đóng, ``done.failed(err)`` mở lại."""

    def __init__(self, dialog: FormDialog) -> None:
        self.dialog = dialog

    def __call__(self, *_args: Any) -> None:
        if self.dialog.winfo_exists():
            self.dialog.destroy()

    def failed(self, err: dict[str, Any]) -> None:
        if self.dialog.winfo_exists():
            self.dialog.set_busy(False)
        self.dialog.on_error(err)


Submit = Callable[[dict[str, Any], Done], None]


class FormDialog(tk.Toplevel):
    def __init__(
        self,
        master: tk.Misc,
        title: str,
        fields: Sequence[Field],
        on_submit: Submit,
        *,
        intro: str = "",
        submit_text: str = "Xác nhận",
        on_error: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        super().__init__(master)
        self.withdraw()
        self.title(title)
        self.configure(background=theme.CARD)
        self.resizable(False, False)
        self.transient(master.winfo_toplevel())
        self.fields = list(fields)
        self.on_submit = on_submit
        self.on_error = on_error or (lambda err: None)
        self.widgets: dict[str, Any] = {}
        self.submit_text = submit_text

        box = ttk.Frame(self, style="Card.TFrame", padding=20)
        box.pack(fill="both", expand=True)
        ttk.Label(box, text=title, style="Section.TLabel", font=(theme.FAMILY, 13, "bold")).pack(
            anchor="w"
        )
        if intro:
            ttk.Label(
                box, text=intro, style="CardMuted.TLabel", wraplength=440, justify="left"
            ).pack(anchor="w", pady=(2, 0))
        for f in self.fields:
            self._add(box, f)
        self.error = ttk.Label(box, text="", style="Error.TLabel", wraplength=440, justify="left")
        self.error.pack(anchor="w", pady=(10, 0))
        bar = ttk.Frame(box, style="Card.TFrame")
        bar.pack(fill="x", pady=(10, 0))
        self.ok = ttk.Button(bar, text=submit_text, style="Primary.TButton", command=self._submit)
        self.ok.pack(side="right")
        self.cancel = ttk.Button(bar, text="Hủy", command=self.destroy)
        self.cancel.pack(side="right", padx=(0, 8))
        self.bind("<Escape>", lambda _e: self.destroy())
        self.bind("<Return>", self._on_return)

        self.update_idletasks()
        parent = master.winfo_toplevel()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_reqwidth()) // 2
        y = parent.winfo_rooty() + max(40, (parent.winfo_height() - self.winfo_reqheight()) // 3)
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.deiconify()
        self.grab_set()
        first = next(iter(self.widgets.values()), None)
        if isinstance(first, ttk.Entry | ttk.Combobox | tk.Text):
            first.focus_set()

    # ------------------------------------------------------------------ dựng ô nhập
    def _add(self, master: tk.Misc, f: Field) -> None:
        row = ttk.Frame(master, style="Card.TFrame")
        row.pack(fill="x", pady=(10, 0))
        if f.kind != "check":
            title = f.label.upper() + ("" if f.required else "  (không bắt buộc)")
            ttk.Label(
                row, text=title, style="CardMuted.TLabel", font=(theme.FAMILY, 8, "bold")
            ).pack(anchor="w")
        widget: Any
        if f.kind == "choice":
            widget = ttk.Combobox(row, state="readonly", width=48, values=[c[1] for c in f.choices])
            values = [c[0] for c in f.choices]
            if f.default in values:
                widget.current(values.index(f.default))
            elif len(f.choices) == 1:
                widget.current(0)
        elif f.kind == "multi":
            frame = ttk.Frame(row, style="Card.TFrame")
            widget = tk.Listbox(
                frame,
                selectmode="multiple",
                height=min(8, max(3, len(f.choices))),
                width=52,
                exportselection=False,
                activestyle="none",
                highlightthickness=1,
                highlightbackground=theme.BORDER,
                selectbackground="#e0e7ff",
                selectforeground=theme.TEXT,
                font=(theme.FAMILY, 10),
            )
            for c in f.choices:
                widget.insert("end", c[1])
            bar = ttk.Scrollbar(frame, orient="vertical", command=widget.yview)
            widget.configure(yscrollcommand=bar.set)
            widget.pack(side="left", fill="both", expand=True)
            bar.pack(side="right", fill="y")
            frame.pack(fill="x", pady=(2, 0))
        elif f.kind == "note":
            widget = tk.Text(
                row,
                height=3,
                width=50,
                wrap="word",
                font=(theme.FAMILY, 10),
                highlightthickness=1,
                highlightbackground=theme.BORDER,
                relief="flat",
            )
            if f.default:
                widget.insert("1.0", str(f.default))
        elif f.kind == "check":
            var = tk.BooleanVar(value=bool(f.default))
            widget = ttk.Checkbutton(row, text=f.label, variable=var, style="Card.TCheckbutton")
            widget.var = var
        else:
            widget = ttk.Entry(row, width=50, show="•" if f.kind == "password" else "")
            if f.default is not None:
                widget.insert(0, str(f.default))
        if f.kind != "multi":
            widget.pack(fill="x", pady=(2, 0))
        if f.hint:
            ttk.Label(row, text=f.hint, style="CardMuted.TLabel", wraplength=440).pack(anchor="w")
        self.widgets[f.key] = widget

    # ------------------------------------------------------------------ đọc, kiểm dữ liệu
    def _raw(self, f: Field) -> Any:
        w = self.widgets[f.key]
        if f.kind == "choice":
            i = w.current()
            return f.choices[i][0] if i >= 0 else None
        if f.kind == "multi":
            return [f.choices[i][0] for i in w.curselection()]
        if f.kind == "note":
            return w.get("1.0", "end").strip()
        if f.kind == "check":
            return bool(w.var.get())
        return w.get().strip()

    def values(self) -> dict[str, Any]:
        """Giá trị đã kiểm; sai thì ném ``ValueError`` với thông điệp tiếng Việt."""
        out: dict[str, Any] = {}
        for f in self.fields:
            raw = self._raw(f)
            empty = raw in (None, "", [])
            if empty:
                if f.required and f.kind != "check":
                    raise ValueError(f"Chưa nhập {f.label.lower()}")
                out[f.key] = [] if f.kind == "multi" else None
                continue
            out[f.key] = convert(f, raw)
        return out

    def _submit(self) -> None:
        if str(self.ok["state"]) == "disabled":
            return
        try:
            data = self.values()
        except ValueError as exc:
            self.error.configure(text=str(exc))
            return
        self.error.configure(text="")
        self.set_busy(True)
        self.on_submit(data, Done(self))

    def _on_return(self, event: tk.Event) -> None:
        if not isinstance(event.widget, tk.Text):
            self._submit()

    def set_busy(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        self.ok.configure(state=state, text="Đang gửi…" if busy else self.submit_text)
        self.cancel.configure(state=state)

    def show_error(self, message: str) -> None:
        self.error.configure(text=message)


def convert(f: Field, raw: Any) -> Any:
    if f.kind in ("qty", "int"):
        try:
            number = Decimal(str(raw).replace(",", "."))
        except InvalidOperation:
            raise ValueError(f"{f.label}: phải là số") from None
        if number < 0 or (f.positive and number == 0):
            raise ValueError(f"{f.label}: phải {'lớn hơn' if f.positive else 'không nhỏ hơn'} 0")
        if f.kind == "int":
            if number != number.to_integral_value():
                raise ValueError(f"{f.label}: phải là số nguyên")
            return int(number)
        return str(number.normalize()) if number == number.to_integral_value() else str(number)
    if f.kind == "date":
        return parse_date(f.label, str(raw)).isoformat()
    return raw


def parse_date(label: str, text: str) -> date:
    for pattern in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    raise ValueError(f"{label}: nhập theo dạng dd/mm/yyyy")


def ask(
    screen: Any,
    title: str,
    fields: Sequence[Field],
    on_submit: Submit,
    *,
    intro: str = "",
    submit_text: str = "Xác nhận",
) -> FormDialog:
    """Mở hộp thoại; lỗi server hiện ngay trong hộp thoại thay vì cửa sổ báo lỗi riêng."""
    dialog: FormDialog

    def on_error(err: dict[str, Any]) -> None:
        details = err.get("details") or {}
        extra = ""
        if isinstance(details, dict) and details.get("errors"):
            extra = " — " + "; ".join(str(e) for e in details["errors"][:4])
        dialog.show_error(f"[{err.get('code', '')}] {err.get('message', '')}{extra}")

    dialog = FormDialog(
        screen, title, fields, on_submit, intro=intro, submit_text=submit_text, on_error=on_error
    )
    return dialog


def confirm(screen: tk.Misc, title: str, message: str) -> bool:
    return bool(messagebox.askyesno(title, message, parent=screen.winfo_toplevel()))
