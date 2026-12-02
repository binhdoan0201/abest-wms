"""Test Web Client cho phân hệ Phê duyệt (Approvals) và Nhiệm vụ (Tasks) — Task D-08."""

import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from client.app.core.api_client import ApiClient, ClientApiError
from client.app.main import app as client_app
from server.app.main import app as backend_app

ORIGIN = {"Origin": "http://localhost:3000"}


@pytest.fixture(autouse=True)
def in_memory_backend() -> Generator[None, None, None]:
    original = ApiClient.backend_app
    ApiClient.backend_app = backend_app
    yield
    ApiClient.backend_app = original


@pytest.fixture
def web() -> TestClient:
    return TestClient(client_app, base_url="http://localhost:3000")


def _login(web: TestClient, username: str) -> str:
    resp = web.post(
        "/login",
        data={"username": username, "password": "Demo@123456"},
        headers=ORIGIN,
        follow_redirects=False,
    )
    assert resp.status_code == 303
    return resp.cookies.get("abest_session") or ""


def test_approvals_access_control(web: TestClient) -> None:
    thukho_cookie = _login(web, "thukho")
    resp_tk = web.get("/approvals", cookies={"abest_session": thukho_cookie})
    assert resp_tk.status_code == 200
    assert "Hàng chờ Phê duyệt Chênh lệch" in resp_tk.text

    quanly_cookie = _login(web, "quanly")
    resp_ql = web.get(
        "/approvals?status=PENDING_D2&tier=D2_QUANLY&expired=true",
        cookies={"abest_session": quanly_cookie},
    )
    assert resp_ql.status_code == 200
    assert "Danh sách hồ sơ" in resp_ql.text

    staff_cookie = _login(web, "nv_nhan")
    resp_nv = web.get("/approvals", cookies={"abest_session": staff_cookie})
    assert resp_nv.status_code == 403


def test_approvals_htmx_panel_and_decisions(
    web: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    quanly_cookie = _login(web, "quanly")
    approval_id = str(uuid.uuid4())
    calls: list[tuple[str, str, dict[str, object] | None]] = []

    sample_detail = {
        "approval_id": approval_id,
        "warehouse_id": str(uuid.uuid4()),
        "object_type": "CYCLE_COUNT_DIFF",
        "object_id": str(uuid.uuid4()),
        "proposer_user_id": str(uuid.uuid4()),
        "current_tier": "D1_THUKHO",
        "status": "PENDING_D1",
        "execution_status": "PENDING",
        "discrepancy_value_amount": "1500000.00",
        "sla_due_at": "2026-11-26T10:00:00Z",
        "locked_by_viewer_id": str(uuid.uuid4()),
        "version_no": 2,
        "object_ref": "CC-20261125-ABC123 / LOC-A01-01",
        "source": {
            "doc_type": "CYCLE_COUNT",
            "doc_number": "CC-20261125-ABC123",
            "doc_status": "PENDING_APPROVAL",
            "recount_count": 0,
            "parent_doc_number": None,
            "proposer_name": "Nguyễn Kiểm Kê (nv_kiemke)",
            "lines": [
                {
                    "sku_code": "SKU-ELEC-003",
                    "sku_name": "Bàn ủi hơi nước",
                    "uom_code": "PCS",
                    "lot_number": None,
                    "location_code": "LOC-A01-01",
                    "qty_expected": "40.000",
                    "qty_counted": "37.000",
                    "qty_damaged": None,
                    "qty_variance": "-3.000",
                    "variance_amount": "-1500000.00",
                    "reason_code": None,
                    "reason_description": None,
                }
            ],
        },
        "histories": [
            {
                "tier": "D1_THUKHO",
                "action": "SUBMITTED",
                "recommendation_or_reason": "Chênh lệch kiểm kê kệ A1",
                "created_at": "2026-11-25T08:00:00Z",
            }
        ],
    }

    orig_get = ApiClient.get

    def fake_get(
        self: ApiClient, path: str, params: dict[str, object] | None = None
    ) -> dict[str, object]:
        if path.startswith("/auth"):
            return orig_get(self, path, params=params)
        calls.append(("GET", path, params))
        return {"data": sample_detail}

    def fake_post(
        self: ApiClient, path: str, json_data: dict[str, object] | None = None
    ) -> dict[str, object]:
        calls.append(("POST", path, json_data))
        return {"data": sample_detail}

    monkeypatch.setattr(ApiClient, "get", fake_get)
    monkeypatch.setattr(ApiClient, "post", fake_post)

    panel = web.get(
        f"/approvals/{approval_id}/panel?lock=true",
        headers={"HX-Request": "true"},
        cookies={"abest_session": quanly_cookie},
    )
    assert panel.status_code == 200
    assert "Chênh lệch kiểm kê" in panel.text
    assert "Mở khóa xem" in panel.text
    # Bảng lệch của chứng từ nguồn: số phiếu, người đề xuất, sổ sách 40 / đếm 37 / lệch -3
    assert "CC-20261125-ABC123 / LOC-A01-01" in panel.text
    assert "Nguyễn Kiểm Kê (nv_kiemke)" in panel.text
    for text_value in ("Sổ sách", ">40<", ">37<", "-3", "Vị trí LOC-A01-01"):
        assert text_value in panel.text, text_value
    assert "26/11/2026 17:00" in panel.text, "SLA theo giờ Việt Nam"
    # Hồ sơ lệch kiểm kê: nút đếm lại gửi thẳng request_recount, không còn ô tick dễ quên
    assert 'value="request_recount"' in panel.text
    assert 'name="request_recount"' not in panel.text
    assert "1.500.000 ₫" in panel.text

    # Đang NEED_INFO: chỉ còn Từ chối, không còn nút duyệt/đếm lại bấm nhầm
    sample_detail["status"] = "NEED_INFO"
    waiting = web.get(
        f"/approvals/{approval_id}/panel?lock=true",
        headers={"HX-Request": "true"},
        cookies={"abest_session": quanly_cookie},
    )
    assert "Đang chờ nhân viên khác đếm lại" in waiting.text
    assert 'value="reject"' in waiting.text
    assert 'value="approve"' not in waiting.text
    assert 'value="request_recount"' not in waiting.text
    sample_detail["status"] = "PENDING_D1"

    unlock = web.post(
        f"/approvals/{approval_id}/unlock",
        headers={"HX-Request": "true", **ORIGIN},
        cookies={"abest_session": quanly_cookie},
    )
    assert unlock.status_code == 200
    assert "Đã giải phóng khóa xem hồ sơ." in unlock.text

    approve = web.post(
        f"/approvals/{approval_id}/decide",
        data={
            "action": "approve",
            "version_no": "2",
            "reason_or_note": "Đã đối chiếu biên bản",
            "reauth_method": "PASSWORD",
            "reauth_password": "Demo@123456",
        },
        headers={"HX-Request": "true", **ORIGIN},
        cookies={"abest_session": quanly_cookie},
    )
    assert approve.status_code == 200
    assert "Đã phê duyệt hồ sơ thành công." in approve.text

    reject = web.post(
        f"/approvals/{approval_id}/decide",
        data={
            "action": "reject",
            "version_no": "2",
            "reason_or_note": "Chứng từ chưa hợp lệ",
        },
        headers={"HX-Request": "true", **ORIGIN},
        cookies={"abest_session": quanly_cookie},
    )
    assert reject.status_code == 200
    assert "Đã từ chối hồ sơ phê duyệt." in reject.text

    recount = web.post(
        f"/approvals/{approval_id}/decide",
        data={
            "action": "request_recount",
            "version_no": "2",
            "reason_or_note": "Đếm lại lô hàng B2",
        },
        headers={"HX-Request": "true", **ORIGIN},
        cookies={"abest_session": quanly_cookie},
    )
    assert recount.status_code == 200
    assert "Đã gửi yêu cầu đếm lại." in recount.text
    recount_payload = next(
        c[2] for c in reversed(calls) if c[1] == f"/approvals/{approval_id}/request-info"
    )
    assert recount_payload is not None and recount_payload["request_recount"] is True

    escalate = web.post(
        f"/approvals/{approval_id}/decide",
        data={
            "action": "escalate",
            "version_no": "2",
            "reason_or_note": "Vượt hạn mức Thủ kho",
        },
        headers={"HX-Request": "true", **ORIGIN},
        cookies={"abest_session": quanly_cookie},
    )
    assert escalate.status_code == 200
    assert "Đã chuyển hồ sơ lên cấp phê duyệt cao hơn." in escalate.text

    posted_paths = [c[1] for c in calls if c[0] == "POST"]
    assert f"/approvals/{approval_id}/unlock" in posted_paths
    assert f"/approvals/{approval_id}/approve" in posted_paths
    assert f"/approvals/{approval_id}/reject" in posted_paths
    assert f"/approvals/{approval_id}/request-info" in posted_paths
    assert f"/approvals/{approval_id}/escalate" in posted_paths


def test_tasks_access_and_supervisor_dispatch_htmx(
    web: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    thukho_cookie = _login(web, "thukho")
    resp_page = web.get("/tasks", cookies={"abest_session": thukho_cookie})
    assert resp_page.status_code == 200
    assert "Điều phối &amp; Quản lý Nhiệm vụ Kho" in resp_page.text
    assert "Phân công tự động hàng đợi" in resp_page.text
    assert "Tạo nhiệm vụ thủ công" not in resp_page.text

    bgd_cookie = _login(web, "bgd")
    resp_bgd = web.get("/tasks", cookies={"abest_session": bgd_cookie})
    assert resp_bgd.status_code == 403

    task_id = str(uuid.uuid4())
    worker_id = str(uuid.uuid4())
    ref_id = str(uuid.uuid4())
    posted: list[tuple[str, dict[str, object] | None]] = []

    orig_get = ApiClient.get

    def fake_get(
        self: ApiClient, path: str, params: dict[str, object] | None = None
    ) -> dict[str, object]:
        if path.startswith("/auth"):
            return orig_get(self, path, params=params)
        if path == "/users":
            return {
                "data": [
                    {
                        "user_id": worker_id,
                        "username": "nv_soan",
                        "role_code": "nv-soan",
                        "is_active": True,
                    }
                ]
            }
        return {
            "data": [
                {
                    "task_id": task_id,
                    "task_type": "PICKING",
                    "stage": "SOAN_HANG",
                    "ref_doc_type": "SO",
                    "ref_doc_id": ref_id,
                    "priority": "URGENT",
                    "status": "UNASSIGNED",
                    "assigned_to": None,
                    "version_no": 1,
                }
            ]
        }

    def fake_post(
        self: ApiClient, path: str, json_data: dict[str, object] | None = None
    ) -> dict[str, object]:
        posted.append((path, json_data))
        return {"data": {"task_id": task_id}}

    monkeypatch.setattr(ApiClient, "get", fake_get)
    monkeypatch.setattr(ApiClient, "post", fake_post)

    created = web.post(
        "/tasks/create",
        data={
            "task_type": "PICKING",
            "stage": "SOAN_HANG",
            "ref_doc_type": "SO",
            "ref_doc_id": ref_id,
            "priority": "URGENT",
        },
        headers={"HX-Request": "true", **ORIGIN},
        cookies={"abest_session": thukho_cookie},
    )
    assert created.status_code == 200
    assert "Đã tạo nhiệm vụ mới" in created.text

    assigned = web.post(
        f"/tasks/{task_id}/dispatch",
        data={"action": "assign", "version_no": "1", "worker_user_id": worker_id},
        headers={"HX-Request": "true", **ORIGIN},
        cookies={"abest_session": thukho_cookie},
    )
    assert assigned.status_code == 200
    assert "Đã giao nhiệm vụ cho nhân viên." in assigned.text

    reassigned = web.post(
        f"/tasks/{task_id}/dispatch",
        data={
            "action": "reassign",
            "version_no": "2",
            "worker_user_id": worker_id,
            "note_or_reason": "Tăng cường ca chiều",
        },
        headers={"HX-Request": "true", **ORIGIN},
        cookies={"abest_session": thukho_cookie},
    )
    assert reassigned.status_code == 200
    assert "Đã điều chuyển nhiệm vụ sang nhân viên khác." in reassigned.text

    cancelled = web.post(
        f"/tasks/{task_id}/dispatch",
        data={
            "action": "cancel",
            "version_no": "3",
            "note_or_reason": "Đơn hàng tạm hoãn",
        },
        headers={"HX-Request": "true", **ORIGIN},
        cookies={"abest_session": thukho_cookie},
    )
    assert cancelled.status_code == 200
    assert "Đã hủy nhiệm vụ." in cancelled.text

    prio_res = web.post(
        f"/tasks/{task_id}/dispatch",
        data={"action": "priority", "version_no": "4", "priority": "URGENT"},
        headers={"HX-Request": "true", **ORIGIN},
        cookies={"abest_session": thukho_cookie},
    )
    assert prio_res.status_code == 200
    assert "URGENT" in prio_res.text

    auto_res = web.post(
        "/tasks/auto-assign",
        data={"stage": "SOAN_HANG"},
        headers={"HX-Request": "true", **ORIGIN},
        cookies={"abest_session": thukho_cookie},
    )
    assert auto_res.status_code == 200

    assert [p[0] for p in posted] == [
        "/tasks",
        f"/tasks/{task_id}/assign",
        f"/tasks/{task_id}/reassign",
        f"/tasks/{task_id}/cancel",
        f"/tasks/{task_id}/priority",
        "/tasks/auto-assign",
    ]


def test_resolve_task_open_url_and_worker_no_uuid(
    web: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from client.app.modules.tasks.views import _resolve_task_open_url

    doc_id = str(uuid.uuid4())
    assert (
        _resolve_task_open_url(
            {"task_type": "PUTAWAY", "ref_doc_type": "GRN", "ref_doc_id": doc_id}
        )
        == f"/inbound?grn_id={doc_id}"
    )
    assert (
        _resolve_task_open_url(
            {"task_type": "PUTAWAY", "ref_doc_type": "PALLET", "ref_doc_id": doc_id}
        )
        == f"/inbound?pallet_id={doc_id}"
    )
    assert (
        _resolve_task_open_url(
            {"task_type": "PICKING", "ref_doc_type": "PICK_SESSION", "ref_doc_id": doc_id}
        )
        == f"/outbound?session_id={doc_id}"
    )
    assert (
        _resolve_task_open_url({"task_type": "PACKING", "ref_doc_type": "SO", "ref_doc_id": doc_id})
        == "/outbound/packing"
    )
    assert (
        _resolve_task_open_url(
            {"task_type": "CYCLE_COUNT", "ref_doc_type": "CYCLE_COUNT", "ref_doc_id": doc_id}
        )
        == f"/cycle-count?sheet_id={doc_id}"
    )

    nv_cookie = _login(web, "nv_cat")
    worker_uuid = "c0000000-0000-0000-0000-000000000004"

    orig_get = ApiClient.get

    def fake_get(
        self: ApiClient, path: str, params: dict[str, object] | None = None
    ) -> dict[str, object]:
        if path.startswith("/auth"):
            res = orig_get(self, path, params=params)
            if isinstance(res.get("data"), dict):
                res["data"]["user_id"] = worker_uuid
            return res
        return {
            "data": [
                {
                    "task_id": str(uuid.uuid4()),
                    "task_type": "PUTAWAY",
                    "stage": "CAT_HANG",
                    "ref_doc_type": "GRN",
                    "ref_doc_id": doc_id,
                    "priority": "HIGH",
                    "status": "ASSIGNED",
                    "assigned_to": worker_uuid,
                    "version_no": 1,
                }
            ]
        }

    monkeypatch.setattr(ApiClient, "get", fake_get)
    resp = web.get("/tasks", cookies={"abest_session": nv_cookie})
    assert resp.status_code == 200
    assert worker_uuid not in resp.text
    assert f"/inbound?grn_id={doc_id}" in resp.text


def test_approvals_filter_labels_and_list_panel_reload(
    web: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    thukho_cookie = _login(web, "thukho")
    approval_id = str(uuid.uuid4())

    orig_get = ApiClient.get

    sample_item = {
        "approval_id": approval_id,
        "object_type": "GRN_DISCREPANCY",
        "object_id": str(uuid.uuid4()),
        "object_ref": "GRN-20261128-001",
        "current_tier": "D1_THUKHO",
        "status": "PENDING_D1",
        "discrepancy_value_amount": "500000.00",
        "version_no": 1,
        "sla_due_at": "2026-11-28T15:00:00Z",
    }

    def fake_get(
        self: ApiClient, path: str, params: dict[str, object] | None = None
    ) -> dict[str, object]:
        if path.startswith("/auth"):
            return orig_get(self, path, params=params)
        if path == "/approvals":
            return {"data": [sample_item], "meta": {"total": 1}}
        return {"data": sample_item}

    def fake_post(
        self: ApiClient, path: str, json_data: dict[str, object] | None = None
    ) -> dict[str, object]:
        return {"data": sample_item}

    monkeypatch.setattr(ApiClient, "get", fake_get)
    monkeypatch.setattr(ApiClient, "post", fake_post)

    # D4: Bộ lọc không hiển thị mã tiếng Anh thô
    page = web.get("/approvals", cookies={"abest_session": thukho_cookie})
    assert page.status_code == 200
    assert "PENDING_D1 (Chờ Thủ kho)" not in page.text
    assert ">Chờ thủ kho<" in page.text
    assert 'hx-trigger="approvalsUpdated from:body"' in page.text

    # D2: Quyết định xong trả header HX-Trigger để tự tải lại danh sách bên trái
    decide = web.post(
        f"/approvals/{approval_id}/decide",
        data={"action": "approve", "version_no": "1", "reason_or_note": "OK"},
        headers={"HX-Request": "true", **ORIGIN},
        cookies={"abest_session": thukho_cookie},
    )
    assert decide.status_code == 200
    assert decide.headers.get("HX-Trigger") == "approvalsUpdated"

    list_panel = web.get(
        "/approvals/list-panel?status=PENDING_D1",
        headers={"HX-Request": "true"},
        cookies={"abest_session": thukho_cookie},
    )
    assert list_panel.status_code == 200
    assert "GRN-20261128-001" in list_panel.text


def test_approvals_tier_validation_and_list_panel_errors(
    web: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    thukho_cookie = _login(web, "thukho")
    nv_nhan_cookie = _login(web, "nv_nhan")
    from client.app.core.api_client import ClientApiError

    orig_get = ApiClient.get

    # 1. Bộ lọc HTML gửi đúng enum D1_THUKHO thay vì D1
    page = web.get("/approvals", cookies={"abest_session": thukho_cookie})
    assert page.status_code == 200
    assert 'value="D1_THUKHO"' in page.text
    assert 'value="D1"' not in page.text

    # 2. /approvals/list-panel chặn user không có quyền (403)
    forbidden_panel = web.get(
        "/approvals/list-panel",
        headers={"HX-Request": "true"},
        cookies={"abest_session": nv_nhan_cookie},
    )
    assert forbidden_panel.status_code == 200
    assert (
        "Không có hồ sơ phê duyệt" in forbidden_panel.text
        or "FORBIDDEN" in forbidden_panel.text
        or "quyền" in forbidden_panel.text
    )

    # 3. /approvals/list-panel hiển thị khung lỗi khi API trả lỗi
    def fake_get_err(
        self: ApiClient, path: str, params: dict[str, object] | None = None
    ) -> dict[str, object]:
        if path.startswith("/auth"):
            return orig_get(self, path, params=params)
        raise ClientApiError(
            http_status=422, code="VALIDATION_ERROR", message="Cấp duyệt không hợp lệ."
        )

    monkeypatch.setattr(ApiClient, "get", fake_get_err)
    err_panel = web.get(
        "/approvals/list-panel?tier=D1",
        headers={"HX-Request": "true"},
        cookies={"abest_session": thukho_cookie},
    )
    assert err_panel.status_code == 200
    assert "VALIDATION_ERROR" in err_panel.text
    full_err_page = web.get("/approvals?tier=D9", cookies={"abest_session": thukho_cookie})
    assert full_err_page.status_code == 200
    assert full_err_page.text.count("VALIDATION_ERROR") == 1
    assert "Cấp duyệt không hợp lệ." in err_panel.text

    # 4. Server list_approvals_queue ném BusinessError 422 VALIDATION_ERROR khi tier sai enum
    import uuid
    from unittest.mock import MagicMock

    from server.app.core.exceptions import BusinessError
    from server.app.core.rbac import UserContext
    from server.app.modules.approvals.services import list_approvals_queue

    ctx = UserContext(
        user_id=uuid.uuid4(),
        username="thukho",
        role_code="thukho",
        warehouse_id=uuid.uuid4(),
        permissions={"TK-3.2": "ALL"},
    )
    with pytest.raises(BusinessError) as exc_info:
        list_approvals_queue(MagicMock(), ctx, tier="D1")
    assert exc_info.value.http_status == 422
    assert exc_info.value.code == "VALIDATION_ERROR"


def test_tasks_workers_and_approval_decide_reload_api_errors(
    web: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    thukho_cookie = _login(web, "thukho")
    approval_id = str(uuid.uuid4())
    orig_get = ApiClient.get

    def fake_get_500(
        self: ApiClient, path: str, params: dict[str, object] | None = None
    ) -> dict[str, object]:
        if path.startswith("/auth"):
            return orig_get(self, path, params=params)
        if path == "/tasks":
            return {"data": []}
        if path == "/users":
            raise ClientApiError(
                http_status=500,
                code="INTERNAL_ERROR",
                message="Lỗi máy chủ khi tải danh sách nhân viên.",
            )
        if path == f"/approvals/{approval_id}":
            raise ClientApiError(
                http_status=500,
                code="INTERNAL_ERROR",
                message="Lỗi máy chủ khi tải lại chi tiết hồ sơ.",
            )
        return {"data": []}

    def fake_post_ok(
        self: ApiClient, path: str, json_data: dict[str, object] | None = None
    ) -> dict[str, object]:
        return {"data": {"approval_id": approval_id}}

    monkeypatch.setattr(ApiClient, "get", fake_get_500)
    monkeypatch.setattr(ApiClient, "post", fake_post_ok)

    tasks_resp = web.get("/tasks", cookies={"abest_session": thukho_cookie})
    assert tasks_resp.status_code == 200
    assert "INTERNAL_ERROR" in tasks_resp.text
    assert "Lỗi máy chủ khi tải danh sách nhân viên." in tasks_resp.text

    decide_resp = web.post(
        f"/approvals/{approval_id}/decide",
        data={"action": "approve", "version_no": "1", "reason_or_note": "OK"},
        headers={"HX-Request": "true", **ORIGIN},
        cookies={"abest_session": thukho_cookie},
    )
    assert decide_resp.status_code == 200
    assert decide_resp.headers.get("HX-Trigger") == "approvalsUpdated"
    assert "INTERNAL_ERROR" in decide_resp.text
    assert "Lỗi máy chủ khi tải lại chi tiết hồ sơ." in decide_resp.text
