"""Menu theo vai trò: cùng luật quyền với client web (mỗi mục cần một trong các mã quyền)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class MenuItem:
    id: str
    title: str
    permissions: tuple[str, ...] = ()  # trống: mọi vai trò vận hành
    exclude_roles: tuple[str, ...] = field(default_factory=tuple)


MENU: tuple[MenuItem, ...] = (
    MenuItem("dashboard", "Tổng quan", ("QL-8.1", "BC-1")),
    MenuItem("inventory", "Tồn kho", ("QL-1.1",)),
    MenuItem("inbound", "Nhập kho", ("NH-1", "CAT-1")),
    MenuItem("outbound", "Xuất kho", ("SO-1", "DG-1")),
    MenuItem("tasks", "Nhiệm vụ", (), exclude_roles=("admin", "bgd")),
    MenuItem("cycle_count", "Kiểm kê", ("KK-1",)),
    MenuItem("approvals", "Phê duyệt", ("TK-3.2", "DY-1")),
    MenuItem("master_data", "Dữ liệu nguồn", ("AD-1",)),
    MenuItem("erp", "Tích hợp ERP", ("AD-1", "QL-2.1")),
)

# Trang mở đầu theo vai trò, giống client web
HOME_BY_ROLE = {
    "bgd": "dashboard",
    "admin": "master_data",
    "thukho": "approvals",
    "quanly": "dashboard",
    "nv-nhan": "inbound",
    "nv-cat": "inbound",
    "nv-soan": "outbound",
    "nv-dongoi": "outbound",
    "nv-kiemke": "cycle_count",
}


def permission_codes(user: dict[str, Any]) -> set[str]:
    codes: set[str] = set()
    for p in user.get("permissions") or []:
        if isinstance(p, dict):
            code = p.get("permission_code") or p.get("code")
            if code:
                codes.add(str(code))
        elif isinstance(p, str):
            codes.add(p)
    return codes


def permission_access(user: dict[str, Any]) -> dict[str, str]:
    """Mã quyền → kiểu truy cập (X thực hiện, G giao việc, V xem, D1/D2 tầng duyệt...)."""
    out: dict[str, str] = {}
    for p in user.get("permissions") or []:
        if isinstance(p, dict):
            code = p.get("permission_code") or p.get("code")
            if code:
                out[str(code)] = str(p.get("access_type") or "")
    return out


def visible_menu(user: dict[str, Any]) -> list[MenuItem]:
    role = str(user.get("role_code") or "")
    perms = permission_codes(user)
    return [
        item
        for item in MENU
        if role not in item.exclude_roles
        and (not item.permissions or any(p in perms for p in item.permissions))
    ]


def home_screen(user: dict[str, Any]) -> str | None:
    items = visible_menu(user)
    if not items:
        return None
    wanted = HOME_BY_ROLE.get(str(user.get("role_code") or ""))
    ids = [i.id for i in items]
    return wanted if wanted in ids else ids[0]
