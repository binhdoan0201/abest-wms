"""Khung "Nhật ký gói tin": mọi gói client gửi đi và nhận về trên kết nối socket."""

from __future__ import annotations

import copy
import json
import time
import tkinter as tk
from tkinter import ttk
from typing import Any

from desktop import theme
from netproto.client import Exchange

MAX_ROWS = 500
SECRET_KEYS = {"password", "reauth_password", "old_password", "new_password", "token"}


def mask_secrets(value: Any) -> Any:
    """Bản sao của gói tin với mật khẩu, token thay bằng ******."""
    if isinstance(value, dict):
        return {
            k: ("******" if k in SECRET_KEYS and v else mask_secrets(v)) for k, v in value.items()
        }
    if isinstance(value, list):
        return [mask_secrets(v) for v in value]
    return value


def mask_tokens_in_reply(reply: dict[str, Any]) -> dict[str, Any]:
    """Gói kết quả của LOGIN chứa access_token: che trước khi hiện."""
    shown = copy.deepcopy(reply)
    data = shown.get("data")
    if isinstance(data, dict) and data.get("access_token"):
        data["access_token"] = str(data["access_token"])[:12] + "…(đã che)"
    return shown


def _size(n: int) -> str:
    return f"{n} B" if n < 1024 else f"{n / 1024:.1f} KB"


class PacketLog(ttk.Frame):
    """Bảng gói tin + khung xem chi tiết gói gửi, gói nhận."""

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(master, style="Card.TFrame", padding=(10, 6))
        head = ttk.Frame(self, style="Card.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Nhật ký gói tin", style="Section.TLabel").pack(side="left")
        self.summary = ttk.Label(head, text="", style="CardMuted.TLabel")
        self.summary.pack(side="left", padx=12)
        ttk.Button(head, text="Xóa nhật ký", command=self.clear).pack(side="right")

        pane = ttk.PanedWindow(self, orient="horizontal")
        pane.pack(fill="both", expand=True, pady=(6, 0))

        table = ttk.Frame(pane, style="Card.TFrame")
        cols = ("time", "cmd", "sent", "recv", "result", "ms")
        self.tree = ttk.Treeview(table, columns=cols, show="headings", height=5)
        for key, title, width, anchor in (
            ("time", "Giờ", 72, "w"),
            ("cmd", "Lệnh", 160, "w"),
            ("sent", "Gửi →", 96, "e"),
            ("recv", "← Nhận", 76, "e"),
            ("result", "Kết quả", 120, "w"),
            ("ms", "Thời gian", 76, "e"),
        ):
            self.tree.heading(key, text=title, anchor=anchor)  # type: ignore[call-overload]
            self.tree.column(  # type: ignore[call-overload]
                key, width=width, minwidth=width, anchor=anchor, stretch=True
            )
        self.tree.tag_configure("err", foreground=theme.DANGER)
        self.tree.tag_configure("ok", foreground=theme.TEXT)
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        pane.add(table, weight=3)

        detail = ttk.Frame(pane, style="Card.TFrame")
        self.detail = tk.Text(
            detail,
            height=6,
            width=40,
            wrap="none",
            font=(theme.MONO, 9),
            background="#0f172a",
            foreground="#e2e8f0",
            insertbackground="#e2e8f0",
            relief="flat",
            padx=8,
            pady=6,
        )
        dscroll = ttk.Scrollbar(detail, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=dscroll.set, state="disabled")
        self.detail.pack(side="left", fill="both", expand=True)
        dscroll.pack(side="right", fill="y")
        pane.add(detail, weight=2)

        self.items: dict[str, Exchange] = {}
        self.count = 0
        self.total_sent = 0
        self.total_recv = 0
        self.tree.bind("<<TreeviewSelect>>", self._show_selected)
        self._show_text("Chọn một dòng để xem nội dung gói gửi đi và gói nhận về.")

    def add(self, ex: Exchange) -> None:
        self.count += 1
        self.total_sent += ex.sent_bytes
        self.total_recv += ex.received_bytes
        res = ex.response
        ok = bool(res.get("ok"))
        result = (
            f"{res.get('status')} OK"
            if ok
            else f"{res.get('status')} {(res.get('error') or {}).get('code', 'LỖI')}"
        )
        sent = _size(ex.sent_bytes) + (" + file" if ex.file_name else "")
        iid = str(self.count)
        self.items[iid] = ex
        self.tree.insert(
            "",
            0,
            iid=iid,
            values=(
                time.strftime("%H:%M:%S"),
                ex.request.get("cmd"),
                sent,
                _size(ex.received_bytes),
                result,
                f"{ex.elapsed_ms:.0f} ms",
            ),
            tags=("ok" if ok else "err",),
        )
        children = self.tree.get_children()
        for old in children[MAX_ROWS:]:
            self.tree.delete(old)
            self.items.pop(old, None)
        self.summary.configure(
            text=f"{self.count} lượt · gửi {_size(self.total_sent)} · nhận {_size(self.total_recv)}"
        )

    def clear(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self.items.clear()
        self.count = self.total_sent = self.total_recv = 0
        self.summary.configure(text="")
        self._show_text("")

    def _show_selected(self, _event: object) -> None:
        sel = self.tree.selection()
        ex = self.items.get(sel[0]) if sel else None
        if ex is None:
            return
        request = mask_secrets(ex.request)
        if ex.file_name:
            request["file"] = {"name": ex.file_name, "note": "nội dung file gửi ngay sau phần đầu"}
        text = (
            f"→ GÓI GỬI ({_size(ex.sent_bytes)})\n"
            + json.dumps(request, ensure_ascii=False, indent=2)
            + f"\n\n← GÓI NHẬN ({_size(ex.received_bytes)}, {ex.elapsed_ms:.0f} ms)\n"
            + json.dumps(mask_tokens_in_reply(ex.response), ensure_ascii=False, indent=2)
        )
        self._show_text(text)

    def _show_text(self, text: str) -> None:
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")
