"""HTTP Client kết nối từ Web Client tới Backend Server API."""

import threading
from typing import Any

import httpx

from client.app.core.config import get_client_settings

settings = get_client_settings()


class ClientApiError(Exception):
    """Lỗi phản hồi từ Backend Server API."""

    def __init__(
        self,
        code: str,
        message: str,
        http_status: int,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(f"[{http_status}] {code}: {message}")
        self.code = code
        self.message = message
        self.http_status = http_status
        self.details = details or {}


class ApiClient:
    """Lớp giao tiếp HTTP Client với Backend Server API theo chuẩn phong bì ABEST WMS."""

    backend_app: Any = None  # Cấu hình trong test để gọi trực tiếp in-memory backend

    def __init__(
        self,
        token: str | None = None,
        base_url: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self.token = token
        effective_base = base_url if base_url is not None else get_client_settings().SERVER_API_URL
        self.base_url = effective_base.rstrip("/")
        self.timeout = timeout

    def _get_headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _get_client(self) -> Any:
        if self.backend_app is not None:
            from starlette.testclient import TestClient

            return TestClient(self.backend_app, base_url=self.base_url)
        return _shared_http_client()

    def _request(
        self,
        method: str,
        path: str,
        json_data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}/{path.lstrip('/')}"
        client = self._get_client()
        kwargs: dict[str, Any] = {"params": params, "headers": self._get_headers()}
        if json_data is not None:
            kwargs["json"] = json_data
        if client is not _SHARED["client"]:
            try:
                return self._handle_response(client.request(method, url, **kwargs))
            finally:
                client.close()
        if client is None:
            raise RuntimeError("HTTP client chưa được khởi tạo")
        resp = client.request(method, url, timeout=self.timeout, **kwargs)
        return self._handle_response(resp)

    def _handle_response(self, response: httpx.Response) -> dict[str, Any]:
        try:
            raw_payload = response.json()
            payload: dict[str, Any] = raw_payload if isinstance(raw_payload, dict) else {}
        except Exception:
            payload = {}

        if response.status_code >= 400:
            error_data = payload.get("error", {})
            code = error_data.get("code", f"HTTP_{response.status_code}")
            message = error_data.get("message", response.text or "Lỗi giao tiếp máy chủ")
            details = error_data.get("details", {})
            raise ClientApiError(
                code=code,
                message=message,
                http_status=response.status_code,
                details=details,
            )

        return payload

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Gửi GET request tới Backend Server."""
        return self._request("GET", path, params=params)

    def post(
        self,
        path: str,
        json_data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Gửi POST request tới Backend Server."""
        return self._request("POST", path, json_data=json_data, params=params)

    def put(
        self,
        path: str,
        json_data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Gửi PUT request tới Backend Server."""
        return self._request("PUT", path, json_data=json_data, params=params)

    def patch(
        self,
        path: str,
        json_data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Gửi PATCH request tới Backend Server."""
        return self._request("PATCH", path, json_data=json_data, params=params)

    def delete(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """Gửi DELETE request tới Backend Server."""
        return self._request("DELETE", path, params=params)


# Một kết nối HTTP dùng chung cho cả tiến trình: tạo `httpx.Client` mới mỗi lần gọi tốn
# 0,16-0,26 giây (nạp chứng chỉ SSL, mở kết nối mới), mỗi trang gọi API 3-5 lần nên chậm rõ.
# `httpx.Client` an toàn khi dùng từ nhiều luồng; giữ kết nối sống (keep-alive) tới server.
_SHARED: dict[str, httpx.Client | None] = {"client": None}
_SHARED_LOCK = threading.Lock()


def _shared_http_client() -> httpx.Client:
    client = _SHARED["client"]
    if client is None or client.is_closed:
        with _SHARED_LOCK:
            client = _SHARED["client"]
            if client is None or client.is_closed:
                client = httpx.Client(
                    limits=httpx.Limits(max_connections=50, max_keepalive_connections=20)
                )
                _SHARED["client"] = client
    return client
