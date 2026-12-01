"""Test Web Client: form thêm, sửa, ngừng dùng danh mục trên màn hình Admin (A-11)."""

import re
import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from client.app.core.api_client import ApiClient
from client.app.main import app as client_app
from client.app.modules.master_data.forms import build_payload, input_value
from server.app.core.database import SessionLocal
from server.app.main import app as backend_app

ORIGIN = {"Origin": "http://localhost:3000"}


@pytest.fixture
def web() -> Generator[TestClient, None, None]:
    original = ApiClient.backend_app
    ApiClient.backend_app = backend_app
    yield TestClient(client_app, base_url="http://localhost:3000")
    ApiClient.backend_app = original


@pytest.fixture
def supplier_code() -> Generator[str, None, None]:
    code = f"NCC-T{uuid.uuid4().hex[:6].upper()}"
    yield code
    db = SessionLocal()
    try:
        db.execute(text("DELETE FROM suppliers WHERE erp_supplier_code = :c"), {"c": code})
        db.commit()
    finally:
        db.close()


def _login(web: TestClient, username: str) -> dict[str, str]:
    resp = web.post(
        "/login",
        data={"username": username, "password": "Demo@123456"},
        headers=ORIGIN,
        follow_redirects=False,
    )
    assert resp.status_code == 303
    return {"abest_session": resp.cookies.get("abest_session") or ""}


def _supplier_id(code: str) -> str:
    db = SessionLocal()
    try:
        return str(
            db.execute(
                text("SELECT supplier_id FROM suppliers WHERE erp_supplier_code = :c"), {"c": code}
            ).scalar_one()
        )
    finally:
        db.close()


def test_admin_creates_edits_and_deactivates_supplier(web: TestClient, supplier_code: str) -> None:
    cookies = _login(web, "admin")
    page = web.get("/master-data?res=suppliers", cookies=cookies)
    assert "+ Thêm nhà cung cấp" in page.text

    form = web.get("/master-data?res=suppliers&new=1", cookies=cookies)
    assert form.status_code == 200 and 'action="/master-data/suppliers/create"' in form.text

    created = web.post(
        "/master-data/suppliers/create",
        data={
            "erp_supplier_code": supplier_code,
            "supplier_name": "NCC thử nghiệm",
            "phone": "0901234567",
        },
        cookies=cookies,
        headers=ORIGIN,
        follow_redirects=False,
    )
    assert created.status_code == 303
    listing = web.get(created.headers["location"], cookies=cookies)
    assert f"Đã thêm nhà cung cấp {supplier_code}." in listing.text
    sid = _supplier_id(supplier_code)

    edit = web.get(f"/master-data?res=suppliers&edit={sid}", cookies=cookies)
    assert 'value="NCC thử nghiệm"' in edit.text
    assert re.search(rf'value="{supplier_code}"[^>]*disabled', edit.text), "mã NCC khóa khi sửa"

    updated = web.post(
        f"/master-data/suppliers/{sid}/update",
        data={"_code": supplier_code, "supplier_name": "NCC đã đổi tên", "phone": ""},
        cookies=cookies,
        headers=ORIGIN,
        follow_redirects=False,
    )
    assert updated.status_code == 303
    after = web.get(f"/master-data?res=suppliers&q={supplier_code}", cookies=cookies)
    assert "NCC đã đổi tên" in after.text
    assert "Đã cập nhật" not in after.text  # thông báo chỉ hiện ngay sau redirect

    db = SessionLocal()
    try:
        phone = db.execute(
            text("SELECT phone FROM suppliers WHERE supplier_id = :i"), {"i": sid}
        ).scalar_one()
    finally:
        db.close()
    assert phone is None, "xóa trống ô tùy chọn khi sửa thì xóa giá trị"

    stopped = web.post(
        f"/master-data/suppliers/{sid}/deactivate",
        data={"_code": supplier_code},
        cookies=cookies,
        headers=ORIGIN,
    )
    assert stopped.status_code == 200
    assert f"Đã ngừng dùng nhà cung cấp {supplier_code}." in stopped.text
    row = re.search(rf"<td[^>]*>{supplier_code}</td>.*?</tr>", stopped.text, re.S)
    assert row and "Ngừng</span>" in row.group(0) and "Ngừng dùng</button>" not in row.group(0)


def test_create_errors_keep_entered_values(web: TestClient) -> None:
    cookies = _login(web, "admin")
    missing = web.post(
        "/master-data/suppliers/create",
        data={"erp_supplier_code": "NCC-THIEU", "supplier_name": ""},
        cookies=cookies,
        headers=ORIGIN,
    )
    assert missing.status_code == 400
    assert "Chưa nhập «Tên NCC»." in missing.text
    assert 'value="NCC-THIEU"' in missing.text

    duplicate = web.post(
        "/master-data/suppliers/create",
        data={"erp_supplier_code": "SUPP-001", "supplier_name": "Trùng mã"},
        cookies=cookies,
        headers=ORIGIN,
    )
    assert duplicate.status_code == 400
    assert "MASTER_DATA_DUPLICATE" in duplicate.text
    assert 'value="Trùng mã"' in duplicate.text


def test_location_form_lists_zones_and_labels_select_values(web: TestClient) -> None:
    cookies = _login(web, "admin")
    form = web.get("/master-data?res=locations&new=1", cookies=cookies)
    assert form.status_code == 200
    zone_select = re.search(r'name="zone_id".*?</select>', form.text, re.S)
    assert zone_select and re.search(r'<option value="[0-9a-f-]{36}"', zone_select.group(0))
    zones = web.get("/master-data?res=zones", cookies=cookies)
    assert "Lưu trữ" in zones.text and ">STORAGE<" not in zones.text
    locations = web.get("/master-data?res=locations", cookies=cookies)
    assert "Trống" in locations.text and ">EMPTY<" not in locations.text


def test_numbers_shown_vietnamese_style_and_sku_label_kept(web: TestClient) -> None:
    cookies = _login(web, "admin")
    skus = web.get("/master-data?res=skus&q=SKU-FOOD-001", cookies=cookies)
    row = re.search(r"<td[^>]*>SKU-FOOD-001</td>.*?</tr>", skus.text, re.S)
    assert row and not re.search(r">\d+\.000<", row.group(0)), "không hiện 50.000 cho tồn 50"
    sku_id = re.search(r"edit=([0-9a-f-]{36})", row.group(0))
    assert sku_id
    edit = web.get(f"/master-data?res=skus&edit={sku_id.group(1)}", cookies=cookies)
    assert "Sửa SKU" in edit.text and "Sửa sku" not in edit.text


def test_deactivate_hidden_where_catalog_has_no_is_active(web: TestClient) -> None:
    cookies = _login(web, "admin")
    boxes = web.get("/master-data?res=box-types", cookies=cookies)
    assert ">Sửa</a>" in boxes.text and "Ngừng dùng</button>" not in boxes.text
    suppliers = web.get("/master-data?res=suppliers", cookies=cookies)
    assert "Ngừng dùng</button>" in suppliers.text


def test_writes_need_ad1(web: TestClient) -> None:
    thukho = _login(web, "thukho")
    for path, data in (
        ("/master-data/suppliers/create", {"erp_supplier_code": "NCC-X", "supplier_name": "X"}),
        ("/master-data/users/create", {"username": "abc", "full_name": "X"}),
        (f"/master-data/users/{uuid.uuid4()}/reset-password", {"temp_password": "12345678"}),
    ):
        denied = web.post(path, data=data, cookies=thukho, headers=ORIGIN)
        assert denied.status_code == 403, path


@pytest.fixture
def new_username() -> Generator[str, None, None]:
    username = f"nv_web_{uuid.uuid4().hex[:6]}"
    yield username
    db = SessionLocal()
    try:
        uid = db.execute(
            text("SELECT user_id FROM users WHERE username = :u"), {"u": username}
        ).scalar_one_or_none()
        if uid is not None:
            # audit_logs chỉ cho INSERT: tài khoản đã đăng nhập không xóa được, để INACTIVE
            try:
                db.execute(text("DELETE FROM users WHERE user_id = :i"), {"i": uid})
                db.commit()
            except Exception:
                db.rollback()
                db.execute(
                    text("UPDATE users SET status = 'INACTIVE' WHERE user_id = :i"), {"i": uid}
                )
                db.commit()
    finally:
        db.close()


def _user_id(username: str) -> str:
    db = SessionLocal()
    try:
        return str(
            db.execute(
                text("SELECT user_id FROM users WHERE username = :u"), {"u": username}
            ).scalar_one()
        )
    finally:
        db.close()


def test_admin_manages_user_and_user_must_change_temp_password(
    web: TestClient, new_username: str
) -> None:
    admin = _login(web, "admin")
    users = web.get("/master-data?res=users", cookies=admin)
    assert "+ Thêm người dùng" in users.text
    admin_row = re.search(r"<td[^>]*>admin</td>.*?</tr>", users.text, re.S)
    assert admin_row and "Ngừng dùng</button>" not in admin_row.group(0), "không tự ngừng dùng"
    assert "Quản trị hệ thống" in admin_row.group(0) and ">admin<" in admin_row.group(0)

    form = web.get("/master-data?res=users&new=1", cookies=admin)
    assert 'type="password" name="temp_password"' in form.text
    assert 'name="status"' not in form.text, "trạng thái chỉ hiện khi sửa"
    warehouse = re.search(
        r'name="primary_warehouse_id".*?<option value="([0-9a-f-]{36})"', form.text, re.S
    )
    assert warehouse

    base = {
        "username": new_username,
        "full_name": "Nhân Viên Web",
        "role_code": "nv-soan",
        "primary_warehouse_id": warehouse.group(1),
    }
    short = web.post(
        "/master-data/users/create",
        data={**base, "temp_password": "ngan"},
        cookies=admin,
        headers=ORIGIN,
    )
    assert short.status_code == 400 and "cần tối thiểu 8 ký tự" in short.text
    assert 'value="ngan"' not in short.text, "không hiện lại mật khẩu đã gõ"

    created = web.post(
        "/master-data/users/create",
        data={**base, "temp_password": "TamThoi@2026"},
        cookies=admin,
        headers=ORIGIN,
    )
    assert created.status_code == 200
    assert f"Đã thêm người dùng {new_username}." in created.text
    assert "Soạn hàng" in created.text
    uid = _user_id(new_username)

    edit = web.get(f"/master-data?res=users&edit={uid}", cookies=admin)
    assert (
        'name="status"' in edit.text
        and 'name="temp_password"' not in edit.text.split("reset-password")[0]
    )
    assert "Đặt lại mật khẩu" in edit.text
    updated = web.post(
        f"/master-data/users/{uid}/update",
        data={
            "_code": new_username,
            "full_name": "Nhân Viên Web",
            "role_code": "nv-kiemke",
            "primary_warehouse_id": warehouse.group(1),
            "status": "ACTIVE",
            "email": "",
            "phone": "",
        },
        cookies=admin,
        headers=ORIGIN,
    )
    assert updated.status_code == 200 and "Kiểm kê" in updated.text

    reset = web.post(
        f"/master-data/users/{uid}/reset-password",
        data={"_code": new_username, "temp_password": "DatLai@2026"},
        cookies=admin,
        headers=ORIGIN,
    )
    assert reset.status_code == 200 and "Đã đặt lại mật khẩu" in reset.text

    # người dùng mới: đăng nhập bằng mật khẩu tạm thì mọi trang dẫn về trang đổi mật khẩu
    login = web.post(
        "/login",
        data={"username": new_username, "password": "DatLai@2026"},
        headers=ORIGIN,
        follow_redirects=False,
    )
    assert login.status_code == 303 and login.headers["location"] == "/change-password"
    staff = {"abest_session": login.cookies.get("abest_session") or ""}
    blocked = web.get("/inventory", cookies=staff, follow_redirects=False)
    assert blocked.status_code == 303 and blocked.headers["location"] == "/change-password"
    mismatch = web.post(
        "/change-password",
        data={
            "old_password": "DatLai@2026",
            "new_password": "MoiDoi@2026",
            "confirm_password": "x",
        },
        cookies=staff,
        headers=ORIGIN,
    )
    assert mismatch.status_code == 400 and "không khớp" in mismatch.text
    changed = web.post(
        "/change-password",
        data={
            "old_password": "DatLai@2026",
            "new_password": "MoiDoi@2026",
            "confirm_password": "MoiDoi@2026",
        },
        cookies=staff,
        headers=ORIGIN,
        follow_redirects=False,
    )
    assert changed.status_code == 303 and changed.headers["location"] != "/change-password"
    home = web.get(changed.headers["location"], cookies=staff, follow_redirects=False)
    assert home.status_code == 200, "đổi xong thì vào được trang làm việc"

    admin = _login(web, "admin")  # client giữ cookie phiên mới nhất, đăng nhập lại admin
    stopped = web.post(
        f"/master-data/users/{uid}/deactivate",
        data={"_code": new_username},
        cookies=admin,
        headers=ORIGIN,
    )
    assert (
        stopped.status_code == 200 and f"Đã ngừng dùng người dùng {new_username}." in stopped.text
    )


def test_build_payload_create_and_update_rules() -> None:
    payload, _, errors = build_payload(
        "skus",
        {
            "sku_code": "S1",
            "sku_name": "Tên",
            "base_uom": "PCS",
            "unit_cost": "",
            "unit_weight_kg": "",
        },
        "create",
    )
    assert not errors
    assert "unit_cost" not in payload and "unit_weight_kg" not in payload
    assert payload["is_lot_tracked"] is False and payload["sku_code"] == "S1"

    payload, _, errors = build_payload(
        "skus",
        {"sku_code": "S1", "sku_name": "", "unit_cost": "", "unit_weight_kg": "", "base_uom": "KG"},
        "update",
    )
    assert not errors
    assert "sku_code" not in payload, "mã SKU không gửi khi sửa"
    assert "sku_name" not in payload and "unit_cost" not in payload
    assert payload["unit_weight_kg"] is None and payload["base_uom"] == "KG"

    _, _, errors = build_payload(
        "box-types", {"box_code": "B", "box_name": "B", "length_cm": "abc"}, "create"
    )
    assert "«Dài (cm)» phải là số." in errors and "Chưa nhập «Rộng (cm)»." in errors

    assert input_value("12.5000") == "12.5" and input_value("0.0000") == "0"
    assert input_value(None) == "" and input_value(True) == "on"
