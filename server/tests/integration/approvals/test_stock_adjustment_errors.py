"""Đề xuất điều chỉnh tồn (STOCK_ADJ_PROPOSE) với dữ liệu sai trả 4xx rõ ràng, không trả 500."""

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import text

from netproto.client import SocketClient
from server.app.core.database import SessionLocal
from server.tests.socket_support import running_socket_server

PASSWORD = "Demo@123456"
INACTIVE_REASON = "TEST_NGUNG_DUNG"


@pytest.fixture(scope="module")
def addr() -> Iterator[tuple[str, int]]:
    with running_socket_server() as address:
        yield address


@pytest.fixture(scope="module")
def target() -> Iterator[dict[str, str]]:
    """Một vị trí và một SKU có thật, cùng một mã lý do đã ngừng dùng (dọn sau khi xong)."""
    with SessionLocal() as db:
        location_id = db.execute(text("SELECT location_id FROM locations LIMIT 1")).scalar_one()
        sku_id = db.execute(
            text("SELECT sku_id FROM skus WHERE unit_cost IS NOT NULL LIMIT 1")
        ).scalar_one()
        db.execute(
            text(
                "INSERT INTO reason_codes (reason_code, reason_category, description, is_active) "
                "VALUES (:c, 'DISCREPANCY', 'Mã thử đã ngừng dùng', FALSE) "
                "ON CONFLICT (reason_code) DO NOTHING"
            ),
            {"c": INACTIVE_REASON},
        )
        db.commit()
    yield {"location_id": str(location_id), "sku_id": str(sku_id)}
    with SessionLocal() as db:
        db.execute(text("DELETE FROM reason_codes WHERE reason_code = :c"), {"c": INACTIVE_REASON})
        db.commit()


def _client(addr: tuple[str, int], username: str) -> SocketClient:
    c = SocketClient(*addr, timeout=10)
    c.connect()
    assert c.login(username, PASSWORD)["ok"]
    return c


def _propose(c: SocketClient, target: dict[str, str], **overrides: Any) -> dict[str, Any]:
    body = {
        "adjustment_type": "ADJUSTMENT",
        "location_id": target["location_id"],
        "sku_id": target["sku_id"],
        "qty_adjustment": "-1",
        "reason_code": "DISCREPANCY_SHORT",
        **overrides,
    }
    return c.request("STOCK_ADJ_PROPOSE", {"body": body})


def test_unknown_or_inactive_reason_code_is_422(
    addr: tuple[str, int], target: dict[str, str]
) -> None:
    with _client(addr, "thukho") as c:
        unknown = _propose(c, target, reason_code="KHONG_CO_MA_NAY")
        assert unknown["status"] == 422, unknown
        assert unknown["error"]["code"] == "VALIDATION_ERROR"
        assert "KHONG_CO_MA_NAY không có trong danh mục" in unknown["error"]["message"]

        inactive = _propose(c, target, reason_code=INACTIVE_REASON)
        assert inactive["status"] == 422, inactive
        assert "đã ngừng sử dụng" in inactive["error"]["message"]


def test_unknown_location_is_404(addr: tuple[str, int], target: dict[str, str]) -> None:
    with _client(addr, "thukho") as c:
        missing = str(uuid.uuid4())
        reply = _propose(c, target, location_id=missing)
    assert reply["status"] == 404, reply
    assert reply["error"]["code"] == "NOT_FOUND"
    assert reply["error"]["details"]["field"] == "location_id"
    assert missing in reply["error"]["message"]


def test_second_pending_proposal_for_same_place_is_409(
    addr: tuple[str, int], target: dict[str, str]
) -> None:
    with _client(addr, "thukho") as c, _client(addr, "quanly") as manager:
        first = _propose(c, target)
        assert first["status"] == 201, first
        try:
            again = _propose(c, target)
            assert again["status"] == 409, again
            assert again["error"]["code"] == "INVALID_STATE"
            assert "đang chờ duyệt" in again["error"]["message"]
        finally:  # trả hồ sơ thử về để không chặn test khác
            approval = first["data"]
            rejected = manager.request(
                "APPROVAL_REJECT",
                {
                    "approval_id": approval["approval_id"],
                    "body": {
                        "rejection_reason": "Hồ sơ thử",
                        "version_no": approval["version_no"],
                    },
                },
            )
            assert rejected["ok"], rejected
