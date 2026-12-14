"""Màn danh sách chung: mỗi tab là một lệnh danh sách, có lọc trạng thái (Nhiệm vụ, Dữ liệu nguồn).

Dữ liệu nguồn (admin) có thêm tab Nhật ký hệ thống (lệnh ``AUDIT_LIST``: đăng nhập sai, khóa tài
khoản...) và nút Mở khóa ở tab Người dùng.

Các phân hệ có thao tác luồng chính (Nhập kho, Xuất kho, Kiểm kê, Phê duyệt) có màn riêng dựng
trên ``desktop/docpanel.py``: danh sách chứng từ, chi tiết, nút thao tác.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from tkinter import ttk
from typing import Any

from common.formatting import format_qty, format_vn_datetime, vi_label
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
    all_label: str = ALL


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
        self.bars: list[ttk.Frame] = []
        self.notebook = notebook = ttk.Notebook(self.body)
        notebook.pack(fill="both", expand=True)
        for spec in self.visible:
            page = ttk.Frame(notebook, style="Card.TFrame", padding=8)
            bar = ttk.Frame(page, style="Card.TFrame")
            bar.pack(fill="x", pady=(0, 6))
            box: ttk.Combobox | None = None
            if spec.statuses:
                values = [spec.all_label] + [
                    vi_label(s, spec.status_context) for s in spec.statuses
                ]
                box = ttk.Combobox(bar, state="readonly", values=values, width=32)
                box.set(spec.all_label)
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
            self.bars.append(bar)
        if not self.visible:
            ttk.Label(self.body, text="Vai trò này không có danh sách nào ở đây.").pack()

    def refresh(self) -> None:
        for i, spec in enumerate(self.visible):
            params = dict(spec.params)
            box = self.filters[i]
            if box is not None and box.current() > 0:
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


USERS_TAB = "Người dùng"
AUDIT_TAB = "Nhật ký hệ thống"
# Bộ lọc tab nhật ký: mã gửi cho server (nhiều mã cách nhau dấu phẩy) → nhãn ngữ cảnh AUDIT
AUDIT_FILTERS = (
    "LOGIN_FAILED,ACCOUNT_LOCKED",
    "LOGIN_FAILED",
    "ACCOUNT_LOCKED",
    "LOGIN",
    "USER_UPDATE",
    "USER_RESET_PASSWORD",
    "CHANGE_PASSWORD",
)


def _user_tone(r: dict[str, Any]) -> str | None:
    if r.get("status") != "ACTIVE":
        return "danger"
    return "warn" if r.get("failed_login_attempts") else None


def _values(r: dict[str, Any], key: str) -> dict[str, Any]:
    v = r.get(key)
    return v if isinstance(v, dict) else {}


def _audit_account(v: Any, r: dict[str, Any]) -> str:
    """Tài khoản bị tác động; đăng nhập sai bằng tên không tồn tại thì hiện tên đã gõ."""
    return str(v or _values(r, "new_values").get("username") or "–")


def _audit_actor(v: Any, r: dict[str, Any]) -> str:
    if v:
        return str(v)
    return "Hệ thống" if r.get("action_code") == "ACCOUNT_LOCKED" else "–"


def _audit_detail(v: Any, r: dict[str, Any]) -> str:
    new, old = _values(r, "new_values"), _values(r, "old_values")
    parts: list[str] = []
    if new.get("reason"):
        parts.append(vi_label(new["reason"], "LOGIN"))
    if new.get("failed_login_attempts") is not None:
        most = new.get("max_failed_login_attempts")
        parts.append(f"lần sai thứ {new['failed_login_attempts']}" + (f"/{most}" if most else ""))
    if old.get("status") and new.get("status") and old["status"] != new["status"]:
        parts.append(
            f"trạng thái {vi_label(old['status'], 'USER')} → {vi_label(new['status'], 'USER')}"
        )
    return "; ".join(parts) or str(r.get("entity_name") or "")


def _audit_tone(r: dict[str, Any]) -> str | None:
    return {"ACCOUNT_LOCKED": "danger", "LOGIN_FAILED": "warn"}.get(str(r.get("action_code")))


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
            USERS_TAB,
            "USER_LIST",
            (
                Column("username", "Tên đăng nhập", 140),
                Column("full_name", "Họ tên", 220, stretch=True),
                Column("role_name", "Vai trò", 160),
                Column("status", "Trạng thái", 120, fmt=label("USER")),
                Column("failed_login_attempts", "Sai mật khẩu", 100, "e"),
            ),
            params={"page_size": 100},
            tone_of=_user_tone,
        ),
        TabSpec(
            AUDIT_TAB,
            "AUDIT_LIST",
            (
                Column("created_at", "Thời điểm", 140, fmt=dt),
                Column("action_code", "Hành động", 190, fmt=label("AUDIT")),
                Column("target_username", "Tài khoản", 130, fmt=_audit_account),
                Column("actor_username", "Người thao tác", 120, fmt=_audit_actor),
                Column("ip_address", "IP", 110),
                Column("new_values", "Chi tiết", 320, fmt=_audit_detail, stretch=True),
            ),
            params={"page_size": 100},
            permissions=("AD-1",),
            statuses=AUDIT_FILTERS,
            status_context="AUDIT",
            status_param="action_code",
            tone_of=_audit_tone,
            all_label="Mọi hành động",
        ),
    )

    def build(self) -> None:
        super().build()
        self.unlock_btn: ttk.Button | None = None
        titles = [t.title for t in self.visible]
        if USERS_TAB in titles and self.has_perm("AD-1"):
            i = titles.index(USERS_TAB)
            self.users_table = self.tables[i]
            self.unlock_btn = ttk.Button(
                self.bars[i], text="Mở khóa tài khoản", command=self._unlock, state="disabled"
            )
            self.unlock_btn.pack(side="left")
            self.users_table.on_select = self._user_selected

    def refresh(self) -> None:
        if self.unlock_btn is not None:
            self.unlock_btn.configure(state="disabled")
        super().refresh()

    def _user_selected(self, row: dict[str, Any]) -> None:
        if self.unlock_btn is not None:
            locked = row.get("status") != "ACTIVE"
            self.unlock_btn.configure(state="normal" if locked else "disabled")

    def _unlock(self) -> None:
        row = self.users_table.selected()
        if row is None or row.get("status") == "ACTIVE":
            return
        name = str(row.get("username"))

        def done(_data: Any, _reply: dict[str, Any]) -> None:
            self.flash(f"Đã mở khóa {name}: đăng nhập lại được, đếm sai mật khẩu về 0")
            self.refresh()

        self.call(
            "USER_UPDATE", {"user_id": row["user_id"], "body": {"status": "ACTIVE"}}, on_ok=done
        )
