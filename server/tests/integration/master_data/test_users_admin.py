"""Test API quản lý người dùng cho admin (A-11): tạo, sửa, khóa, ngừng dùng, đặt lại mật khẩu."""

import uuid
from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from server.app.core.database import SessionLocal
from server.app.main import app

client = TestClient(app)
PASSWORD = "Demo@123456"
WAREHOUSE_ID = "a0000000-0000-0000-0000-000000000001"
TEMP = "TamThoi@2026"


def _token(username: str, password: str = PASSWORD) -> str:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    token: str = resp.json()["data"]["access_token"]
    return token


def _hdr(username: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(username)}"}


def _login_status(username: str, password: str) -> tuple[int, dict[str, Any]]:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    return resp.status_code, resp.json()


@pytest.fixture
def new_username() -> Generator[str, None, None]:
    username = f"nv_test_{uuid.uuid4().hex[:6]}"
    yield username
    db = SessionLocal()
    try:
        uid = db.execute(
            text("SELECT user_id FROM users WHERE username = :u"), {"u": username}
        ).scalar_one_or_none()
        if uid is not None:
            # audit_logs chỉ cho INSERT: tài khoản đã đăng nhập (có log LOGIN) không xóa được,
            # nên để lại ở trạng thái INACTIVE để không nhận task, không đăng nhập được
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


def _create(admin: dict[str, str], username: str, **extra: Any) -> dict[str, Any]:
    body = {
        "username": username,
        "full_name": "Nhân Viên Thử",
        "role_code": "nv-soan",
        "primary_warehouse_id": WAREHOUSE_ID,
        "temp_password": TEMP,
        **extra,
    }
    resp = client.post("/api/v1/users", headers=admin, json=body)
    assert resp.status_code == 201, resp.text
    data: dict[str, Any] = resp.json()["data"]
    return data


def test_create_user_forces_password_change_and_derives_stage(new_username: str) -> None:
    admin = _hdr("admin")
    user = _create(admin, new_username, email=f"{new_username}@abest.test")
    assert user["primary_stage"] == "SOAN_HANG" and user["role_code"] == "nv-soan"
    assert user["must_change_password"] is True and user["status"] == "ACTIVE"
    assert "password_hash" not in user and "temp_password" not in user

    status, body = _login_status(new_username, TEMP)
    assert status == 200 and body["data"]["user"]["must_change_password"] is True
    token = body["data"]["access_token"]
    changed = client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {token}"},
        json={"old_password": TEMP, "new_password": "MoiDoi@2026"},
    )
    assert changed.status_code == 200, changed.text
    status, body = _login_status(new_username, "MoiDoi@2026")
    assert status == 200 and body["data"]["user"]["must_change_password"] is False

    detail = client.get(f"/api/v1/users/{user['user_id']}", headers=admin)
    assert detail.status_code == 200 and detail.json()["data"]["username"] == new_username


def test_create_user_validation_and_duplicates(new_username: str) -> None:
    admin = _hdr("admin")
    dup = client.post(
        "/api/v1/users",
        headers=admin,
        json={
            "username": "nv_soan",
            "full_name": "Trùng",
            "role_code": "nv-soan",
            "primary_warehouse_id": WAREHOUSE_ID,
            "temp_password": TEMP,
        },
    )
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "MASTER_DATA_DUPLICATE"
    assert dup.json()["error"]["details"]["fields"] == ["username"]

    base = {
        "username": new_username,
        "full_name": "X",
        "role_code": "nv-soan",
        "primary_warehouse_id": WAREHOUSE_ID,
        "temp_password": TEMP,
    }
    for bad in (
        {"email": "khong-phai-email"},
        {"temp_password": "ngan"},
        {"username": "Có Dấu"},
        {"role_code": "superuser"},
        {"password_hash": "x"},
    ):
        resp = client.post("/api/v1/users", headers=admin, json={**base, **bad})
        assert resp.status_code == 422, bad

    missing_wh = client.post(
        "/api/v1/users", headers=admin, json={**base, "primary_warehouse_id": str(uuid.uuid4())}
    )
    assert missing_wh.status_code == 404


def test_update_role_lock_unlock_and_deactivate(new_username: str) -> None:
    admin = _hdr("admin")
    user = _create(admin, new_username, phone="0901000000")
    uid = user["user_id"]

    updated = client.patch(
        f"/api/v1/users/{uid}",
        headers=admin,
        json={"role_code": "nv-kiemke", "full_name": "Đã Đổi", "phone": ""},
    )
    assert updated.status_code == 200, updated.text
    data = updated.json()["data"]
    assert data["role_code"] == "nv-kiemke" and data["primary_stage"] == "KIEM_KE"
    assert data["full_name"] == "Đã Đổi" and data["phone"] is None

    locked = client.patch(f"/api/v1/users/{uid}", headers=admin, json={"status": "LOCKED"})
    assert locked.status_code == 200 and locked.json()["data"]["is_active"] is False
    assert _login_status(new_username, TEMP)[0] == 403

    client.patch(f"/api/v1/users/{uid}", headers=admin, json={"status": "ACTIVE"})
    assert _login_status(new_username, TEMP)[0] == 200

    stopped = client.post(f"/api/v1/users/{uid}/deactivate", headers=admin)
    assert stopped.status_code == 200 and stopped.json()["data"]["status"] == "INACTIVE"
    assert _login_status(new_username, TEMP)[0] == 403

    for null_field in ("full_name", "role_code", "status"):
        resp = client.patch(f"/api/v1/users/{uid}", headers=admin, json={null_field: None})
        assert resp.status_code == 422, null_field


def test_reset_password_sets_temp_and_clears_failed_attempts(new_username: str) -> None:
    admin = _hdr("admin")
    user = _create(admin, new_username)
    uid = user["user_id"]
    assert _login_status(new_username, "sai-mat-khau")[0] == 401

    reset = client.post(
        f"/api/v1/users/{uid}/reset-password",
        headers=admin,
        json={"temp_password": "DatLai@2026"},
    )
    assert reset.status_code == 200 and reset.json()["data"]["must_change_password"] is True
    assert _login_status(new_username, TEMP)[0] == 401
    assert _login_status(new_username, "DatLai@2026")[0] == 200

    db = SessionLocal()
    try:
        logs = db.execute(
            text(
                "SELECT action_code, CAST(new_values AS text) FROM audit_logs "
                "WHERE entity_id = :i ORDER BY audit_id"
            ),
            {"i": uid},
        ).all()
    finally:
        db.close()
    actions = [row[0] for row in logs]
    assert "USER_CREATE" in actions and "USER_RESET_PASSWORD" in actions
    assert all("DatLai" not in (row[1] or "") and "$2b$" not in (row[1] or "") for row in logs)


def test_admin_cannot_lock_or_demote_self_and_staff_cannot_write() -> None:
    admin = _hdr("admin")
    db = SessionLocal()
    try:
        admin_id = str(
            db.execute(text("SELECT user_id FROM users WHERE username = 'admin'")).scalar_one()
        )
    finally:
        db.close()

    for path, body in (
        (f"/api/v1/users/{admin_id}/deactivate", None),
        (f"/api/v1/users/{admin_id}", {"status": "LOCKED"}),
        (f"/api/v1/users/{admin_id}", {"role_code": "quanly"}),
    ):
        if body is None:
            resp = client.post(path, headers=admin)
        else:
            resp = client.patch(path, headers=admin, json=body)
        assert resp.status_code == 409, path
        assert resp.json()["error"]["code"] == "MASTER_DATA_SELF_CHANGE_FORBIDDEN"

    own_name = client.patch(
        f"/api/v1/users/{admin_id}", headers=admin, json={"full_name": "Quản Trị Viên Hệ Thống"}
    )
    assert own_name.status_code == 200

    thukho = _hdr("thukho")
    assert client.get(f"/api/v1/users/{admin_id}", headers=thukho).status_code == 403
    assert client.post(f"/api/v1/users/{admin_id}/deactivate", headers=thukho).status_code == 403
    assert client.get("/api/v1/roles", headers=thukho).status_code == 403
    assert client.get(f"/api/v1/users/{uuid.uuid4()}", headers=admin).status_code == 404
    assert client.get("/api/v1/users/khong-phai-uuid", headers=admin).status_code == 404


def test_list_roles_for_admin() -> None:
    resp = client.get("/api/v1/roles", headers=_hdr("admin"))
    assert resp.status_code == 200
    codes = [r["role_code"] for r in resp.json()["data"]]
    assert len(codes) == 9 and "nv-soan" in codes and "admin" in codes


def test_locking_account_blocks_existing_token_immediately(new_username: str) -> None:
    """Khóa, ngừng dùng có hiệu lực ngay với token đã cấp; đổi vai trò đổi quyền ngay."""
    admin = _hdr("admin")
    user = _create(admin, new_username, role_code="thukho")
    uid = user["user_id"]
    staff = {"Authorization": f"Bearer {_token(new_username, TEMP)}"}
    assert client.get("/api/v1/auth/me", headers=staff).status_code == 200
    assert client.get("/api/v1/approvals", headers=staff).status_code == 200

    client.patch(f"/api/v1/users/{uid}", headers=admin, json={"role_code": "nv-cat"})
    assert (
        client.get("/api/v1/approvals", headers=staff).status_code == 403
    ), "quyền theo vai trò mới"

    client.patch(f"/api/v1/users/{uid}", headers=admin, json={"status": "LOCKED"})
    locked = client.get("/api/v1/auth/me", headers=staff)
    assert locked.status_code == 401 and locked.json()["error"]["code"] == "AUTH_ACCOUNT_LOCKED"

    client.patch(f"/api/v1/users/{uid}", headers=admin, json={"status": "ACTIVE"})
    assert client.get("/api/v1/auth/me", headers=staff).status_code == 200
