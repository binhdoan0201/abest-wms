"""Màn Xuất kho: cấp phát FEFO/FIFO, giao phiên soạn, soạn từng dòng, đóng gói, phiếu xuất (GI).

Luồng chính (mỗi bước là một lệnh socket):

    thukho     SO_ALLOCATE (FEFO: lô hết hạn trước xuất trước) → PICK_CREATE (giao nv_soan)
    nv_soan    PICK_GET → PICK_CONFIRM_LINE từng dòng (hoặc PICK_EXCEPTION khi thiếu, hư, sai lô)
    nv_dongoi  PACKAGE_CREATE → GI_CREATE (TMS cấp vận đơn) → GI_CONFIRM (chữ ký tài xế)
"""

from __future__ import annotations

from tkinter import ttk
from typing import Any

from common.formatting import format_qty, format_qty_input, format_vn_datetime, vi_label
from desktop.docpanel import DocPanel
from desktop.forms import Field, ask
from desktop.screens.base import Screen
from desktop.screens.lists import dt, label, qty, yes_no
from desktop.widgets import Column

Row = dict[str, Any]
ORDER_STATUSES = (
    "NEW",
    "ON_HOLD",
    "PICKING",
    "PICKED",
    "PACKING",
    "WAITING_WAYBILL",
    "READY_TO_SHIP",
    "SHIPPED",
)
EXCEPTIONS = (
    ("EXCEPTION_SHORT", "Thiếu hàng tại vị trí"),
    ("EXCEPTION_DAMAGED", "Hàng hư hỏng"),
    ("EXCEPTION_WRONG_LOT", "Sai lô so với gợi ý"),
)
CLOSED_TASKS = ("COMPLETED", "CANCELLED", "REJECTED")


def _positive(value: Any) -> bool:
    return format_qty(value) not in ("", "0", "–")


class OutboundScreen(Screen):
    title = "Xuất kho"
    subtitle = "Đơn xuất từ ERP: cấp phát FEFO/FIFO, soạn hàng, đóng gói, phiếu xuất và vận đơn."

    def build(self) -> None:
        self.order: Row | None = None
        self.session: Row | None = None
        self.users: list[Row] = []
        notebook = ttk.Notebook(self.body)
        notebook.pack(fill="both", expand=True)
        self.order_panel: DocPanel | None = None
        self.pick_panel: DocPanel | None = None
        if self.has_perm("QL-2.1", "DG-1"):
            notebook.add(self._build_orders(notebook), text="Đơn xuất")
        if self.can("SO-1", "X"):
            notebook.add(self._build_picking(notebook), text="Soạn hàng của tôi")

    def refresh(self) -> None:
        if self.order_panel is not None:
            params: Row = {"page_size": 100}
            if status := self.order_panel.status_filter():
                params["status"] = status
            self.call("SO_LIST", params, on_ok=self._orders_loaded)
        if self.pick_panel is not None:
            self.call("TASK_LIST", {"scope": "mine"}, on_ok=self._tasks_loaded)

    # ================================================================== đơn xuất
    def _build_orders(self, master: ttk.Notebook) -> DocPanel:
        panel = DocPanel(
            master,
            key="order_id",
            list_columns=(
                Column("erp_order_number", "Mã đơn ERP", 150),
                Column("customer_name", "Khách hàng", 160, stretch=True),
                Column("status", "Trạng thái", 120, fmt=label("SO")),
                Column("is_urgent", "Khẩn", 50, fmt=yes_no),
                Column("cutoff_time", "Giờ cắt xe", 105, fmt=dt),
            ),
            line_columns=(
                Column("sku_code", "SKU", 105),
                Column("sku_name", "Tên hàng", 150, stretch=True),
                Column("base_uom", "ĐVT", 50),
                Column("qty_ordered", "Đặt", 50, "e", fmt=qty),
                Column("qty_allocated", "Cấp", 50, "e", fmt=qty),
                Column("qty_picked", "Soạn", 50, "e", fmt=qty),
                Column("qty_packed", "Gói", 50, "e", fmt=qty),
                Column("qty_shipped", "Xuất", 50, "e", fmt=qty),
            ),
            statuses=ORDER_STATUSES,
            status_context="SO",
            on_select=self._open_order,
            on_filter=self.refresh,
            row_tone=lambda r: "danger" if r.get("is_urgent") else None,
            lines_title="Dòng hàng",
            empty_text="Chưa có đơn xuất (ERP gửi đơn ở màn Tích hợp ERP)",
        )
        allocator = self.can("SO-1", "G")
        packer = self.can("DG-1", "X")
        self.btn_allocate = (
            panel.add_action("Cấp phát tồn", self._allocate, primary=True) if allocator else None
        )
        self.btn_pick = panel.add_action("Giao soạn hàng", self._create_pick) if allocator else None
        self.btn_pack = (
            panel.add_action("Đóng gói", self._package, primary=True) if packer else None
        )
        self.btn_gi = panel.add_action("Lập phiếu xuất", self._create_gi) if packer else None
        self.btn_ship = (
            panel.add_action("Xác nhận xuất", self._confirm_gi, primary=True) if packer else None
        )
        self.order_panel = panel
        if allocator:
            self.lookup("users", lambda rows: setattr(self, "users", rows))
        return panel

    def _orders_loaded(self, data: Any, reply: Row) -> None:
        assert self.order_panel is not None
        self.order_panel.set_rows(list(data or []), (reply.get("meta") or {}).get("total"))

    def _open_order(self, row: Row) -> None:
        self.call("SO_GET", {"order_id": row["order_id"]}, on_ok=self._order_shown)

    @staticmethod
    def _gi(order: Row) -> Row | None:
        for pkg in order.get("packages") or []:
            if pkg.get("gi_id"):
                return {"gi_id": pkg["gi_id"], "gi_number": pkg.get("gi_number")}
        return None

    def _order_shown(self, order: Any, reply: Row) -> None:
        assert self.order_panel is not None
        if not isinstance(order, dict):
            return
        self.order = order
        status = str(order.get("status") or "")
        lines = list(order.get("lines") or [])
        allocated = any(_positive(ln.get("qty_allocated")) for ln in lines)
        gi = self._gi(order)
        packages = order.get("packages") or []
        hint = {
            "NEW": (
                "Đã cấp phát: giao phiên soạn cho nhân viên soạn."
                if allocated
                else "Đơn mới: cấp phát tồn theo FEFO (lô hết hạn trước xuất trước)."
            ),
            "ON_HOLD": "Thiếu tồn khả dụng: đơn tạm dừng; nhập thêm hàng rồi cấp phát lại.",
            "PICKING": "Nhân viên soạn đang lấy hàng.",
            "PICKED": "Đã soạn đủ: đóng gói tại khu xuất.",
            "PACKING": "Đang đóng gói.",
            "WAITING_WAYBILL": "Chờ TMS cấp vận đơn (TMS lỗi thì gửi lại ở màn Tích hợp ERP).",
            "READY_TO_SHIP": (
                "Sẵn sàng xuất: lập phiếu xuất, tài xế ký nhận."
                if not gi
                else "Đã lập phiếu xuất: xác nhận khi tài xế ký nhận hàng."
            ),
            "SHIPPED": "Đã xuất kho; phiếu xuất vào hàng đợi gửi ERP.",
        }.get(status, "")
        self.order_panel.show_detail(
            str(order.get("erp_order_number") or ""),
            hint,
            lines,
            [
                ("Trạng thái", vi_label(status, "SO")),
                ("Khách hàng", str(order.get("customer_name") or "–")),
                ("Giờ cắt xe", format_vn_datetime(order.get("cutoff_time"))),
                ("Kiện", str(len(packages))),
                ("Phiếu xuất", str((gi or {}).get("gi_number") or "–")),
                ("Khẩn", "Có" if order.get("is_urgent") else "–"),
            ],
            tone="danger" if order.get("is_urgent") else None,
        )
        panel = self.order_panel
        # server chỉ tạo phiên soạn cho đơn NEW; đơn ON_HOLD (thiếu hàng) phải cấp phát lại
        panel.enable(self.btn_allocate, status == "ON_HOLD" or (status == "NEW" and not allocated))
        panel.enable(self.btn_pick, status == "NEW" and allocated)
        panel.enable(self.btn_pack, status in ("PICKED", "PACKING"))
        panel.enable(self.btn_gi, status in ("PACKING", "READY_TO_SHIP") and not gi)
        panel.enable(self.btn_ship, status in ("READY_TO_SHIP", "WAITING_WAYBILL") and bool(gi))

    def _after(self, order_id: Any, message: str, tone: str = "ok") -> None:
        self.flash(message, tone)
        if self.order_panel is not None:
            self.order_panel.current = {"order_id": order_id}
        self.refresh()

    # ------------------------------------------------------------------ thao tác đơn
    def _allocate(self) -> None:
        order = self.order
        if order is None:
            return

        def submit(values: Row, done: Any) -> None:
            body = {"strategy": values["strategy"], "version_no": order.get("version_no")}

            def ok(res: Any, reply: Row) -> None:
                done()
                n = len(res.get("allocations") or [])
                if res.get("has_shortage"):
                    self._after(order["order_id"], "Thiếu tồn: đơn tạm dừng chờ hàng", "warn")
                else:
                    self._after(
                        order["order_id"], f"Đã cấp phát {n} dòng tồn theo {values['strategy']}"
                    )

            self.call(
                "SO_ALLOCATE",
                {"order_id": order["order_id"], "body": body},
                on_ok=ok,
                on_err=done.failed,
            )

        ask(
            self,
            f"Cấp phát tồn · {order.get('erp_order_number')}",
            [
                Field(
                    "strategy",
                    "Nguyên tắc chọn lô",
                    kind="choice",
                    choices=(
                        ("FEFO", "FEFO: lô hết hạn trước xuất trước"),
                        ("FIFO", "FIFO: nhập trước xuất trước"),
                    ),
                    default="FEFO",
                )
            ],
            submit,
            intro="Server giữ tồn ở vị trí lưu trữ, bỏ lô đã hết hạn hoặc quá cận hạn.",
            submit_text="Cấp phát",
        )

    def _create_pick(self) -> None:
        order = self.order
        if order is None:
            return
        pickers = [
            (str(u["user_id"]), f"{u.get('full_name')} ({u.get('username')})")
            for u in self.users
            if str(u.get("role_code") or "").replace("_", "-") == "nv-soan"
            and u.get("is_active", True)
            and u.get("can_receive_tasks", True)
        ]

        def submit(values: Row, done: Any) -> None:
            body = {"order_ids": [order["order_id"]], "picker_user_id": values["picker"]}

            def ok(res: Any, reply: Row) -> None:
                done()
                n = len(res.get("lines") or [])
                self._after(order["order_id"], f"Đã tạo phiên soạn {n} dòng, giao nhân viên soạn")

            self.call("PICK_CREATE", {"body": body}, on_ok=ok, on_err=done.failed)

        ask(
            self,
            f"Giao soạn hàng · {order.get('erp_order_number')}",
            [
                Field(
                    "picker",
                    "Nhân viên soạn",
                    kind="choice",
                    choices=pickers,
                    required=False,
                    hint="Để trống: hệ thống tự giao theo hàng đợi nhiệm vụ.",
                )
            ],
            submit,
            submit_text="Tạo phiên soạn",
        )

    def _package(self) -> None:
        order = self.order
        if order is None:
            return

        def ready(boxes: list[Row]) -> None:
            choices = [
                (str(b["box_type_id"]), f"{b.get('box_code')} · {b.get('box_name') or ''}")
                for b in boxes
                if b.get("box_type_id")
            ]

            def submit(values: Row, done: Any) -> None:
                body: Row = {"weight_kg": values["weight_kg"]}
                if values["box_type_id"]:
                    body["box_type_id"] = values["box_type_id"]

                def ok(res: Any, reply: Row) -> None:
                    done()
                    self._after(
                        order["order_id"],
                        f"Đã đóng kiện {res.get('package_barcode')}: "
                        f"{vi_label(res.get('order_status'), 'SO')}",
                    )

                self.call(
                    "PACKAGE_CREATE",
                    {"order_id": order["order_id"], "body": body},
                    on_ok=ok,
                    on_err=done.failed,
                )

            ask(
                self,
                f"Đóng gói · {order.get('erp_order_number')}",
                [
                    Field(
                        "box_type_id", "Loại thùng", kind="choice", choices=choices, required=False
                    ),
                    Field(
                        "weight_kg", "Khối lượng kiện (kg)", kind="qty", default="1", positive=True
                    ),
                ],
                submit,
                intro="Kiện gồm toàn bộ hàng đã soạn của đơn; in nhãn mã vạch kiện sau khi tạo.",
                submit_text="Tạo kiện",
            )

        self.lookup("box-types", ready)

    def _create_gi(self) -> None:
        order = self.order
        if order is None:
            return

        def ready(vehicles: list[Row]) -> None:
            choices = [
                (str(v["vehicle_id"]), f"{v.get('license_plate')} · {v.get('driver_name') or ''}")
                for v in vehicles
                if v.get("vehicle_id")
            ]

            def submit(values: Row, done: Any) -> None:
                body: Row = {"order_id": order["order_id"]}
                if values["vehicle_id"]:
                    body["vehicle_id"] = values["vehicle_id"]

                def ok(res: Any, reply: Row) -> None:
                    done()
                    waybill = res.get("tms_waybill_code") or "chờ TMS cấp"
                    self._after(
                        order["order_id"], f"Đã lập {res.get('gi_number')}, vận đơn {waybill}"
                    )

                self.call("GI_CREATE", {"body": body}, on_ok=ok, on_err=done.failed)

            ask(
                self,
                f"Lập phiếu xuất · {order.get('erp_order_number')}",
                [
                    Field(
                        "vehicle_id", "Xe giao hàng", kind="choice", choices=choices, required=False
                    )
                ],
                submit,
                intro="Server gọi TMS xin mã vận đơn cho phiếu xuất.",
                submit_text="Lập phiếu xuất",
            )

        self.lookup("vehicles", ready)

    def _confirm_gi(self) -> None:
        order = self.order
        gi = self._gi(order or {})
        if order is None or gi is None:
            return

        def submit(values: Row, done: Any) -> None:
            def ok(res: Any, reply: Row) -> None:
                done()
                self._after(
                    order["order_id"],
                    f"Đã xuất kho {res.get('gi_number')}: "
                    f"{vi_label(res.get('order_status'), 'SO')}",
                )

            self.call(
                "GI_CONFIRM",
                {"gi_id": gi["gi_id"], "body": {"driver_signature_data": values["driver"]}},
                on_ok=ok,
                on_err=done.failed,
            )

        ask(
            self,
            f"Xác nhận xuất · {gi.get('gi_number')}",
            [Field("driver", "Họ tên tài xế ký nhận")],
            submit,
            intro="Tồn kho trừ khi xác nhận; phiếu xuất vào hàng đợi gửi ERP.",
            submit_text="Xác nhận xuất kho",
        )

    # ================================================================== soạn hàng
    def _build_picking(self, master: ttk.Notebook) -> DocPanel:
        panel = DocPanel(
            master,
            key="ref_doc_id",
            list_columns=(
                Column("session_code", "Phiên soạn", 110),
                Column("status", "Nhiệm vụ", 110, fmt=label("TASK")),
                Column("priority", "Ưu tiên", 80, fmt=label()),
                Column("sla_due_at", "Hạn", 100, fmt=dt),
                Column("progress_pct", "Tiến độ %", 80, "e", fmt=qty, stretch=True),
            ),
            line_columns=(
                Column("source_location_code", "Lấy tại", 100),
                Column("sku_code", "SKU", 105),
                Column("sku_name", "Tên hàng", 160, stretch=True),
                Column("erp_order_number", "Đơn", 110),
                Column("qty_to_pick", "Cần soạn", 70, "e", fmt=qty),
                Column("qty_picked", "Soạn", 50, "e", fmt=qty),
                Column("status", "Trạng thái", 100, fmt=label("PICK")),
            ),
            on_select=self._open_session,
            on_line_open=lambda _row: self._confirm_line(),
            line_tone=lambda r: (
                "ok"
                if r.get("status") == "PICKED"
                else ("danger" if str(r.get("status", "")).startswith("EXCEPTION") else None)
            ),
            lines_title="Dòng cần soạn (chọn dòng rồi xác nhận; nhấp đúp để xác nhận nhanh)",
            empty_text="Chưa có phiên soạn được giao",
        )
        self.btn_confirm = panel.add_action("Xác nhận soạn dòng", self._confirm_line, primary=True)
        self.btn_exception = panel.add_action("Báo ngoại lệ", self._exception, danger=True)
        self.pick_panel = panel
        return panel

    def _tasks_loaded(self, data: Any, reply: Row) -> None:
        assert self.pick_panel is not None
        rows = [
            {**t, "session_code": str(t.get("ref_doc_id") or "")[:8].upper()}
            for t in data or []
            if t.get("task_type") == "PICKING"
            and t.get("ref_doc_type") == "PICK_SESSION"
            and t.get("status") not in CLOSED_TASKS
        ]
        self.pick_panel.set_rows(rows)

    def _open_session(self, row: Row) -> None:
        self.call("PICK_GET", {"pick_session_id": row["ref_doc_id"]}, on_ok=self._session_shown)

    def _session_shown(self, session: Any, reply: Row) -> None:
        assert self.pick_panel is not None
        if not isinstance(session, dict):
            return
        self.session = session
        lines = list(session.get("lines") or [])
        pending = [ln for ln in lines if ln.get("status") in ("PENDING", "IN_PROGRESS")]
        orders = sorted(
            {str(ln.get("erp_order_number")) for ln in lines if ln.get("erp_order_number")}
        )
        self.pick_panel.show_detail(
            f"Phiên soạn {str(session.get('pick_session_id'))[:8].upper()}",
            (
                f"Còn {len(pending)}/{len(lines)} dòng chờ soạn."
                if pending
                else "Đã soạn xong: đơn chuyển sang đóng gói."
            ),
            lines,
            [
                ("Trạng thái", vi_label(session.get("status"), "PICK")),
                ("Người soạn", str(session.get("picker_name") or "–")),
                ("Đơn", ", ".join(orders) or "–"),
            ],
        )
        if pending:
            index = lines.index(pending[0])
            self.pick_panel.lines.tree.selection_set(str(index))
        self.pick_panel.enable(self.btn_confirm, bool(pending))
        self.pick_panel.enable(self.btn_exception, bool(pending))

    def _pending_line(self) -> Row | None:
        assert self.pick_panel is not None
        line = self.pick_panel.lines.selected()
        if line is None or line.get("status") not in ("PENDING", "IN_PROGRESS"):
            self.flash("Chọn một dòng đang chờ soạn", "warn")
            return None
        return line

    def _line_done(self, done: Any, message: str) -> Any:
        session = self.session or {}

        def ok(res: Any, reply: Row) -> None:
            done()
            self.flash(message)
            self.call(
                "PICK_GET",
                {"pick_session_id": session.get("pick_session_id")},
                on_ok=self._session_shown,
            )
            self.call("TASK_LIST", {"scope": "mine"}, on_ok=self._tasks_loaded)

        return ok

    def _confirm_line(self) -> None:
        session, line = self.session, self._pending_line()
        if session is None or line is None:
            return

        def submit(values: Row, done: Any) -> None:
            body: Row = {"qty_picked": values["qty"]}
            if values["tote"]:
                body["target_tote_barcode"] = values["tote"]
            self.call(
                "PICK_CONFIRM_LINE",
                {
                    "pick_session_id": session["pick_session_id"],
                    "pick_line_id": line["pick_line_id"],
                    "body": body,
                },
                on_ok=self._line_done(done, f"Đã soạn {line.get('sku_code')}"),
                on_err=done.failed,
            )

        ask(
            self,
            f"Soạn {line.get('sku_code')} tại {line.get('source_location_code')}",
            [
                Field(
                    "qty",
                    "Số lượng đã lấy",
                    kind="qty",
                    default=format_qty_input(line.get("qty_to_pick")),
                ),
                Field("tote", "Mã thùng chứa (tote)", required=False),
            ],
            submit,
            intro=f"Cần soạn {format_qty(line.get('qty_to_pick'))} · {line.get('sku_name') or ''}",
            submit_text="Xác nhận",
        )

    def _exception(self) -> None:
        session, line = self.session, self._pending_line()
        if session is None or line is None:
            return

        def submit(values: Row, done: Any) -> None:
            body = {
                "exception_type": values["type"],
                "exception_reason": values["reason"],
                "qty_actual": values["qty"] or "0",
            }
            self.call(
                "PICK_EXCEPTION",
                {
                    "pick_session_id": session["pick_session_id"],
                    "pick_line_id": line["pick_line_id"],
                    "body": body,
                },
                on_ok=self._line_done(done, f"Đã báo ngoại lệ {line.get('sku_code')}"),
                on_err=done.failed,
            )

        ask(
            self,
            f"Báo ngoại lệ · {line.get('sku_code')}",
            [
                Field("type", "Loại ngoại lệ", kind="choice", choices=EXCEPTIONS),
                Field("reason", "Mô tả", kind="note"),
                Field("qty", "Số lượng thực lấy được", kind="qty", required=False, default="0"),
            ],
            submit,
            submit_text="Gửi ngoại lệ",
        )
