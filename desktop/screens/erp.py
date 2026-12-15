"""Tích hợp ERP: ERP gửi chứng từ dạng file JSON qua socket, giả lập lỗi, hàng đợi đồng bộ."""

from __future__ import annotations

import json
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Any

from common.formatting import format_vn_datetime, vi_label
from desktop import theme
from desktop.screens.base import Screen
from desktop.widgets import Card, Column, DataTable

DOC_TYPES = {
    "Đơn mua (PO)": "ERP_PUSH_PO",
    "Thông báo giao hàng (ASN)": "ERP_PUSH_ASN",
    "Đơn xuất (SO)": "ERP_PUSH_SO",
}
SAMPLE_DIR = Path(__file__).resolve().parents[2] / "docs" / "demo" / "socket"
PREVIEW_BYTES = 4000
SYNC_STATUS = {
    "PENDING": "Chờ gửi",
    "SUCCESS": "Thành công",
    "FAILED_BUSINESS": "Lỗi nghiệp vụ",
    "FAILED_TECHNICAL": "Lỗi kỹ thuật",
    "RESOLVED": "Đã xử lý tay",
}


class ErpScreen(Screen):
    title = "Tích hợp ERP / TMS"
    subtitle = "ERP gửi chứng từ bằng gói tin kèm file JSON; theo dõi hàng đợi gửi ERP."
    scrollable = True

    def build(self) -> None:
        self.file_path: Path | None = None
        top = ttk.Frame(self.body)
        top.pack(fill="x")
        if self.has_perm("AD-1"):
            self._build_push(top)
            self._build_mock(top)
        if self.has_perm("AD-1", "QL-2.1"):
            self._build_queue()

    # ------------------------------------------------------------------ gửi file
    def _build_push(self, parent: ttk.Frame) -> None:
        card = Card(parent, "ERP gửi chứng từ (gói tin kèm file)")
        card.pack(side="left", fill="both", expand=True, padx=(0, 10))
        row = ttk.Frame(card.body, style="Card.TFrame")
        row.pack(fill="x")
        self.doc_type = ttk.Combobox(row, state="readonly", values=list(DOC_TYPES), width=26)
        self.doc_type.set(next(iter(DOC_TYPES)))
        self.doc_type.pack(side="left")
        ttk.Button(row, text="Chọn file JSON…", command=self._pick_file).pack(side="left", padx=8)
        self.send_btn = ttk.Button(
            row,
            text="Gửi file sang server",
            style="Primary.TButton",
            command=self._send,
            state="disabled",
        )
        self.send_btn.pack(side="left")
        self.file_label = ttk.Label(card.body, text="Chưa chọn file", style="CardMuted.TLabel")
        self.file_label.pack(anchor="w", pady=(8, 4))
        self.preview = tk.Text(
            card.body,
            height=9,
            wrap="none",
            font=(theme.MONO, 9),
            background="#f8fafc",
            relief="flat",
            padx=8,
            pady=6,
        )
        self.preview.pack(fill="both", expand=True)
        self.preview.configure(state="disabled")
        self.push_result = ttk.Label(card.body, text="", style="Card.TLabel", wraplength=820)
        self.push_result.pack(anchor="w", pady=(6, 0))

    def _pick_file(self) -> None:
        initial = SAMPLE_DIR if SAMPLE_DIR.exists() else Path.cwd()
        chosen = filedialog.askopenfilename(
            parent=self,
            title="Chọn file chứng từ ERP",
            initialdir=str(initial),
            filetypes=[("JSON", "*.json"), ("Mọi file", "*.*")],
        )
        if chosen:
            self.set_file(Path(chosen))

    def set_file(self, path: Path) -> None:
        self.file_path = path
        raw = path.read_bytes()
        text = raw[:PREVIEW_BYTES].decode("utf-8", errors="replace")
        if len(raw) > PREVIEW_BYTES:
            text += "\n…"
        self.file_label.configure(text=f"{path.name} · {len(raw)} byte")
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", text)
        self.preview.configure(state="disabled")
        name = path.name.lower()
        if name.startswith("so"):
            self.doc_type.set("Đơn xuất (SO)")
        elif name.startswith("asn"):
            self.doc_type.set("Thông báo giao hàng (ASN)")
        elif name.startswith("po"):
            self.doc_type.set("Đơn mua (PO)")
        self.send_btn.configure(state="normal")
        self.push_result.configure(text="")

    def _send(self) -> None:
        if self.file_path is None:
            return
        cmd = DOC_TYPES[self.doc_type.get()]
        self.send_btn.configure(state="disabled")
        self.push_result.configure(text=f"Đang gửi {self.file_path.name}…", foreground=theme.MUTED)
        self.call(cmd, on_ok=self._pushed, on_err=self._push_failed, file_path=self.file_path)

    def _pushed(self, data: Any, reply: dict[str, Any]) -> None:
        self.send_btn.configure(state="normal")
        status = SYNC_STATUS.get(str(data.get("status")), data.get("status"))
        number = (
            data.get("erp_po_number")
            or data.get("erp_order_number")
            or data.get("erp_asn_number")
            or data.get("doc_number")
            or ""
        )
        self.push_result.configure(
            text=f"Server nhận ({reply.get('status')}): {vi_label(data.get('doc_type'))} "
            f"{number} · {status}",
            foreground=theme.SUCCESS,
        )
        if hasattr(self, "queue"):
            self.refresh()

    def _push_failed(self, err: dict[str, Any]) -> None:
        self.send_btn.configure(state="normal")
        code, message = str(err.get("code", "")), str(err.get("message", ""))
        text = message if message.startswith(code) else f"{code}: {message}"
        details = err.get("details") or {}
        problems = [str(e) for e in details.get("errors") or []]
        problems += [
            f"{m.get('field')}: mã {m.get('code')} không có trong danh mục WMS"
            for m in details.get("missing") or []
            if isinstance(m, dict)
        ]
        if problems:
            text += "\n" + "\n".join(f"  • {x}" for x in problems)
        self.push_result.configure(text=text, foreground=theme.DANGER)

    # ------------------------------------------------------------------ giả lập lỗi
    def _build_mock(self, parent: ttk.Frame) -> None:
        card = Card(parent, "Giả lập lỗi hệ thống ngoài (biến thể demo)")
        card.pack(side="left", fill="y")
        self.mock_system = ttk.Combobox(
            card.body, state="readonly", values=["TMS", "ERP"], width=24
        )
        self.mock_system.set("TMS")
        self.mock_kind = ttk.Combobox(
            card.body,
            state="readonly",
            width=24,
            values=["Không lỗi", "Lỗi kỹ thuật", "Lỗi nghiệp vụ"],
        )
        self.mock_kind.set("Lỗi kỹ thuật")
        self.mock_times = ttk.Spinbox(card.body, from_=0, to=100, width=6)
        self.mock_times.set("1")
        for label, widget in (
            ("Hệ thống", self.mock_system),
            ("Kiểu lỗi", self.mock_kind),
            ("Số lần lỗi", self.mock_times),
        ):
            ttk.Label(card.body, text=label, style="CardMuted.TLabel").pack(anchor="w")
            widget.pack(anchor="w", pady=(0, 6))
        ttk.Button(card.body, text="Áp dụng", command=self._apply_mock).pack(anchor="w")
        self.mock_result = ttk.Label(card.body, text="", style="Card.TLabel", wraplength=230)
        self.mock_result.pack(anchor="w", pady=(6, 0))

    def _apply_mock(self) -> None:
        kind = {
            "Không lỗi": "NONE",
            "Lỗi kỹ thuật": "TECHNICAL_ERROR",
            "Lỗi nghiệp vụ": "BUSINESS_ERROR",
        }[self.mock_kind.get()]
        body = {
            "system": self.mock_system.get(),
            "error_category": kind,
            "times": int(self.mock_times.get() or 0),
        }

        def done(data: Any, reply: dict[str, Any]) -> None:
            self.mock_result.configure(
                text=f"Đã cài: {body['system']} {self.mock_kind.get().lower()} "
                f"{body['times']} lần",
                foreground=theme.SUCCESS,
            )

        self.call("MOCK_FAILURES_SET", {"body": body}, on_ok=done)

    # ------------------------------------------------------------------ hàng đợi
    def _build_queue(self) -> None:
        card = Card(self.body, "Hàng đợi đồng bộ ERP")
        card.pack(fill="both", expand=True, pady=(10, 0))
        bar = ttk.Frame(card.body, style="Card.TFrame")
        bar.pack(fill="x", pady=(0, 6))
        ttk.Button(bar, text="Chạy hàng đợi", style="Primary.TButton", command=self._process).pack(
            side="left"
        )
        self.queue_result = ttk.Label(bar, text="", style="Card.TLabel")
        self.queue_result.pack(side="left", padx=10)
        self.queue = DataTable(
            card.body,
            [
                Column("created_at", "Thời điểm", 130, fmt=lambda v, r: format_vn_datetime(v)),
                Column("external_system", "Hệ thống", 80),
                Column(
                    "direction",
                    "Chiều",
                    80,
                    fmt=lambda v, r: "Gửi đi" if v == "OUTBOUND" else "Nhận về",
                ),
                Column("doc_type", "Chứng từ", 90),
                Column(
                    "status", "Trạng thái", 120, fmt=lambda v, r: SYNC_STATUS.get(str(v), str(v))
                ),
                Column("retry_count", "Lần thử", 70, "e"),
                Column("error_message", "Lỗi", 300, stretch=True, fmt=lambda v, r: v or ""),
            ],
            height=8,
            tone_of=lambda r: {
                "SUCCESS": "ok",
                "FAILED_TECHNICAL": "danger",
                "FAILED_BUSINESS": "danger",
            }.get(str(r.get("status"))),
            empty_text="Hàng đợi trống",
        )
        self.queue.pack(fill="both", expand=True)

    def _process(self) -> None:
        def done(data: Any, reply: dict[str, Any]) -> None:
            self.queue_result.configure(
                text=f"Đã xử lý {data.get('processed', 0)}: thành công {data.get('SUCCESS', 0)}, "
                f"lỗi kỹ thuật {data.get('FAILED_TECHNICAL', 0)}, "
                f"lỗi nghiệp vụ {data.get('FAILED_BUSINESS', 0)}",
                foreground=theme.SUCCESS,
            )
            self.refresh()

        self.call("SYNC_LOG_PROCESS", on_ok=done)

    def refresh(self) -> None:
        if hasattr(self, "queue"):
            self.call(
                "SYNC_LOG_LIST",
                {"page_size": 50},
                on_ok=lambda data, reply: self.queue.set_rows(data or []),
            )


def pretty(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2)
