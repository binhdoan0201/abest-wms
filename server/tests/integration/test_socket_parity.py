"""Socket server và bản web trả cùng kết quả cho mọi lệnh đọc, với mọi vai trò.

Socket server gọi thẳng tầng nghiệp vụ (không qua FastAPI). Test này gửi cùng một yêu cầu qua cả
hai đường và so mã trạng thái, mã lỗi, dữ liệu, phân trang: lệch ở đâu là sót luật ở đó (quyền,
kho, tham số mặc định, cách đổi kiểu dữ liệu).
"""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from netproto.client import SocketClient
from server.app.main import app
from server.tests.socket_support import running_socket_server

PASSWORD = "Demo@123456"
ROLES = (
    "bgd",
    "quanly",
    "thukho",
    "nv_nhan",
    "nv_cat",
    "nv_soan",
    "nv_dongoi",
    "nv_kiemke",
    "admin",
)

# (lệnh socket, đường dẫn bản web, tham số)
READS: list[tuple[str, str, dict[str, Any]]] = [
    ("ME", "/auth/me", {}),
    ("PO_LIST", "/purchase-orders", {}),
    ("PO_LIST", "/purchase-orders", {"page": 1, "page_size": 2, "sort": "po_no"}),
    ("PO_GET", "/purchase-orders/{po_id}", {}),
    ("ASN_LIST", "/asns", {}),
    ("GRN_LIST", "/grns", {}),
    ("GRN_GET", "/grns/{grn_id}", {}),
    ("SO_LIST", "/outbound-orders", {}),
    ("SO_LIST", "/outbound-orders", {"page_size": 500}),
    ("SO_GET", "/outbound-orders/{order_id}", {}),
    ("CC_LIST", "/cycle-counts", {}),
    ("CC_GET", "/cycle-counts/{count_sheet_id}", {}),
    ("APPROVAL_LIST", "/approvals", {}),
    ("APPROVAL_LIST", "/approvals", {"page": 0}),
    ("APPROVAL_GET", "/approvals/{approval_id}", {"lock": False}),
    ("TASK_LIST", "/tasks", {}),
    ("TASK_LIST", "/tasks", {"scope": "mine"}),
    ("TASK_GET", "/tasks/{task_id}", {}),
    ("INV_BALANCES", "/inventory/balances", {}),
    ("INV_TRANSACTIONS", "/inventory/transactions", {"limit": 5}),
    ("INV_TRANSACTIONS", "/inventory/transactions", {"limit": 101}),
    ("LOT_LIST", "/lots", {}),
    ("PALLET_LIST", "/pallets", {}),
    ("PALLET_GET", "/pallets/{pallet_id}", {}),
    ("LOCATION_STOCK", "/locations/{location_id}/stock", {}),
    ("DASH_TASKS", "/dashboard/tasks", {}),
    ("DASH_INVENTORY", "/dashboard/inventory", {"near_expiry_days": 60}),
    ("DASH_INVENTORY", "/dashboard/inventory", {"near_expiry_days": 0}),
    ("DASH_ORDERS", "/dashboard/orders", {}),
    ("SYNC_LOG_LIST", "/integrations/sync-logs", {}),
    ("WAREHOUSE_CONFIG_GET", "/warehouses/{warehouse_id}/config", {}),
    ("USER_LIST", "/users", {}),
    ("USER_GET", "/users/{user_id}", {}),
    ("ROLE_LIST", "/roles", {}),
    ("ROLE_GET", "/roles/{item_id}", {"item_id": "thukho"}),
    ("MD_LIST", "/skus", {"resource": "skus"}),
    ("MD_LIST", "/locations", {"resource": "locations", "page_size": 5}),
    ("MD_GET", "/skus/{item_id}", {"resource": "skus"}),
    ("MD_GET", "/suppliers/{item_id}", {"resource": "suppliers", "item_id": "khong-co"}),
]

# Lấy mã bản ghi mẫu từ danh sách (đăng nhập quản lý): tham số -> (lệnh, tham số lệnh, khóa)
ID_SOURCES = {
    "po_id": ("PO_LIST", {}, "po_id"),
    "grn_id": ("GRN_LIST", {}, "grn_id"),
    "order_id": ("SO_LIST", {}, "order_id"),
    "count_sheet_id": ("CC_LIST", {}, "count_sheet_id"),
    "approval_id": ("APPROVAL_LIST", {}, "approval_id"),
    "task_id": ("TASK_LIST", {}, "task_id"),
    "location_id": ("INV_BALANCES", {}, "location_id"),
    "user_id": ("USER_LIST", {}, "user_id"),
    "item_id": ("MD_LIST", {"resource": "skus"}, "sku_id"),
}


@pytest.fixture(scope="module")
def addr() -> Iterator[tuple[str, int]]:
    with running_socket_server() as address:
        yield address


def _socket(addr: tuple[str, int], username: str) -> SocketClient:
    c = SocketClient(*addr, timeout=10)
    c.connect()
    assert c.login(username, PASSWORD)["ok"]
    return c


def _first(c: SocketClient, cmd: str, params: dict[str, Any], key: str) -> str | None:
    res = c.request(cmd, params)
    items = res.get("data") or []
    return next((str(i[key]) for i in items if i.get(key)), None)


@pytest.fixture(scope="module")
def ids(addr: tuple[str, int]) -> dict[str, str]:
    found: dict[str, str] = {}
    for user in ("quanly", "admin", "thukho"):
        with _socket(addr, user) as c:
            for name, (cmd, params, key) in ID_SOURCES.items():
                if name not in found and (value := _first(c, cmd, params, key)):
                    found[name] = value
            if user == "thukho":
                found["warehouse_id"] = str(c.request("ME")["data"]["warehouse_id"])
                found["pallet_id"] = _first(c, "PALLET_LIST", {}, "pallet_id") or ""
    return {k: v for k, v in found.items() if v}


def _outcome(status: int, body: dict[str, Any]) -> dict[str, Any]:
    if "error" in body:
        return {"status": status, "code": body["error"]["code"]}
    meta = {k: v for k, v in (body.get("meta") or {}).items() if k != "request_id"}
    data = body.get("data")
    if isinstance(data, dict) and isinstance(data.get("scope"), dict):
        data = {**data, "scope": {**data["scope"], "generated_at": None}}  # giờ lập báo cáo
    return {"status": status, "data": data, "meta": meta}


@pytest.mark.parametrize("username", ROLES)
def test_socket_matches_web_for_every_read(
    addr: tuple[str, int], ids: dict[str, str], username: str
) -> None:
    web = TestClient(app)
    token = web.post("/api/v1/auth/login", json={"username": username, "password": PASSWORD})
    headers = {"Authorization": f"Bearer {token.json()['data']['access_token']}"}
    compared, mismatches = 0, []
    with _socket(addr, username) as sock:
        for cmd, path, extra in READS:
            params = {**{k: v for k, v in ids.items() if "{" + k + "}" in path}, **extra}
            try:
                url = "/api/v1" + path.format(**params)
            except KeyError:
                continue  # CSDL test không có bản ghi mẫu cho lệnh này
            query = {k: v for k, v in params.items() if "{" + k + "}" not in path}
            query.pop("resource", None)
            w = web.get(url, headers=headers, params=query)
            s = sock.request(cmd, params)
            expected, got = _outcome(w.status_code, w.json()), _outcome(s["status"], s)
            compared += 1
            if expected != got:
                mismatches.append((cmd, params, expected, got))
    assert mismatches == []
    # CSDL test chỉ có seed: lệnh cần mã chứng từ (PO, GRN...) được bỏ qua khi chưa có bản ghi.
    # Chạy trên CSDL đã nạp dữ liệu demo thì so được toàn bộ READS.
    assert compared >= 25
