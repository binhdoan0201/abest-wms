"""Khóa tài khoản khi sai mật khẩu liên tiếp, và nhật ký đăng nhập thất bại, qua web và socket.

Mỗi test dùng một tài khoản tạm (chép từ `nv_kiemke`, mật khẩu demo) để không khóa tài khoản seed
mà các test khác cần. Ngưỡng lấy từ cấu hình server (`MAX_FAILED_LOGIN_ATTEMPTS`, mặc định 5).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from netproto.client import SocketClient
from server.app.core.config import get_settings
from server.app.core.database import SessionLocal
from server.app.main import app
from server.tests.socket_support import running_socket_server

PASSWORD = "Demo@123456"
MAX = get_settings().MAX_FAILED_LOGIN_ATTEMPTS
client = TestClient(app)


@pytest.fixture
def temp_user() -> str:
    username = f"khoa_{uuid.uuid4().hex[:8]}"
    with SessionLocal() as db:
        db.execute(
            text(
                """
                INSERT INTO users (username, full_name, auth_provider, password_hash,
                                   primary_warehouse_id, primary_role_id, primary_stage)
                SELECT :u, 'Tài khoản thử khóa', 'LOCAL_SEASONAL', password_hash,
                       primary_warehouse_id, primary_role_id, primary_stage
                FROM users WHERE username = 'nv_kiemke'
                """
            ),
            {"u": username},
        )
        db.commit()
    return username


@pytest.fixture(scope="module")
def addr() -> Iterator[tuple[str, int]]:
    with running_socket_server() as address:
        yield address


def _state(username: str) -> tuple[str, int]:
    with SessionLocal() as db:
        row = db.execute(
            text("SELECT status::text, failed_login_attempts FROM users WHERE username = :u"),
            {"u": username},
        ).one()
    return str(row[0]), int(row[1])


def _audits(username: str) -> list[tuple[str, dict[str, Any] | None, str | None]]:
    """(action_code, new_values, ip) các dòng nhật ký về tài khoản, cũ trước."""
    with SessionLocal() as db:
        rows = db.execute(
            text(
                """
                SELECT a.action_code, a.new_values, a.ip_address
                FROM audit_logs a
                LEFT JOIN users u ON u.user_id = a.entity_id
                WHERE u.username = :u OR a.new_values ->> 'username' = :u
                ORDER BY a.audit_id
                """
            ),
            {"u": username},
        ).all()
    return [(str(r[0]), r[1], r[2]) for r in rows]


def _web_login(username: str, password: str) -> Any:
    return client.post("/api/v1/auth/login", json={"username": username, "password": password})


def _web_token(username: str) -> dict[str, str]:
    res = _web_login(username, PASSWORD)
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['data']['access_token']}"}


def test_web_wrong_passwords_lock_account_and_are_logged(temp_user: str) -> None:
    # Sai chưa đủ ngưỡng: 401, báo số lần còn lại
    for i in range(1, MAX):
        res = _web_login(temp_user, "sai-mat-khau")
        assert res.status_code == 401
        err = res.json()["error"]
        assert err["code"] == "AUTH_INVALID_CREDENTIALS"
        assert err["details"]["remaining_attempts"] == MAX - i
        assert f"Còn {MAX - i} lần thử" in err["message"]
        assert _state(temp_user) == ("ACTIVE", i)

    # Lần sai thứ MAX: khóa luôn
    res = _web_login(temp_user, "sai-mat-khau")
    assert res.status_code == 403
    err = res.json()["error"]
    assert err["code"] == "AUTH_ACCOUNT_LOCKED"
    assert err["details"]["failed_login_attempts"] == MAX
    assert _state(temp_user) == ("LOCKED", MAX)

    # Đúng mật khẩu cũng không vào được; không tăng đếm
    res = _web_login(temp_user, PASSWORD)
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "AUTH_ACCOUNT_LOCKED"
    assert _state(temp_user) == ("LOCKED", MAX)

    logs = _audits(temp_user)
    failed = [v for code, v, _ in logs if code == "LOGIN_FAILED"]
    assert [v["reason"] for v in failed if v] == ["WRONG_PASSWORD"] * MAX + ["ACCOUNT_LOCKED"]
    assert [v["failed_login_attempts"] for v in failed[:MAX] if v] == list(range(1, MAX + 1))
    assert [code for code, _, _ in logs].count("ACCOUNT_LOCKED") == 1
    assert all(ip for _, _, ip in logs)  # có IP client

    # Admin xem nhật ký qua API; vai trò khác bị chặn
    admin = _web_token("admin")
    res = client.get(
        "/api/v1/auth/audit-logs",
        params={"username": temp_user, "action_code": "LOGIN_FAILED,ACCOUNT_LOCKED"},
        headers=admin,
    )
    assert res.status_code == 200
    rows = res.json()["data"]
    assert res.json()["meta"]["total"] == MAX + 2
    assert rows[0]["action_code"] == "LOGIN_FAILED"  # mới nhất trước: lần gõ đúng khi đã khóa
    assert {r["target_username"] for r in rows} == {temp_user}
    thukho = _web_token("thukho")
    assert client.get("/api/v1/auth/audit-logs", headers=thukho).status_code == 403

    # Admin mở khóa: đếm về 0, đăng nhập lại được
    users = client.get("/api/v1/users", params={"q": temp_user}, headers=admin).json()["data"]
    assert users[0]["status"] == "LOCKED" and users[0]["failed_login_attempts"] == MAX
    res = client.patch(
        f"/api/v1/users/{users[0]['user_id']}", json={"status": "ACTIVE"}, headers=admin
    )
    assert res.status_code == 200, res.text
    assert _state(temp_user) == ("ACTIVE", 0)
    assert _web_login(temp_user, PASSWORD).status_code == 200


def test_web_unknown_username_is_logged_without_revealing_it() -> None:
    username = f"khong_co_{uuid.uuid4().hex[:6]}"
    res = _web_login(username, "bat-ky")
    assert res.status_code == 401
    err = res.json()["error"]
    assert err["code"] == "AUTH_INVALID_CREDENTIALS"
    # giống hệt sai mật khẩu với tài khoản thật: không so phản hồi để đoán tên có tồn tại
    assert err["details"] == {"remaining_attempts": MAX - 1}
    assert f"Còn {MAX - 1} lần thử" in err["message"]
    logs = _audits(username)
    assert len(logs) == 1
    code, values, ip = logs[0]
    assert code == "LOGIN_FAILED" and ip
    assert values == {"username": username, "reason": "UNKNOWN_USER"}


def test_socket_wrong_passwords_lock_account_and_admin_unlocks(
    addr: tuple[str, int], temp_user: str
) -> None:
    with SocketClient(*addr, timeout=10) as c:
        for i in range(1, MAX):
            res = c.login(temp_user, "sai-mat-khau")
            assert res["status"] == 401
            assert res["error"]["details"]["remaining_attempts"] == MAX - i
        res = c.login(temp_user, "sai-mat-khau")
        assert res["status"] == 403 and res["error"]["code"] == "AUTH_ACCOUNT_LOCKED"
        res = c.login(temp_user, PASSWORD)
        assert res["status"] == 403 and res["error"]["code"] == "AUTH_ACCOUNT_LOCKED"
    assert _state(temp_user) == ("LOCKED", MAX)

    with SocketClient(*addr, timeout=10) as admin:
        assert admin.login("admin", PASSWORD)["ok"]
        res = admin.request("AUDIT_LIST", {"username": temp_user, "action_code": "ACCOUNT_LOCKED"})
        assert res["ok"], res
        assert [r["action_code"] for r in res["data"]] == ["ACCOUNT_LOCKED"]
        assert res["data"][0]["new_values"]["reason"] == "TOO_MANY_FAILED_LOGINS"
        res = admin.request("AUDIT_LIST", {"username": temp_user, "action_code": "LOGIN_FAILED"})
        assert res["meta"]["total"] == MAX + 1

        user = admin.request("USER_LIST", {"q": temp_user})["data"][0]
        res = admin.request(
            "USER_UPDATE", {"user_id": user["user_id"], "body": {"status": "ACTIVE"}}
        )
        assert res["ok"], res
    assert _state(temp_user) == ("ACTIVE", 0)

    with SocketClient(*addr, timeout=10) as c:
        assert c.login(temp_user, PASSWORD)["ok"]
        assert c.request("AUDIT_LIST")["error"]["code"] == "FORBIDDEN"


def test_unknown_username_counts_down_and_locks_like_a_real_account(temp_user: str) -> None:
    """Tên lạ và tài khoản thật cho cùng chuỗi phản hồi (mã, status, details) qua mọi lần thử."""
    unknown = f"khong_co_{uuid.uuid4().hex[:6]}"

    def replies(username: str) -> list[tuple[int, str, Any]]:
        out = []
        for _ in range(MAX + 1):
            res = _web_login(username, "sai-mat-khau")
            err = res.json()["error"]
            out.append((res.status_code, err["code"], err.get("details")))
        return out

    real, fake = replies(temp_user), replies(unknown)
    assert real == fake
    assert [r[0] for r in fake] == [401] * (MAX - 1) + [403, 403]
