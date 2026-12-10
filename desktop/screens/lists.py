"""Màn danh sách chung cho các phân hệ: mỗi tab là một lệnh danh sách, có lọc trạng thái.

Đây là phần khung để xem dữ liệu qua socket. Phần thao tác (đếm, duyệt, soạn, đóng gói...)
của từng phân hệ gắn thêm bằng cách kế thừa màn tương ứng và thêm nút, form vào ``self.body``
hoặc ``self.actions`` (xem ``desktop/screens/base.py``).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from tkinter import ttk
from typing import Any

from common.formatting import format_qty, format_vn_date, format_vn_datetime, vi_label
from desktop.screens.base import Screen
from desktop.widgets import Column, DataTable

ALL = "Tất cả trạng thái"


@dataclass(frozen=True)
class TabSpec:
    title: str
    cmd: str
    columns: tuple[Column, ...]
    params: dict[str, Any] = field(default_factory=dict)
    permissions: tuple[str, ...] = ()  # trống: ai mở được màn hình là xem được tab
    roles: tuple[str, ...] = ()  # lệnh server kiểm theo vai trò thay vì mã quyền
    statuses: tuple[str, ...] = ()
    status_context: str | None = None
    status_param: str = "status"
    row_filter: Callable[[dict[str, Any]], bool] | None = None
    tone_of: Callable[[dict[str, Any]], str | None] | None = None


def label(context: str | None = None) -> Callable[[Any, dict[str, Any]], str]:
    return lambda v, r: vi_label(v, context)


def dt(v: Any, r: dict[str, Any]) -> str:
    return format_vn_datetime(v)


def qty(v: Any, r: dict[str, Any]) -> str:
    return format_qty(v)


def yes_no(v: Any, r: dict[str, Any]) -> str:
    return "Có" if v else "–"


class ListScreen(Screen):
    tabs: tuple[TabSpec, ...] = ()

    def build(self) -> None:
        self.visible = [
            t
            for t in self.tabs
            if (not t.permissions or self.has_perm(*t.permissions))
            and (not t.roles or self.has_role(*t.roles))
        ]
        self.tables: list[DataTable] = []
        self.filters: list[ttk.Combobox | None] = []
        self.counts: list[ttk.Label] = []
        notebook = ttk.Notebook(self.body)
        notebook.pack(fill="both", expand=True)
        for spec in self.visible:
            page = ttk.Frame(notebook, style="Card.TFrame", padding=8)
            bar = ttk.Frame(page, style="Card.TFrame")
            bar.pack(fill="x", pady=(0, 6))
            box: ttk.Combobox | None = None
            if spec.statuses:
                values = [ALL] + [vi_label(s, spec.status_context) for s in spec.statuses]
                box = ttk.Combobox(bar, state="readonly", values=values, width=28)
                box.set(ALL)
                box.pack(side="left")
                box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
            count = ttk.Label(bar, text="", style="CardMuted.TLabel")
            count.pack(side="right")
            table = DataTable(page, spec.columns, tone_of=spec.tone_of)
            table.pack(fill="both", expand=True)
            notebook.add(page, text=spec.title)
            self.tables.append(table)
            self.filters.append(box)
            self.counts.append(count)
        if not self.visible:
            ttk.Label(self.body, text="Vai trò này không có danh sách nào ở đây.").pack()

    def refresh(self) -> None:
        for i, spec in enumerate(self.visible):
            params = dict(spec.params)
            box = self.filters[i]
            if box is not None and box.get() != ALL:
                code = spec.statuses[box.current() - 1]
                params[spec.status_param] = code
            self.call(spec.cmd, params, on_ok=partial(self._loaded, i))

    def _loaded(self, i: int, data: Any, reply: dict[str, Any]) -> None:
        spec = self.visible[i]
        rows = [r for r in (data or []) if spec.row_filter is None or spec.row_filter(r)]
        self.tables[i].set_rows(rows)
        total = (reply.get("meta") or {}).get("total")
        self.counts[i].configure(
            text=f"{len(rows)} dòng" + (f" / tổng {total}" if total and total != len(rows) else "")
        )


class InboundScreen(ListScreen):
    title = "Nhập kho & cất hàng"
    subtitle = "Phiếu nhận hàng (đếm mù), đơn mua từ ERP, pallet chờ cất."
    tabs = (
        TabSpec(
            "Phiếu nhận hàng",
            "GRN_LIST",
            (
                Column("grn_number", "Số GRN", 190),
                Column("status", "Trạng thái", 170, fmt=label("GRN")),
                Column("has_discrepancy", "Có lệch", 80, fmt=yes_no),
                Column("recount_count", "Lần đếm lại", 120, "e"),
                Column("created_at", "Mở lúc", 140, fmt=dt),
                Column("closed_at", "Hoàn tất", 140, fmt=dt, stretch=True),
            ),
            params={"page_size": 100},
            permissions=("NH-1",),
            statuses=(
                "DRAFT",
                "COUNTING",
                "PENDING_D1",
                "PENDING_D2",
                "APPROVED",
                "REJECTED",
                "CLOSED",
            ),
            status_context="GRN",
            tone_of=lambda r: "warn" if r.get("has_discrepancy") else None,
        ),
        TabSpec(
            "Đơn mua (PO)",
            "PO_LIST",
            (
                Column("erp_po_number", "Số PO (ERP)", 200),
                Column("status", "Trạng thái", 170, fmt=label("PO")),
                Column(
                    "expected_date", "Ngày giao dự kiến", 140, fmt=lambda v, r: format_vn_date(v)
                ),
                Column("created_at", "Nhận từ ERP", 140, fmt=dt, stretch=True),
            ),
            params={"page_size": 100},
            permissions=("NH-1",),
        ),
        TabSpec(
            "Pallet",
            "PALLET_LIST",
            (
                Column("pallet_code", "Mã pallet", 260),
                Column("status", "Trạng thái", 160, fmt=label("PALLET"), stretch=True),
            ),
            roles=("thukho", "quanly", "nv-cat"),
            statuses=("STAGED", "PUTAWAY_IN_PROGRESS", "STORED", "QUARANTINE_HOLD", "DAMAGED_HOLD"),
        ),
    )


class OutboundScreen(ListScreen):
    title = "Xuất kho"
    subtitle = "Đơn xuất từ ERP: cấp phát FEFO/FIFO, soạn, đóng gói, phiếu xuất GI."
    tabs = (
        TabSpec(
            "Đơn xuất",
            "SO_LIST",
            (
                Column("erp_order_number", "Mã đơn ERP", 170),
                Column("order_type", "Loại", 60),
                Column("customer_name", "Khách hàng", 220, stretch=True),
                Column("status", "Trạng thái", 140, fmt=label("SO")),
                Column("is_urgent", "Khẩn", 60, fmt=yes_no),
                Column("cutoff_time", "Giờ cắt xe", 130, fmt=dt),
            ),
            params={"page_size": 100},
            permissions=("DG-1", "QL-2.1"),
            statuses=("NEW", "PICKING", "PICKED", "PACKING", "READY_TO_SHIP", "SHIPPED"),
            tone_of=lambda r: "danger" if r.get("is_urgent") else None,
        ),
        TabSpec(
            "Nhiệm vụ soạn hàng của tôi",
            "TASK_LIST",
            (
                Column("ref_doc_type", "Chứng từ", 150, fmt=label("DOC")),
                Column("priority", "Ưu tiên", 90, fmt=label()),
                Column("status", "Trạng thái", 130, fmt=label("TASK")),
                Column("sla_due_at", "Hạn", 130, fmt=dt),
                Column("progress_pct", "Tiến độ %", 90, "e", fmt=qty, stretch=True),
            ),
            params={"scope": "mine"},
            permissions=("SO-1",),
            row_filter=lambda r: r.get("task_type") == "PICKING",
        ),
    )


TASK_COLUMNS = (
    Column("task_type", "Nhiệm vụ", 120, fmt=label()),
    Column("stage", "Khâu", 120, fmt=label()),
    Column("ref_doc_type", "Chứng từ", 140, fmt=label("DOC")),
    Column("priority", "Ưu tiên", 90, fmt=label()),
    Column("status", "Trạng thái", 120, fmt=label("TASK")),
    Column("sla_due_at", "Hạn", 130, fmt=dt),
    Column("progress_pct", "Tiến độ %", 90, "e", fmt=qty, stretch=True),
)
TASK_STATUSES = ("UNASSIGNED", "ASSIGNED", "IN_PROGRESS", "REJECTED", "COMPLETED", "CANCELLED")


def _task_tone(r: dict[str, Any]) -> str | None:
    return {"URGENT": "danger", "HIGH": "warn"}.get(str(r.get("priority")))


class TasksScreen(ListScreen):
    title = "Điều phối nhiệm vụ kho"
    subtitle = "Nhiệm vụ của tôi và hàng đợi toàn kho."
    tabs = (
        TabSpec(
            "Của tôi",
            "TASK_LIST",
            TASK_COLUMNS,
            params={"scope": "mine"},
            statuses=TASK_STATUSES,
            status_context="TASK",
            tone_of=_task_tone,
        ),
        TabSpec(
            "Toàn kho",
            "TASK_LIST",
            TASK_COLUMNS,
            params={"scope": "all"},
            permissions=("TK-1.1", "QL-8.1"),
            statuses=TASK_STATUSES,
            status_context="TASK",
            tone_of=_task_tone,
        ),
    )


class CycleCountScreen(ListScreen):
    title = "Kiểm kê kho"
    subtitle = "Phiếu kiểm kê: khóa vị trí, đếm mù, duyệt lệch, đóng phiếu."
    tabs = (
        TabSpec(
            "Phiếu kiểm kê",
            "CC_LIST",
            (
                Column("sheet_number", "Số phiếu", 190),
                Column("status", "Trạng thái", 190, fmt=label("CC")),
                Column("created_at", "Tạo lúc", 140, fmt=dt),
                Column("closed_at", "Đóng lúc", 140, fmt=dt, stretch=True),
            ),
            params={"page_size": 100},
            statuses=("OPEN", "COUNTING", "PENDING_APPROVAL", "COMPLETED", "CLOSED"),
            status_context="CC",
        ),
    )


class ApprovalsScreen(ListScreen):
    title = "Hàng chờ phê duyệt chênh lệch"
    subtitle = "Hồ sơ duyệt đa cấp D1 (thủ kho) / D2 (quản lý)."
    tabs = (
        TabSpec(
            "Hồ sơ",
            "APPROVAL_LIST",
            (
                Column("object_type", "Loại", 170, fmt=label()),
                Column("object_ref", "Mã đối tượng", 190),
                Column("current_tier", "Cấp", 130, fmt=label()),
                Column("status", "Trạng thái", 150, fmt=label()),
                Column(
                    "discrepancy_value_amount",
                    "Giá trị lệch",
                    120,
                    "e",
                    fmt=lambda v, r: format_qty(v),
                ),
                Column("sla_due_at", "Hạn xử lý", 130, fmt=dt, stretch=True),
            ),
            params={"page_size": 100},
            statuses=("PENDING_D1", "PENDING_D2", "NEED_INFO", "APPROVED", "REJECTED", "EXPIRED"),
        ),
    )


class MasterDataScreen(ListScreen):
    title = "Dữ liệu nguồn"
    subtitle = "Danh mục kho, vị trí, SKU, đối tác và người dùng."
    tabs = (
        TabSpec(
            "SKU",
            "MD_LIST",
            (
                Column("sku_code", "Mã SKU", 130),
                Column("sku_name", "Tên", 280, stretch=True),
                Column("base_uom", "ĐVT", 60),
                Column("min_stock_level", "Tồn tối thiểu", 110, "e", fmt=qty),
                Column("is_active", "Đang dùng", 90, fmt=yes_no),
            ),
            params={"resource": "skus", "page_size": 100},
        ),
        TabSpec(
            "Vị trí",
            "MD_LIST",
            (
                Column("location_code", "Mã vị trí", 130),
                Column("barcode", "Mã vạch", 110),
                Column("status", "Trạng thái", 120, fmt=label()),
                Column("max_pallets", "Sức chứa (pallet)", 130, "e"),
                Column("is_active", "Đang dùng", 90, fmt=yes_no, stretch=True),
            ),
            params={"resource": "locations", "page_size": 100},
        ),
        TabSpec(
            "Nhà cung cấp",
            "MD_LIST",
            (
                Column("erp_supplier_code", "Mã", 130),
                Column("supplier_name", "Tên", 300, stretch=True),
                Column("is_active", "Đang dùng", 90, fmt=yes_no),
            ),
            params={"resource": "suppliers", "page_size": 100},
        ),
        TabSpec(
            "Khách hàng",
            "MD_LIST",
            (
                Column("erp_customer_code", "Mã", 130),
                Column("customer_name", "Tên", 300, stretch=True),
                Column("is_active", "Đang dùng", 90, fmt=yes_no),
            ),
            params={"resource": "customers", "page_size": 100},
        ),
        TabSpec(
            "Người dùng",
            "USER_LIST",
            (
                Column("username", "Tên đăng nhập", 140),
                Column("full_name", "Họ tên", 220, stretch=True),
                Column("role_name", "Vai trò", 160),
                Column("status", "Trạng thái", 110, fmt=label()),
            ),
            params={"page_size": 100},
        ),
    )
