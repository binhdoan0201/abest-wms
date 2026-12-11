"""Màn Nhập kho: mở phiếu nhận hàng (GRN) từ PO, đếm mù, chốt đếm, đếm lại, hoàn tất, cất pallet.

Luồng chính (mỗi bước là một lệnh socket):

    nv_nhan  GRN_CREATE → GRN_ADD_LINE (từng dòng, không thấy số chứng từ) → GRN_SUBMIT
    thukho   duyệt lệch ở màn Phê duyệt (hoặc yêu cầu đếm lại → nv_nhan2 GRN_RECOUNT)
    nv_nhan  GRN_COMPLETE → tồn kho tăng, pallet chờ cất
    nv_cat   PUTAWAY_SUGGEST → PUTAWAY_CONFIRM (quét mã vạch vị trí)
"""

from __future__ import annotations

from functools import partial
from tkinter import ttk
from typing import Any

from common.formatting import format_qty, format_vn_date, format_vn_datetime, vi_label
from desktop.docpanel import DocPanel
from desktop.forms import Field, ask, confirm
from desktop.screens.base import Screen
from desktop.screens.lists import dt, label, qty, yes_no
from desktop.widgets import Column, DataTable

Row = dict[str, Any]
GRN_STATUSES = ("COUNTING", "PENDING_D1", "PENDING_D2", "APPROVED", "REJECTED", "CLOSED")
OPEN_PO = ("PENDING", "RECEIVING", "PARTIAL_RECEIVED")
WAITING_PALLETS = ("STAGED", "PUTAWAY_IN_PROGRESS")
RECEIPT_REASONS = ("DAMAGED", "DISCREPANCY")


def by_id(rows: list[Row], key: str) -> dict[str, Row]:
    return {str(r.get(key)): r for r in rows if r.get(key)}


def sku_text(skus: dict[str, Row], sku_id: Any) -> tuple[str, str]:
    sku = skus.get(str(sku_id), {})
    return str(sku.get("sku_code") or str(sku_id or "")[:8]), str(sku.get("sku_name") or "")


class InboundScreen(Screen):
    title = "Nhập kho & cất hàng"
    subtitle = "Phiếu nhận hàng đếm mù từ đơn mua ERP, duyệt lệch, nhập tồn, cất pallet lên kệ."

    def build(self) -> None:
        self.skus: dict[str, Row] = {}
        self.locations: dict[str, Row] = {}
        self.reasons: list[Row] = []
        self.pos: dict[str, Row] = {}
        self.grn: Row | None = None
        self.pallet: Row | None = None
        notebook = ttk.Notebook(self.body)
        notebook.pack(fill="both", expand=True)
        self.grn_panel: DocPanel | None = None
        self.pallet_panel: DocPanel | None = None
        self.po_table: DataTable | None = None
        if self.has_perm("NH-1", "NH-5"):
            notebook.add(self._build_grn(notebook), text="Phiếu nhận hàng (GRN)")
        if self.has_role("thukho", "quanly", "nv-cat"):
            notebook.add(self._build_putaway(notebook), text="Cất hàng")
        if self.has_perm("NH-1"):
            page = ttk.Frame(notebook, style="Card.TFrame", padding=10)
            self.po_table = DataTable(
                page,
                (
                    Column("erp_po_number", "Số PO (ERP)", 200),
                    Column("status", "Trạng thái", 170, fmt=label("PO")),
                    Column(
                        "expected_date", "Giao dự kiến", 140, fmt=lambda v, r: format_vn_date(v)
                    ),
                    Column("created_at", "Nhận từ ERP", 140, fmt=dt, stretch=True),
                ),
            )
            self.po_table.pack(fill="both", expand=True)
            notebook.add(page, text="Đơn mua (PO)")

    # ================================================================== GRN
    def _build_grn(self, master: ttk.Notebook) -> DocPanel:
        panel = DocPanel(
            master,
            key="grn_id",
            list_columns=(
                Column("grn_number", "Số GRN", 175),
                Column("status", "Trạng thái", 130, fmt=label("GRN")),
                Column("has_discrepancy", "Lệch", 50, fmt=yes_no),
                Column("created_at", "Mở lúc", 110, fmt=dt, stretch=True),
            ),
            line_columns=(
                Column("sku_code", "SKU", 105),
                Column("sku_name", "Tên hàng", 170, stretch=True),
                Column("lot_text", "Lô / hạn", 130),
                Column("uom_code", "ĐVT", 50),
                Column("qty_actual", "Đếm được", 80, "e", fmt=qty),
                Column("qty_damaged", "Hư", 50, "e", fmt=qty),
                Column("reason_code", "Lý do", 120),
            ),
            statuses=GRN_STATUSES,
            status_context="GRN",
            on_select=self._open_grn,
            on_filter=self.refresh,
            row_tone=lambda r: "warn" if r.get("has_discrepancy") else None,
            line_tone=lambda r: "danger" if damaged(r) else None,
            lines_title="Số đếm (đếm mù: không hiện số lượng chứng từ)",
            empty_text="Chưa có phiếu nhận hàng",
        )
        if self.can("NH-1", "X"):
            panel.add_list_button("Mở GRN từ PO", self._create_grn)
        self.btn_count = (
            panel.add_action("Ghi số đếm", self._add_line, primary=True)
            if self.can("NH-2", "X")
            else None
        )
        self.btn_submit = (
            panel.add_action("Chốt đếm", self._submit) if self.can("NH-1", "X") else None
        )
        self.btn_recount = (
            panel.add_action("Đếm lại", self._recount) if self.can("NH-5", "X") else None
        )
        self.btn_complete = (
            panel.add_action("Hoàn tất nhập tồn", self._complete, primary=True)
            if self.can("NH-1", "X")
            else None
        )
        self.grn_panel = panel
        return panel

    def refresh(self) -> None:
        self.lookup("skus", lambda rows: self.skus.update(by_id(rows, "sku_id")))
        self.lookup("locations", lambda rows: self.locations.update(by_id(rows, "location_id")))
        if self.grn_panel is not None or self.po_table is not None:
            self.call("PO_LIST", {"page_size": 100}, on_ok=self._pos_loaded)
        if self.grn_panel is not None:
            params: Row = {"page_size": 100}
            if status := self.grn_panel.status_filter():
                params["status"] = status
            self.call("GRN_LIST", params, on_ok=self._grns_loaded)
        if self.pallet_panel is not None:
            self._load_pallets()

    def _pos_loaded(self, data: Any, reply: Row) -> None:
        rows = list(data or [])
        self.pos = by_id(rows, "po_id")
        if self.po_table is not None:
            self.po_table.set_rows(rows)

    def _grns_loaded(self, data: Any, reply: Row) -> None:
        assert self.grn_panel is not None
        self.grn_panel.set_rows(list(data or []), (reply.get("meta") or {}).get("total"))

    def _open_grn(self, row: Row) -> None:
        self.call("GRN_GET", {"grn_id": row["grn_id"]}, on_ok=self._grn_loaded)

    def _grn_loaded(self, grn: Any, reply: Row) -> None:
        assert self.grn_panel is not None
        if not isinstance(grn, dict):
            return
        self.grn = grn
        lines = []
        for ln in grn.get("lines") or []:
            code, name = sku_text(self.skus, ln.get("sku_id"))
            lot = ln.get("lot_number") or ("có lô" if ln.get("lot_id") else "")
            lines.append({**ln, "sku_code": code, "sku_name": name, "lot_text": lot or "–"})
        status = str(grn.get("status") or "")
        po = self.pos.get(str(grn.get("po_id")), {})
        facts = [
            ("Đơn mua", str(po.get("erp_po_number") or "–")),
            ("Trạng thái", vi_label(status, "GRN")),
            ("Phiên bản", str(grn.get("version_no"))),
            ("Mở lúc", format_vn_datetime(grn.get("started_at") or grn.get("created_at"))),
            ("Đếm lại", f"{grn.get('recount_count') or 0} lần"),
            ("Có lệch", "Có" if grn.get("has_discrepancy") else "–"),
        ]
        hint = {
            "COUNTING": "Đang đếm: ghi số đếm từng dòng rồi chốt đếm.",
            "PENDING_D1": "Đã chốt, có lệch: chờ Thủ kho duyệt ở màn Phê duyệt.",
            "PENDING_D2": "Lệch lớn: chờ Quản lý duyệt ở màn Phê duyệt.",
            "APPROVED": "Đã duyệt: bấm Hoàn tất nhập tồn để ghi tồn và tạo pallet.",
            "CLOSED": "Đã nhập tồn; pallet chờ cất ở tab Cất hàng.",
            "REJECTED": "Hồ sơ lệch bị từ chối.",
        }.get(status, "")
        if grn.get("can_recount"):
            hint = "Thủ kho yêu cầu đếm lại: người đếm lại phải khác người đếm lần trước."
        self.grn_panel.show_detail(
            str(grn.get("grn_number") or ""),
            hint,
            lines,
            facts,
            tone="warn" if grn.get("has_discrepancy") else None,
        )
        self.grn_panel.enable(self.btn_count, status in ("DRAFT", "COUNTING"))
        self.grn_panel.enable(self.btn_submit, status in ("DRAFT", "COUNTING") and bool(lines))
        self.grn_panel.enable(self.btn_recount, bool(grn.get("can_recount")))
        self.grn_panel.enable(self.btn_complete, status == "APPROVED")

    def _reload_grn(self, grn_id: Any, message: str) -> None:
        self.flash(message)
        if self.grn_panel is not None:
            self.grn_panel.current = {"grn_id": grn_id}
        self.refresh()

    # ------------------------------------------------------------------ thao tác GRN
    def _create_grn(self) -> None:
        choices = [
            (pid, f"{po.get('erp_po_number')} · {vi_label(po.get('status'), 'PO')}")
            for pid, po in self.pos.items()
            if po.get("status") in OPEN_PO
        ]
        if not choices:
            self.flash("Chưa có đơn mua nào đang chờ nhận (ERP gửi PO ở màn Tích hợp ERP)", "warn")
            return

        def submit(values: Row, done: Any) -> None:
            def ok(grn: Any, reply: Row) -> None:
                done()
                self._reload_grn(grn.get("grn_id"), f"Đã mở {grn.get('grn_number')}")

            self.call(
                "GRN_CREATE", {"body": {"po_id": values["po_id"]}}, on_ok=ok, on_err=done.failed
            )

        ask(
            self,
            "Mở phiếu nhận hàng",
            [Field("po_id", "Đơn mua (PO) đang chờ nhận", kind="choice", choices=choices)],
            submit,
            intro="Phiếu nhận hàng đếm mù: người đếm không thấy số lượng trên chứng từ.",
            submit_text="Mở GRN",
        )

    def _add_line(self) -> None:
        grn = self.grn
        if grn is None:
            return
        po_id = grn.get("po_id")
        if po_id:
            self.call("PO_GET", {"po_id": po_id}, on_ok=lambda po, r: self._ask_line(grn, po))
        else:
            self._ask_line(grn, None)

    def _ask_line(self, grn: Row, po: Any) -> None:
        options: list[tuple[str, Row]] = []
        if isinstance(po, dict) and po.get("lines"):
            for ln in po["lines"]:
                options.append((str(ln["po_line_id"]), ln))
        else:
            for sid, sku in self.skus.items():
                options.append((sid, {"sku_id": sid, "uom_code": sku.get("base_uom")}))
        by_key = dict(options)
        choices = []
        for key, ln in options:
            code, name = sku_text(self.skus, ln.get("sku_id"))
            choices.append((key, f"{code} · {name} ({ln.get('uom_code') or ''})"))

        def reasons_ready(rows: list[Row]) -> None:
            reasons = [
                (str(r["reason_code"]), f"{r['reason_code']} · {r.get('description') or ''}")
                for r in rows
                if r.get("reason_category") in RECEIPT_REASONS and r.get("is_active", True)
            ]
            fields = [
                Field("line", "Mặt hàng", kind="choice", choices=choices),
                Field("qty_actual", "Số lượng đếm được (hàng tốt)", kind="qty"),
                Field("qty_damaged", "Số lượng hư hỏng", kind="qty", required=False, default="0"),
                Field(
                    "reason_code",
                    "Lý do hư / lệch",
                    kind="choice",
                    choices=reasons,
                    required=False,
                    hint="Bắt buộc khi có hàng hư.",
                ),
                Field("lot_number", "Số lô", required=False, hint="Hàng quản lý theo lô, hạn dùng"),
                Field("expiry_date", "Hạn dùng (dd/mm/yyyy)", kind="date", required=False),
            ]
            ask(
                self,
                f"Ghi số đếm · {grn.get('grn_number')}",
                fields,
                partial(self._send_line, grn, by_key),
                intro="Đếm thực tế tại cửa nhận; số trên chứng từ được ẩn (đếm mù).",
                submit_text="Ghi số đếm",
            )

        self.lookup("reason-codes", reasons_ready)

    def _send_line(self, grn: Row, by_key: dict[str, Row], values: Row, done: Any) -> None:
        ln = by_key[values["line"]]
        body = {
            "sku_id": ln.get("sku_id"),
            "uom_code": ln.get("uom_code"),
            "qty_actual": values["qty_actual"],
            "qty_damaged": values["qty_damaged"] or "0",
            "reason_code": values["reason_code"],
            "lot_number": values["lot_number"],
            "expiry_date": values["expiry_date"],
            "version_no": grn.get("version_no"),
        }
        if ln.get("po_line_id"):
            body["po_line_id"] = ln["po_line_id"]

        def ok(_data: Any, _reply: Row) -> None:
            done()
            self._reload_grn(grn["grn_id"], "Đã ghi số đếm")

        self.call(
            "GRN_ADD_LINE",
            {"grn_id": grn["grn_id"], "body": body},
            on_ok=ok,
            on_err=done.failed,
        )

    def _submit(self) -> None:
        grn = self.grn
        if grn is None or not confirm(
            self,
            "Chốt đếm",
            f"Chốt đếm {grn.get('grn_number')}?\n\nServer so số đếm với chứng từ: khớp thì chờ "
            "hoàn tất, lệch thì chuyển hồ sơ phê duyệt.",
        ):
            return

        def ok(res: Any, reply: Row) -> None:
            if res.get("outcome") == "PENDING_APPROVAL":
                text = f"Đã chốt: có lệch, chờ {vi_label(res.get('tier'))} duyệt"
            else:
                text = f"Đã chốt: {vi_label(res.get('status'), 'GRN')}"
            self._reload_grn(grn["grn_id"], text)

        self.call(
            "GRN_SUBMIT",
            {"grn_id": grn["grn_id"], "body": {"version_no": grn.get("version_no")}},
            on_ok=ok,
        )

    def _recount(self) -> None:
        grn = self.grn
        if grn is None:
            return
        lines = [ln for ln in grn.get("lines") or [] if ln.get("grn_line_id")]
        fields = []
        for i, ln in enumerate(lines):
            code, name = sku_text(self.skus, ln.get("sku_id"))
            fields.append(Field(f"qty_{i}", f"{code} · {name}: số đếm lại (hàng tốt)", kind="qty"))
            fields.append(
                Field(f"dmg_{i}", f"{code}: số hư", kind="qty", required=False, default="0")
            )

        def submit(values: Row, done: Any) -> None:
            body = {
                "version_no": grn.get("version_no"),
                "lines": [
                    {
                        "grn_line_id": ln["grn_line_id"],
                        "qty_actual": values[f"qty_{i}"],
                        "qty_damaged": values[f"dmg_{i}"] or "0",
                    }
                    for i, ln in enumerate(lines)
                ],
            }

            def ok(res: Any, reply: Row) -> None:
                done()
                self._reload_grn(grn["grn_id"], f"Đã đếm lại: {vi_label(res.get('status'), 'GRN')}")

            self.call(
                "GRN_RECOUNT", {"grn_id": grn["grn_id"], "body": body}, on_ok=ok, on_err=done.failed
            )

        ask(
            self,
            f"Đếm lại · {grn.get('grn_number')}",
            fields,
            submit,
            intro="Người đếm lại phải khác người đếm lần trước (server kiểm).",
            submit_text="Ghi kết quả đếm lại",
        )

    def _complete(self) -> None:
        grn = self.grn
        if grn is None or not confirm(
            self,
            "Hoàn tất nhập tồn",
            f"Hoàn tất {grn.get('grn_number')}?\n\nTồn kho tăng theo số đếm đã duyệt, hệ thống "
            "tạo pallet chờ cất và gửi GRN sang ERP.",
        ):
            return

        def ok(res: Any, reply: Row) -> None:
            n = len(res.get("pallets") or [])
            self._reload_grn(grn["grn_id"], f"Đã nhập tồn, tạo {n} pallet chờ cất")

        self.call(
            "GRN_COMPLETE",
            {"grn_id": grn["grn_id"], "body": {"version_no": grn.get("version_no")}},
            on_ok=ok,
        )

    # ================================================================== cất hàng
    def _build_putaway(self, master: ttk.Notebook) -> DocPanel:
        panel = DocPanel(
            master,
            key="pallet_id",
            list_columns=(
                Column("pallet_code", "Mã pallet", 230),
                Column("status", "Trạng thái", 140, fmt=label("PALLET")),
                Column("location_code", "Đang ở", 110, stretch=True),
            ),
            line_columns=(
                Column("location_code", "Vị trí gợi ý", 120),
                Column("barcode", "Mã vạch", 100),
                Column("zone_code", "Khu", 110),
                Column("status", "Trạng thái", 90, fmt=label("LOC")),
                Column("current_capacity_pct", "Đầy %", 60, "e", fmt=qty),
                Column(
                    "same_sku_consolidation",
                    "Gom cùng SKU",
                    100,
                    fmt=yes_no,
                    stretch=True,
                ),
            ),
            statuses=WAITING_PALLETS + ("STORED",),
            status_context="PALLET",
            on_select=self._open_pallet,
            on_filter=self._load_pallets,
            on_line_open=lambda _row: self._putaway(),
            lines_title="Vị trí gợi ý (ưu tiên gom cùng SKU, rồi vị trí trống)",
            empty_text="Không có pallet",
        )
        self.btn_putaway = (
            panel.add_action("Cất vào vị trí đã chọn", self._putaway, primary=True)
            if self.can("CAT-1", "X")
            else None
        )
        if panel.filter is not None:
            panel.filter.current(1)  # mặc định: pallet chờ cất
        self.pallet_panel = panel
        return panel

    def _load_pallets(self) -> None:
        assert self.pallet_panel is not None
        status = self.pallet_panel.status_filter()
        self.call("PALLET_LIST", {"status": status} if status else {}, on_ok=self._pallets_loaded)

    def _pallets_loaded(self, data: Any, reply: Row) -> None:
        assert self.pallet_panel is not None
        rows = []
        for p in data or []:
            loc = self.locations.get(str(p.get("current_location_id")), {})
            rows.append({**p, "location_code": loc.get("location_code") or "–"})
        self.pallet_panel.set_rows(rows)

    def _open_pallet(self, row: Row) -> None:
        assert self.pallet_panel is not None
        self.pallet = row
        status = str(row.get("status") or "")
        waiting = status in WAITING_PALLETS
        self.pallet_panel.show_detail(
            str(row.get("pallet_code") or ""),
            (
                "Chọn vị trí gợi ý rồi bấm Cất (nhân viên quét mã vạch vị trí để xác nhận)."
                if waiting
                else "Pallet đã cất xong."
            ),
            [],
            [
                ("Trạng thái", vi_label(status, "PALLET")),
                ("Đang ở", str(row.get("location_code") or "–")),
                ("Phiên bản", str(row.get("version_no"))),
            ],
        )
        self.pallet_panel.enable(self.btn_putaway, False)
        if waiting and self.has_perm("CAT-1"):
            self.call(
                "PUTAWAY_SUGGEST",
                {"body": {"pallet_id": row["pallet_id"]}},
                on_ok=self._suggested,
            )

    def _suggested(self, data: Any, reply: Row) -> None:
        assert self.pallet_panel is not None
        rows = list((data or {}).get("suggestions") or [])
        self.pallet_panel.lines.set_rows(rows)
        if rows:
            self.pallet_panel.lines.tree.selection_set("0")
        self.pallet_panel.enable(self.btn_putaway, bool(rows))

    def _putaway(self) -> None:
        assert self.pallet_panel is not None
        pallet = self.pallet
        suggestions = self.pallet_panel.lines.rows
        if pallet is None or not suggestions or self.btn_putaway is None:
            return
        chosen = self.pallet_panel.lines.selected() or suggestions[0]
        choices = [
            (str(s["location_id"]), f"{s.get('location_code')} · {s.get('zone_code') or ''}")
            for s in suggestions
        ]
        barcodes = {str(s["location_id"]): s.get("barcode") for s in suggestions}

        def submit(values: Row, done: Any) -> None:
            body = {
                "location_id": values["location_id"],
                "scanned_location_barcode": values["barcode"],
                "version_no": pallet.get("version_no"),
            }

            def ok(res: Any, reply: Row) -> None:
                done()
                loc = self.locations.get(str(res.get("current_location_id")), {})
                self.flash(
                    f"Đã cất {res.get('pallet_code')} vào {loc.get('location_code') or 'vị trí'}"
                )
                self.refresh()

            self.call(
                "PUTAWAY_CONFIRM",
                {"pallet_id": pallet["pallet_id"], "body": body},
                on_ok=ok,
                on_err=done.failed,
            )

        dialog = ask(
            self,
            f"Cất pallet {pallet.get('pallet_code')}",
            [
                Field(
                    "location_id",
                    "Vị trí",
                    kind="choice",
                    choices=choices,
                    default=str(chosen["location_id"]),
                ),
                Field(
                    "barcode",
                    "Mã vạch quét tại vị trí",
                    default=barcodes.get(str(chosen["location_id"])),
                    hint="Máy quét điền sẵn mã vạch; mã không khớp vị trí thì server từ chối.",
                ),
            ],
            submit,
            submit_text="Xác nhận cất",
        )
        box, entry = dialog.widgets["location_id"], dialog.widgets["barcode"]

        def rescan(_event: object) -> None:  # đổi vị trí thì máy quét điền mã vạch vị trí đó
            entry.delete(0, "end")
            entry.insert(0, str(barcodes.get(choices[box.current()][0]) or ""))

        box.bind("<<ComboboxSelected>>", rescan)


def damaged(row: Row) -> bool:
    return format_qty(row.get("qty_damaged")) not in ("", "0", "–")
