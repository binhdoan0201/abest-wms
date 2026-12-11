"""Màn Phê duyệt chênh lệch đa cấp: D1 Thủ kho, D2 Quản lý, D3 Ban giám đốc.

Mở hồ sơ đang chờ ở đúng cấp của mình thì server khóa hồ sơ cho người đang xem (người khác không
quyết định chồng được). Bảng đối chiếu cho thấy số chứng từ / sổ sách, số đếm, số hư, lệch, giá
trị lệch. Quyết định:

    APPROVAL_APPROVE       duyệt (giá trị lệch lớn phải nhập lại mật khẩu)
    APPROVAL_REQUEST_INFO  yêu cầu đếm lại → phiếu nguồn mở lại cho người đếm khác
    APPROVAL_REJECT        từ chối, ghi lý do
    APPROVAL_ESCALATE      Thủ kho chuyển hồ sơ lên Quản lý
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from common.formatting import format_qty, format_vn_datetime, format_vnd, vi_label
from desktop.docpanel import DocPanel
from desktop.forms import Field, ask
from desktop.screens.base import Screen
from desktop.screens.lists import dt, label, qty
from desktop.widgets import Column

Row = dict[str, Any]
STATUSES = (
    "PENDING_D1",
    "PENDING_D2",
    "PENDING_D3",
    "NEED_INFO",
    "APPROVED",
    "REJECTED",
    "EXPIRED",
)
TIER_OF_ROLE = {"thukho": "D1_THUKHO", "quanly": "D2_QUANLY", "bgd": "D3_BGD"}
PENDING = ("PENDING_D1", "PENDING_D2", "PENDING_D3", "EXPIRED")


def _variance_tone(row: Row) -> str | None:
    text = format_qty(row.get("qty_variance"))
    if text in ("", "0", "–"):
        return None
    return "danger" if text.startswith("-") else "warn"


class ApprovalsScreen(Screen):
    title = "Phê duyệt chênh lệch"
    subtitle = "Hồ sơ lệch nhận hàng, kiểm kê, điều chỉnh tồn: duyệt đa cấp D1 / D2 / D3."

    def build(self) -> None:
        self.detail: Row | None = None
        self.my_tier = TIER_OF_ROLE.get(str(self.user.get("role_code") or ""))
        panel = DocPanel(
            self.body,
            key="approval_id",
            list_columns=(
                Column("object_type", "Loại", 120, fmt=label()),
                Column("object_ref", "Chứng từ", 150),
                Column("status", "Trạng thái", 110, fmt=label()),
                Column(
                    "discrepancy_value_amount",
                    "Giá trị lệch",
                    105,
                    "e",
                    fmt=lambda v, r: format_vnd(v),
                ),
                Column("sla_due_at", "Hạn", 100, fmt=dt, stretch=True),
            ),
            line_columns=(
                Column("sku_code", "SKU", 100),
                Column("place", "Vị trí / lô", 110),
                Column("qty_expected", "Chứng từ", 75, "e", fmt=qty),
                Column("qty_counted", "Đếm được", 75, "e", fmt=qty),
                Column("qty_damaged", "Hư", 50, "e", fmt=qty),
                Column("qty_variance", "Lệch", 60, "e", fmt=qty),
                Column("variance_amount", "Giá trị lệch", 100, "e", fmt=lambda v, r: format_vnd(v)),
                Column("reason", "Lý do", 150, stretch=True),
            ),
            statuses=STATUSES,
            on_select=self._open,
            on_filter=self.refresh,
            row_tone=lambda r: "danger" if r.get("status") == "EXPIRED" else None,
            line_tone=_variance_tone,
            lines_title="Bảng đối chiếu",
            empty_text="Không có hồ sơ chờ duyệt",
        )
        panel.pack(fill="both", expand=True)
        self.panel = panel
        can_decide = self.can("TK-3.2") or self.can("TK-4.4")
        self.btn_approve = (
            panel.add_action("Duyệt", self._approve, primary=True) if can_decide else None
        )
        self.btn_recount = (
            panel.add_action("Yêu cầu đếm lại", self._request_recount) if can_decide else None
        )
        self.btn_escalate = (
            panel.add_action("Chuyển lên Quản lý", self._escalate)
            if self.my_tier == "D1_THUKHO"
            else None
        )
        self.btn_reject = (
            panel.add_action("Từ chối", self._reject, danger=True) if can_decide else None
        )
        self.btn_unlock = panel.add_action("Nhả khóa", self._unlock)

    def refresh(self) -> None:
        params: Row = {"page_size": 100}
        if status := self.panel.status_filter():
            params["status"] = status
        self.call("APPROVAL_LIST", params, on_ok=self._loaded)

    def _loaded(self, data: Any, reply: Row) -> None:
        # hồ sơ đã bị thay bằng hồ sơ của lần đếm lại: chỉ là lịch sử, ẩn cho đỡ rối
        rows = [r for r in data or [] if r.get("status") != "SUPERSEDED"]
        self.panel.set_rows(rows)

    def _mine(self, row: Row) -> bool:
        """Hồ sơ đang chờ đúng cấp của người dùng."""
        return row.get("status") in PENDING and row.get("current_tier") == self.my_tier

    def _open(self, row: Row) -> None:
        self.call(
            "APPROVAL_GET",
            {"approval_id": row["approval_id"], "lock": self._mine(row)},
            on_ok=self._shown,
        )

    def _shown(self, detail: Any, reply: Row) -> None:
        if not isinstance(detail, dict):
            return
        self.detail = detail
        src = detail.get("source") or {}
        lines = []
        for ln in src.get("lines") or []:
            place = " · ".join(str(x) for x in (ln.get("location_code"), ln.get("lot_number")) if x)
            reason = ln.get("reason_description") or ln.get("reason_code") or ""
            lines.append({**ln, "place": place or "–", "reason": reason})
        me = str(self.user.get("user_id") or "")
        locked_by = str(detail.get("locked_by_viewer_id") or "")
        locked_by_other = bool(locked_by) and locked_by != me
        mine = self._mine(detail)
        hints = []
        if mine and not locked_by_other:
            hints.append("Hồ sơ đang chờ bạn quyết định; bạn đang giữ khóa xem.")
        elif locked_by_other:
            hints.append("Người khác đang xem và giữ khóa hồ sơ này.")
        elif detail.get("status") in PENDING:
            hints.append(f"Đang chờ {vi_label(detail.get('current_tier'))}.")
        for h in (detail.get("histories") or [])[-3:]:
            note = f": {h['recommendation_or_reason']}" if h.get("recommendation_or_reason") else ""
            hints.append(
                f"{format_vn_datetime(h.get('created_at'))} {vi_label(h.get('tier'))} "
                f"{vi_label(h.get('action'))}{note}"
            )
        doc = src.get("doc_number") or detail.get("object_ref") or ""
        self.panel.show_detail(
            f"{vi_label(detail.get('object_type'))} · {doc}",
            "\n".join(hints),
            lines,
            [
                ("Trạng thái", vi_label(detail.get("status"))),
                ("Cấp duyệt", vi_label(detail.get("current_tier"))),
                ("Giá trị lệch", format_vnd(detail.get("discrepancy_value_amount"))),
                ("Người đề xuất", str(src.get("proposer_name") or "–")),
                ("Chứng từ gốc", str(src.get("parent_doc_number") or "–")),
                ("Hạn xử lý", format_vn_datetime(detail.get("sla_due_at"))),
            ],
            tone="danger" if detail.get("status") == "EXPIRED" else None,
        )
        can_act = mine and not locked_by_other
        for btn in (self.btn_approve, self.btn_recount, self.btn_reject, self.btn_escalate):
            self.panel.enable(btn, can_act)
        self.panel.enable(self.btn_unlock, locked_by == me and bool(me))

    # ------------------------------------------------------------------ quyết định
    def _decide(
        self,
        cmd: str,
        title: str,
        fields: list[Field],
        body: Callable[[Row], Row],
        message: str,
        submit_text: str,
        intro: str = "",
    ) -> None:
        detail = self.detail
        if detail is None:
            return

        def submit(values: Row, done: Any) -> None:
            data = {"approval_id": detail["approval_id"], "body": body(values)}

            def ok(_res: Any, _reply: Row) -> None:
                done()
                self.flash(message)
                self.refresh()

            self.call(cmd, data, on_ok=ok, on_err=done.failed)

        doc = (detail.get("source") or {}).get("doc_number") or detail.get("object_ref")
        ask(self, f"{title} · {doc}", fields, submit, intro=intro, submit_text=submit_text)

    def _approve(self) -> None:
        version = self._version()
        self._decide(
            "APPROVAL_APPROVE",
            "Duyệt hồ sơ",
            [
                Field("note", "Ghi chú", kind="note", required=False),
                Field(
                    "password",
                    "Nhập lại mật khẩu của bạn",
                    kind="password",
                    required=False,
                    hint="Bắt buộc khi giá trị lệch từ ngưỡng xác thực lại (mặc định 10 triệu đ).",
                ),
            ],
            lambda v: {
                "version_no": version,
                "recommendation_or_reason": v["note"],
                **(
                    {"reauth_method": "PASSWORD", "reauth_password": v["password"]}
                    if v["password"]
                    else {}
                ),
            },
            "Đã duyệt hồ sơ",
            "Duyệt",
            intro="Duyệt thì phiếu nguồn được phép hoàn tất, chênh lệch được ghi vào tồn kho.",
        )

    def _request_recount(self) -> None:
        version = self._version()
        self._decide(
            "APPROVAL_REQUEST_INFO",
            "Yêu cầu đếm lại",
            [Field("note", "Nội dung yêu cầu", kind="note", default="Đếm lại toàn bộ")],
            lambda v: {
                "info_required_note": v["note"],
                "request_recount": True,
                "version_no": version,
            },
            "Đã gửi yêu cầu đếm lại",
            "Gửi yêu cầu",
            intro="Phiếu nguồn mở lại để đếm lại; người đếm lại phải khác người đếm trước.",
        )

    def _reject(self) -> None:
        version = self._version()
        self._decide(
            "APPROVAL_REJECT",
            "Từ chối hồ sơ",
            [Field("reason", "Lý do từ chối", kind="note")],
            lambda v: {"rejection_reason": v["reason"], "version_no": version},
            "Đã từ chối hồ sơ",
            "Từ chối",
        )

    def _escalate(self) -> None:
        version = self._version()
        self._decide(
            "APPROVAL_ESCALATE",
            "Chuyển lên Quản lý",
            [Field("note", "Đề xuất của Thủ kho", kind="note", required=False)],
            lambda v: {"recommendation_or_reason": v["note"], "version_no": version},
            "Đã chuyển hồ sơ lên Quản lý",
            "Chuyển",
        )

    def _unlock(self) -> None:
        detail = self.detail
        if detail is None:
            return

        def ok(_res: Any, _reply: Row) -> None:
            self.flash("Đã nhả khóa hồ sơ")
            self.call(
                "APPROVAL_GET",
                {"approval_id": detail["approval_id"], "lock": False},
                on_ok=self._shown,
            )

        self.call("APPROVAL_UNLOCK", {"approval_id": detail["approval_id"]}, on_ok=ok)

    def _version(self) -> Any:
        return (self.detail or {}).get("version_no")
