"""ABEST WMS - Middleware Request ID của bản web (FastAPI)."""

import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from server.app.core.responses import request_id_ctx


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Middleware gắn X-Request-ID vào context và response header."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        header_request_id = request.headers.get("X-Request-ID")
        req_id = header_request_id if header_request_id else str(uuid.uuid4())
        token = request_id_ctx.set(req_id)

        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_ctx.reset(token)
