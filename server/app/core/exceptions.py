"""ABEST WMS - Bộ xử lý ngoại lệ của bản web (FastAPI).

``BusinessError``, ``translate_db_error`` nằm ở ``errors.py`` (thuần Python); file này chỉ đăng
ký cách bản web đổi chúng thành phản hồi.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.responses import JSONResponse

from server.app.core.errors import BusinessError, translate_db_error
from server.app.core.responses import error_response

__all__ = ["BusinessError", "register_exception_handlers", "translate_db_error"]

logger = logging.getLogger("server.exceptions")


def register_exception_handlers(app: FastAPI) -> None:
    """Đăng ký các exception handler tập trung cho FastAPI app."""

    @app.exception_handler(BusinessError)
    async def business_error_handler(request: Request, exc: BusinessError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content=error_response(
                code=exc.code,
                message=exc.message,
                details=exc.details,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Chuyển đổi định dạng lỗi pydantic thành JSON an toàn
        details = {"errors": [err.get("msg", str(err)) for err in exc.errors()]}
        return JSONResponse(
            status_code=422,
            content=error_response(
                code="VALIDATION_ERROR",
                message="Dữ liệu yêu cầu không hợp lệ hoặc thiếu trường bắt buộc",
                details=details,
            ),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", exc)
        return JSONResponse(
            status_code=500,
            content=error_response(
                code="INTERNAL_SERVER_ERROR",
                message="Đã xảy ra lỗi nội bộ hệ thống, vui lòng thử lại sau",
                details={},
            ),
        )
