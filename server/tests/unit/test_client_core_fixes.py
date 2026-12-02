"""Test khung client: htmx hiện trang lỗi của form boost, lỗi đăng nhập hiện một lần,
ApiClient dùng chung kết nối, trang tồn kho không giả «không có dữ liệu» khi API lỗi."""

from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from client.app.core.api_client import ApiClient, ClientApiError, _shared_http_client
from client.app.main import app as client_app
from client.app.modules.inventory import views as inventory_views
from server.app.main import app as backend_app

ORIGIN = {"Origin": "http://localhost:3000"}
BOOSTED = {**ORIGIN, "HX-Request": "true", "HX-Boosted": "true"}


@pytest.fixture
def web() -> Generator[TestClient, None, None]:
    original = ApiClient.backend_app
    ApiClient.backend_app = backend_app
    yield TestClient(client_app, base_url="http://localhost:3000")
    ApiClient.backend_app = original


def test_layout_lets_htmx_show_error_pages_of_boosted_forms(web: TestClient) -> None:
    page = web.get("/login")
    assert 'hx-boost="true"' in page.text
    assert "htmx:beforeSwap" in page.text and "shouldSwap = true" in page.text


def test_wrong_login_shows_error_once_and_keeps_url(web: TestClient) -> None:
    resp = web.post(
        "/login",
        data={"username": "thukho", "password": "sai-mat-khau"},
        headers=BOOSTED,
        follow_redirects=False,
    )
    assert resp.status_code == 401
    assert resp.headers.get("HX-Push-Url") == "false"
    assert resp.text.count("Tài khoản hoặc mật khẩu không chính xác") == 1
    assert "AUTH_INVALID_CREDENTIALS" in resp.text


def test_successful_boosted_request_keeps_default_push(web: TestClient) -> None:
    resp = web.get("/login", headers=BOOSTED)
    assert resp.status_code == 200 and "HX-Push-Url" not in resp.headers


def test_api_client_reuses_one_http_connection_pool() -> None:
    original = ApiClient.backend_app
    ApiClient.backend_app = None
    try:
        first = ApiClient(token="a")._get_client()
        second = ApiClient(token="b")._get_client()
    finally:
        ApiClient.backend_app = original
    assert first is second is _shared_http_client()
    assert not first.is_closed


class _FailingApi:
    def __init__(self, status: int) -> None:
        self.status = status

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        raise ClientApiError(code=f"E{self.status}", message="lỗi", http_status=self.status)


def test_inventory_lookup_hides_only_permission_errors() -> None:
    assert inventory_views._safe_get(_FailingApi(403), "/lots") == []  # type: ignore[arg-type]
    with pytest.raises(ClientApiError):
        inventory_views._safe_get(_FailingApi(500), "/lots")  # type: ignore[arg-type]


def test_layout_serves_tailwind_and_htmx_locally(web: TestClient) -> None:
    """Demo chạy được khi mất mạng: không tải script từ CDN."""
    page = web.get("/login")
    for cdn in ("cdn.tailwindcss.com", "unpkg.com", "jsdelivr"):
        assert cdn not in page.text
    for path in ("/static/vendor/tailwindcss-3.4.16.js", "/static/vendor/htmx-2.0.4.min.js"):
        assert f'src="{path}"' in page.text
        asset = web.get(path)
        assert asset.status_code == 200 and len(asset.content) > 10_000, path
        assert "javascript" in asset.headers["content-type"]
