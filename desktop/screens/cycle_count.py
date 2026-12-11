"""Màn Kiểm kê: tạo phiếu (khóa vị trí), đếm mù từng dòng, đếm lại, đóng phiếu.

Luồng chính (mỗi bước là một lệnh socket):

    thukho     CC_CREATE (chọn vị trí → khóa vị trí, chụp số sổ sách)
    nv_kiemke  CC_GET (không thấy số sổ sách) → CC_COUNT_LINE từng dòng
               lệch vượt ngưỡng → hồ sơ duyệt ở màn Phê duyệt; yêu cầu đếm lại → CC_RECOUNT_LINE
    thukho     CC_CLOSE → ghi điều chỉnh tồn đã duyệt, mở khóa vị trí
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from common.formatting import format_qty, format_vn_datetime, format_vnd, vi_label
from desktop.docpanel import DocPanel
from desktop.forms import Field, ask, confirm
from desktop.screens.base import Screen
from desktop.screens.inbound import by_id, sku_text
from desktop.screens.lists import dt, label, qty
from desktop.widgets import Column

Row = dict[str, Any]
STATUSES = ("OPEN", "COUNTING", "PENDING_APPROVAL", "COMPLETED", "CLOSED")
COUNT_TYPES = (
    ("PERIODIC", "Định kỳ"),
    ("RANDOM", "Ngẫu nhiên"),
    ("FULL", "Toàn bộ"),
)
DUE_HOURS = (("4", "Trong 4 giờ"), ("8", "Trong ca (8 giờ)"), ("24", "Trong 24 giờ"))


def _variance_tone(row: Row) -> str | None:
    text = format_qty(row.get("variance_qty"))
    if text in ("", "0", "–"):
        return None
    return "danger" if text.startswith("-") else "warn"


class CycleCountScreen(Screen):
    title = "Kiểm kê kho"
    subtitle = "Phiếu kiểm kê khóa vị trí, đếm mù, duyệt lệch đa cấp, ghi điều chỉnh tồn."

    def build(self) -> None:
        self.sheet: Row | None = None
        self.skus: dict[str, Row] = {}
        self.locations: dict[str, Row] = {}
        panel = DocPanel(
            self.body,
            key="count_sheet_id",
            list_columns=(
                Column("sheet_number", "Số phiếu", 175),
                Column("count_type", "Loại", 80, fmt=lambda v, r: dict(COUNT_TYPES).get(v, v)),
                Column("status", "Trạng thái", 130, fmt=label("CC")),
                Column("due_at", "Hạn đếm", 105, fmt=dt, stretch=True),
            ),
            line_columns=(
                Column("location_code", "Vị trí", 95),
                Column("sku_code", "SKU", 105),
                Column("sku_name", "Tên hàng", 150, stretch=True),
                Column("system_qty_snapshot", "Sổ sách", 65, "e", fmt=qty),
                Column("final_counted_qty", "Đếm được", 70, "e", fmt=qty),
                Column("variance_qty", "Lệch", 55, "e", fmt=qty),
                Column("variance_amount", "Giá trị lệch", 95, "e", fmt=lambda v, r: format_vnd(v)),
                Column("recount_count", "Đếm lại", 60, "e"),
                Column("status", "Trạng thái", 110, fmt=label()),
            ),
            statuses=STATUSES,
            status_context="CC",
            on_select=self._open,
            on_filter=self.refresh,
            on_line_open=self._line_opened,
            line_tone=_variance_tone,
            lines_title="Dòng kiểm kê (chọn dòng rồi ghi số đếm; nhấp đúp để ghi nhanh)",
            empty_text="Chưa có phiếu kiểm kê",
        )
        panel.pack(fill="both", expand=True)
        self.panel = panel
        supervisor = self.can("TK-1.1", "G")
        counter = self.can("KK-1", "X")
        if supervisor:
            panel.add_list_button("Tạo phiếu kiểm kê", self._create)
        self.btn_count = (
            panel.add_action("Ghi số đếm", self._count, primary=True) if counter else None
        )
        self.btn_recount = panel.add_action("Đếm lại", self._recount) if counter else None
        self.btn_close = (
            panel.add_action("Đóng phiếu", self._close, danger=True) if supervisor else None
        )

    def refresh(self) -> None:
        self.lookup("skus", lambda rows: self.skus.update(by_id(rows, "sku_id")))
        self.lookup("locations", lambda rows: self.locations.update(by_id(rows, "location_id")))
        params: Row = {"page_size": 100}
        if status := self.panel.status_filter():
            params["status"] = status
        self.call("CC_LIST", params, on_ok=self._loaded)

    def _loaded(self, data: Any, reply: Row) -> None:
        self.panel.set_rows(list(data or []), (reply.get("meta") or {}).get("total"))

    def _open(self, row: Row) -> None:
        self.call("CC_GET", {"count_sheet_id": row["count_sheet_id"]}, on_ok=self._shown)

    def _shown(self, sheet: Any, reply: Row) -> None:
        if not isinstance(sheet, dict):
            return
        self.sheet = sheet
        lines = []
        for ln in sheet.get("lines") or []:
            code, name = sku_text(self.skus, ln.get("sku_id"))
            loc = self.locations.get(str(ln.get("location_id")), {})
            lines.append(
                {
                    **ln,
                    "sku_code": code,
                    "sku_name": name,
                    "location_code": loc.get("location_code") or "–",
                    "status": ln.get("approval_status") or ln.get("status"),
                }
            )
        status = str(sheet.get("status") or "")
        pending = [ln for ln in lines if ln.get("final_counted_qty") is None]
        recount = [ln for ln in lines if ln.get("can_recount")]
        blind = all(ln.get("system_qty_snapshot") is None for ln in lines)
        hint = (
            "Đếm mù: số sổ sách được ẩn với người đếm."
            if blind and lines
            else "Lệch vượt ngưỡng tạo hồ sơ duyệt; đóng phiếu để ghi điều chỉnh đã duyệt."
        )
        if recount:
            hint = "Có dòng được yêu cầu đếm lại: người đếm lại phải khác người đếm trước."
        if status == "CLOSED":
            hint = "Phiếu đã đóng: chênh lệch đã duyệt đã ghi vào tồn, vị trí đã mở khóa."
        self.panel.show_detail(
            str(sheet.get("sheet_number") or ""),
            hint,
            lines,
            [
                ("Trạng thái", vi_label(status, "CC")),
                ("Loại", dict(COUNT_TYPES).get(str(sheet.get("count_type")), "–")),
                ("Hạn đếm", format_vn_datetime(sheet.get("due_at"))),
                ("Số dòng", str(len(lines))),
                ("Chưa đếm", str(len(pending))),
                ("Chờ đếm lại", str(len(recount))),
            ],
        )
        if pending:
            self.panel.lines.tree.selection_set(str(lines.index(pending[0])))
        open_sheet = status != "CLOSED"
        self.panel.enable(self.btn_count, open_sheet and bool(pending))
        self.panel.enable(self.btn_recount, open_sheet and bool(recount))
        self.panel.enable(self.btn_close, open_sheet)

    def _after(self, message: str) -> None:
        self.flash(message)
        self.refresh()

    # ------------------------------------------------------------------ thao tác
    def _create(self) -> None:
        def ready(rows: list[Row]) -> None:
            choices = [
                (
                    str(r["location_id"]),
                    f"{r.get('location_code')} · {vi_label(r.get('status'), 'LOC')}",
                )
                for r in sorted(rows, key=lambda r: str(r.get("location_code")))
                if r.get("is_active", True) and r.get("status") != "LOCKED"
            ]

            def submit(values: Row, done: Any) -> None:
                due = datetime.now(timezone.utc) + timedelta(hours=int(values["due"]))
                body = {
                    "count_type": values["count_type"],
                    "due_at": due.isoformat(),
                    "location_ids": values["locations"],
                }

                def ok(res: Any, reply: Row) -> None:
                    done()
                    self.panel.current = {"count_sheet_id": res.get("count_sheet_id")}
                    n = len(res.get("lines") or [])
                    self._after(f"Đã tạo {res.get('sheet_number')} ({n} dòng), vị trí đã khóa")

                self.call("CC_CREATE", {"body": body}, on_ok=ok, on_err=done.failed)

            ask(
                self,
                "Tạo phiếu kiểm kê",
                [
                    Field(
                        "count_type",
                        "Loại kiểm kê",
                        kind="choice",
                        choices=COUNT_TYPES,
                        default="PERIODIC",
                    ),
                    Field(
                        "locations", "Vị trí cần kiểm (chọn nhiều)", kind="multi", choices=choices
                    ),
                    Field("due", "Hạn đếm", kind="choice", choices=DUE_HOURS, default="8"),
                ],
                submit,
                intro="Vị trí được khóa: không nhập, xuất, cất hàng cho tới khi đóng phiếu.",
                submit_text="Tạo phiếu",
            )

        self.lookup("locations", ready)

    def _selected_line(self, want_recount: bool) -> Row | None:
        line = self.panel.lines.selected()
        if line is None:
            self.flash("Chọn một dòng kiểm kê", "warn")
            return None
        if want_recount and not line.get("can_recount"):
            self.flash("Dòng này không được yêu cầu đếm lại", "warn")
            return None
        if not want_recount and line.get("final_counted_qty") is not None:
            self.flash("Dòng đã đếm; chỉ đếm lại khi được yêu cầu", "warn")
            return None
        return line

    def _line_opened(self, line: Row) -> None:
        if line.get("can_recount") and self.btn_recount is not None:
            self._recount()
        elif line.get("final_counted_qty") is None and self.btn_count is not None:
            self._count()

    def _send(self, cmd: str, line: Row, values: Row, done: Any, message: str) -> None:
        sheet = self.sheet or {}
        body: Row = {"blind_counted_qty": values["qty"]}
        if values.get("override"):
            body["same_counter_override_reason"] = values["override"]

        def ok(res: Any, reply: Row) -> None:
            done()
            status = res.get("status")
            note = (
                f": {vi_label(status)}" if status and status not in ("COUNTED", "MATCHED") else ""
            )
            self._after(f"{message} {line.get('location_code')} · {line.get('sku_code')}{note}")

        self.call(
            cmd,
            {
                "count_sheet_id": sheet.get("count_sheet_id"),
                "line_id": line["count_line_id"],
                "body": body,
            },
            on_ok=ok,
            on_err=done.failed,
        )

    def _count(self) -> None:
        line = self._selected_line(want_recount=False)
        if line is None:
            return
        ask(
            self,
            f"Đếm {line.get('location_code')} · {line.get('sku_code')}",
            [Field("qty", "Số lượng đếm thực tế", kind="qty")],
            lambda values, done: self._send("CC_COUNT_LINE", line, values, done, "Đã ghi số đếm"),
            intro=f"{line.get('sku_name') or ''}. Đếm mù: không có số sổ sách để đối chiếu.",
            submit_text="Ghi số đếm",
        )

    def _recount(self) -> None:
        line = self._selected_line(want_recount=True)
        if line is None:
            return
        ask(
            self,
            f"Đếm lại {line.get('location_code')} · {line.get('sku_code')}",
            [
                Field("qty", "Số lượng đếm lại", kind="qty"),
                Field(
                    "override",
                    "Lý do nếu chính bạn đếm lại",
                    required=False,
                    hint="Mặc định người đếm lại phải khác người đếm trước.",
                ),
            ],
            lambda values, done: self._send("CC_RECOUNT_LINE", line, values, done, "Đã đếm lại"),
            intro="Đếm lại từ đầu, không xem số lần trước (đếm mù).",
            submit_text="Ghi kết quả đếm lại",
        )

    def _close(self) -> None:
        sheet = self.sheet
        if sheet is None or not confirm(
            self,
            "Đóng phiếu kiểm kê",
            f"Đóng {sheet.get('sheet_number')}?\n\nChênh lệch đã duyệt được ghi vào tồn kho, "
            "vị trí được mở khóa. Dòng chưa duyệt giữ nguyên tồn.",
        ):
            return
        self.call(
            "CC_CLOSE",
            {"count_sheet_id": sheet["count_sheet_id"]},
            on_ok=lambda res, reply: self._after(f"Đã đóng {res.get('sheet_number')}"),
        )
