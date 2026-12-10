"""E2E kịch bản demo chạy hoàn toàn qua TCP socket, không HTTP.

Cùng luồng với ``test_demo_flow.py``, nhưng mỗi vai trò là một client socket riêng (như mỗi
người ngồi một máy), ERP gửi PO, SO bằng gói tin kèm file JSON:

    ERP gửi file PO → nv_nhan mở GRN, đếm mù lệch → nộp → thukho yêu cầu đếm lại
    → nv_nhan bị chặn, nv_nhan2 đếm lại → hoàn tất → nv_cat cất pallet
    → ERP gửi file SO → thukho cấp phát, tạo phiên soạn → nv_soan soạn
    → nv_dongoi đóng gói, lập GI, xác nhận xuất → quanly gửi GRN, GI sang ERP → bgd xem tổng quan.
"""

import json
import uuid
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text

from netproto.client import SocketClient
from scripts.load_demo import add_second_receiver
from server.app.core.database import SessionLocal
from server.app.integrations.erp_mock import get_erp_gateway
from server.app.integrations.tms_mock import get_tms_gateway
from server.tests.socket_support import running_socket_server

PASSWORD = "Demo@123456"
SKU_CODE = "SKU-GEN-008"
QTY = 10
ROLES = ("admin", "nv_nhan", "nv_nhan2", "thukho", "quanly", "nv_cat", "nv_soan", "nv_dongoi")
_marker = uuid.uuid4().hex[:6].upper()
_created_docs: list[uuid.UUID] = []


def _sql(sql: str, **params: Any) -> Any:
    db = SessionLocal()
    try:
        return db.execute(text(sql), params).scalar()
    finally:
        db.close()


@pytest.fixture(scope="module")
def addr() -> Iterator[tuple[str, int]]:
    db = SessionLocal()
    try:
        add_second_receiver(db)
        db.commit()
    finally:
        db.close()
    get_erp_gateway().configure_failures("NONE", 0)
    get_tms_gateway().configure_failures("NONE", 0)
    with running_socket_server() as address:
        yield address
    db = SessionLocal()
    try:
        if _created_docs:
            db.execute(
                text("DELETE FROM integration_sync_logs WHERE doc_id = ANY(:ids)"),
                {"ids": _created_docs},
            )
            alloc_scope = (
                "SELECT ia.allocation_id FROM inventory_allocations ia "
                "JOIN outbound_order_lines ol ON ol.order_line_id = ia.order_line_id "
                "WHERE ol.order_id = ANY(:ids)"
            )
            db.execute(
                text(
                    f"UPDATE pick_lines SET allocation_id = NULL "
                    f"WHERE allocation_id IN ({alloc_scope})"
                ),
                {"ids": _created_docs},
            )
            db.execute(
                text(f"DELETE FROM inventory_allocations WHERE allocation_id IN ({alloc_scope})"),
                {"ids": _created_docs},
            )
            db.commit()
    finally:
        db.close()


class Role:
    """Một người dùng ngồi ở một máy client: một kết nối socket, đăng nhập một lần."""

    def __init__(self, addr: tuple[str, int], username: str) -> None:
        self.client = SocketClient(*addr, timeout=30)
        self.client.connect()
        res = self.client.login(username, PASSWORD)
        assert res["ok"], (username, res)

    def call(self, cmd: str, status: int = 200, file_path: Path | None = None, **data: Any) -> Any:
        res = self.client.request(cmd, data, file_path=file_path)
        assert res["status"] == status, (cmd, res)
        return res.get("data") if res["ok"] else res["error"]

    def grn(self, gid: str) -> Any:
        return self.call("GRN_GET", grn_id=gid)


def _erp_file(tmp_path: Path, name: str, payload: dict[str, Any]) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def test_demo_flow_over_socket(addr: tuple[str, int], tmp_path: Path) -> None:
    r = {name: Role(addr, name) for name in ROLES}
    bgd = Role(addr, "bgd")
    admin, nhan, nhan2, thukho = r["admin"], r["nv_nhan"], r["nv_nhan2"], r["thukho"]
    sku_id = _sql("SELECT sku_id FROM skus WHERE sku_code = :c", c=SKU_CODE)
    supplier = _sql("SELECT erp_supplier_code FROM suppliers ORDER BY 1 LIMIT 1")
    customer = _sql("SELECT erp_customer_code FROM customers ORDER BY 1 LIMIT 1")
    reason = _sql("SELECT reason_code FROM reason_codes WHERE is_active ORDER BY 1 LIMIT 1")
    tasks_before = bgd.call("DASH_TASKS")["completed_today"]

    # 1. ERP gửi file PO qua socket
    po_file = _erp_file(
        tmp_path,
        "po.json",
        {
            "erp_po_number": f"SOCK-PO-{_marker}",
            "warehouse_code": "WH01",
            "supplier_code": supplier,
            "lines": [
                {"line_number": 1, "sku_code": SKU_CODE, "uom_code": "SET", "qty_ordered": QTY}
            ],
        },
    )
    po_id = admin.call("ERP_PUSH_PO", 201, file_path=po_file)["doc_id"]
    _created_docs.append(uuid.UUID(po_id))

    # 2. nv_nhan mở GRN, đếm mù có lệch (8 đếm được, 1 hư), nộp → chờ thủ kho
    grn = nhan.call("GRN_CREATE", 201, body={"po_id": po_id})
    gid = grn["grn_id"]
    _created_docs.append(uuid.UUID(gid))
    nhan.call(
        "GRN_ADD_LINE",
        201,
        grn_id=gid,
        body={
            "sku_id": str(sku_id),
            "uom_code": "SET",
            "qty_actual": "8",
            "qty_damaged": "1",
            "reason_code": reason,
            "version_no": grn["version_no"],
        },
    )
    assert all(line.get("qty_expected") is None for line in nhan.grn(gid)["lines"]), "đếm mù"
    submitted = nhan.call(
        "GRN_SUBMIT", grn_id=gid, body={"version_no": nhan.grn(gid)["version_no"]}
    )
    assert (submitted["outcome"], submitted["status"]) == ("PENDING_APPROVAL", "PENDING_D1")
    blocked = nhan.call(
        "GRN_COMPLETE", 409, grn_id=gid, body={"version_no": nhan.grn(gid)["version_no"]}
    )
    assert blocked["code"], "chưa duyệt thì chưa nhập tồn"

    # 3. thukho mở hồ sơ, thấy bảng lệch, yêu cầu đếm lại
    aid = submitted["approval_id"]
    approval = thukho.call("APPROVAL_GET", approval_id=aid)
    src = approval["source"]["lines"][0]
    assert approval["object_ref"] == grn["grn_number"]
    assert (
        Decimal(str(src["qty_expected"])),
        Decimal(str(src["qty_counted"])),
        Decimal(str(src["qty_damaged"])),
    ) == (Decimal(QTY), Decimal("8"), Decimal("1"))
    assert any(a["object_ref"] == grn["grn_number"] for a in thukho.call("APPROVAL_LIST"))
    thukho.call(
        "APPROVAL_REQUEST_INFO",
        approval_id=aid,
        body={
            "info_required_note": "Đếm lại cả pallet",
            "request_recount": True,
            "version_no": approval["version_no"],
        },
    )
    line_id = thukho.grn(gid)["lines"][0]["grn_line_id"]
    recount_body = {
        "lines": [{"grn_line_id": line_id, "qty_actual": str(QTY), "qty_damaged": "0"}],
    }
    nhan.call(
        "GRN_RECOUNT",
        409,
        grn_id=gid,
        body={**recount_body, "version_no": thukho.grn(gid)["version_no"]},
    )
    recount = nhan2.call(
        "GRN_RECOUNT",
        grn_id=gid,
        body={**recount_body, "version_no": thukho.grn(gid)["version_no"]},
    )
    if recount.get("outcome") == "PENDING_APPROVAL":
        version = thukho.call("APPROVAL_GET", approval_id=recount["approval_id"])["version_no"]
        thukho.call(
            "APPROVAL_APPROVE",
            approval_id=recount["approval_id"],
            body={"version_no": version, "reauth_method": "PASSWORD", "reauth_password": PASSWORD},
        )
    assert thukho.grn(gid)["status"] == "APPROVED"

    # 4. Hoàn tất nhập tồn → pallet chờ cất
    done = nhan.call("GRN_COMPLETE", grn_id=gid, body={"version_no": nhan.grn(gid)["version_no"]})
    assert done["status"] == "CLOSED"
    pallet = done["pallets"][0]
    assert pallet["status"] == "STAGED"

    # 5. nv_cat cất pallet vào vị trí gợi ý
    cat = r["nv_cat"]
    suggestion = cat.call("PUTAWAY_SUGGEST", body={"pallet_id": pallet["pallet_id"]})[
        "suggestions"
    ][0]
    cat.call(
        "PUTAWAY_CONFIRM",
        pallet_id=pallet["pallet_id"],
        body={
            "location_id": suggestion["location_id"],
            "scanned_location_barcode": suggestion["barcode"],
            "version_no": pallet["version_no"],
        },
    )
    assert (
        _sql(
            "SELECT status::text FROM pallets WHERE pallet_id = :p",
            p=uuid.UUID(pallet["pallet_id"]),
        )
        == "STORED"
    )

    # 6. ERP gửi file SO qua socket
    so_file = _erp_file(
        tmp_path,
        "so.json",
        {
            "erp_order_number": f"SOCK-SO-{_marker}",
            "order_type": "SO",
            "warehouse_code": "WH01",
            "customer_code": customer,
            "cutoff_time": "2099-12-31T17:00:00+07:00",
            "lines": [{"line_number": 1, "sku_code": SKU_CODE, "qty_ordered": QTY}],
        },
    )
    order_id = admin.call("ERP_PUSH_SO", 201, file_path=so_file)["doc_id"]
    _created_docs.append(uuid.UUID(order_id))

    # 7. thukho cấp phát, tạo phiên soạn giao nv_soan
    order = thukho.call("SO_GET", order_id=order_id)
    allocated = thukho.call(
        "SO_ALLOCATE", order_id=order_id, body={"version_no": order["version_no"]}
    )
    assert allocated["has_shortage"] is False
    soan_id = _sql("SELECT user_id FROM users WHERE username = 'nv_soan'")
    session = thukho.call(
        "PICK_CREATE", 201, body={"order_ids": [order_id], "picker_user_id": str(soan_id)}
    )

    # 8. nv_soan soạn đủ từng dòng
    for line in session["lines"]:
        r["nv_soan"].call(
            "PICK_CONFIRM_LINE",
            pick_session_id=session["pick_session_id"],
            pick_line_id=line["pick_line_id"],
            body={"qty_picked": line["qty_to_pick"]},
        )
    assert thukho.call("SO_GET", order_id=order_id)["status"] == "PICKED"

    # 9. nv_dongoi đóng gói, lập GI (TMS cấp vận đơn), xác nhận xuất
    dongoi = r["nv_dongoi"]
    dongoi.call("PACKAGE_CREATE", 201, order_id=order_id, body={})
    gi = dongoi.call("GI_CREATE", 201, body={"order_id": order_id})
    _created_docs.append(uuid.UUID(gi["gi_id"]))
    assert gi["tms_waybill_code"]
    shipped = dongoi.call(
        "GI_CONFIRM", gi_id=gi["gi_id"], body={"driver_signature_data": "chu-ky-tai-xe-demo"}
    )
    assert shipped["order_status"] == "SHIPPED"
    on_hand = _sql(
        "SELECT COALESCE(SUM(qty_available + qty_allocated), 0) FROM inventory_balances "
        "WHERE sku_id = :s",
        s=sku_id,
    )
    assert on_hand == 0, "nhập 10, xuất 10"

    # 10. quanly gửi GRN, GI sang ERP
    for doc_type, doc_id in (("GRN", gid), ("GI", gi["gi_id"])):
        sync_id = _sql(
            "SELECT sync_id FROM integration_sync_logs WHERE doc_type = :t AND doc_id = :d "
            "AND direction = 'OUTBOUND'",
            t=doc_type,
            d=uuid.UUID(doc_id),
        )
        assert sync_id, f"{doc_type} phải vào hàng đợi gửi ERP"
        log = r["quanly"].call("SYNC_LOG_RETRY", sync_id=str(sync_id))
        assert log["status"] == "SUCCESS", doc_type

    # 11. bgd xem tổng quan
    tasks = bgd.call("DASH_TASKS")
    assert tasks["completed_today"] >= tasks_before + 2
    orders = bgd.call("DASH_ORDERS")
    assert orders["outbound"]["gi_confirmed_today"] >= 1
    assert orders["inbound"]["grns_closed_today"] >= 1

    for role in [*r.values(), bgd]:
        role.client.close()
