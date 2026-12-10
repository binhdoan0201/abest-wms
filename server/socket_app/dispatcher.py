"""Bộ phân loại lệnh: nhận gói tin đã mở, gọi đúng hàm xử lý nghiệp vụ, đóng gói kết quả.

Mỗi lệnh trong ``commands.py`` trỏ tới một hàm xử lý có sẵn của các phân hệ (cùng hàm mà
bộ test 261 ca đã kiểm). Bộ phân loại gọi thẳng hàm đó như một hàm Python, không qua HTTP:

1. Mở một phiên CSDL cho gói tin (commit khi xử lý xong, rollback khi lỗi).
2. Xác thực token (JWT) gắn với kết nối, đọc lại trạng thái, vai trò, quyền từ CSDL.
3. Kiểm tra quyền của lệnh (``require_permission``), admin bị chặn khỏi nghiệp vụ kho.
4. Kiểm dữ liệu vào theo schema Pydantic của phân hệ, đổi kiểu (UUID, số, ngày).
5. Gọi hàm, đổi kết quả sang JSON, trả mã trạng thái và mã lỗi như đặc tả.
"""

from __future__ import annotations

import inspect
import json
import logging
import time
import types
import typing
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from fastapi import params as fastapi_params
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, TypeAdapter, ValidationError
from pydantic_core import PydanticUndefined
from sqlalchemy.orm import Session
from starlette.requests import Request
from starlette.responses import Response

from netproto import PROTOCOL_VERSION, Packet
from server.app.core.database import SessionLocal, get_db
from server.app.core.exceptions import BusinessError
from server.app.core.rbac import UserContext, get_current_user
from server.app.core.responses import error_response, request_id_ctx

logger = logging.getLogger("socket_server.dispatcher")

Handler = Callable[..., Any]


@dataclass(frozen=True)
class Command:
    """Một lệnh của giao thức.

    ``handler`` là hàm xử lý cố định; ``select`` chọn hàm theo dữ liệu gói tin (dùng cho
    danh mục Dữ liệu nguồn: một lệnh ``MD_LIST`` phục vụ 11 danh mục qua ``data.resource``).
    ``file_body``: nội dung file kèm gói tin (JSON) được dùng làm thân yêu cầu.
    """

    name: str
    group: str
    summary: str
    handler: Handler | None = None
    select: Callable[[dict[str, Any]], Handler] | None = None
    file_body: bool = False
    status_code: int = 200

    def resolve(self, data: dict[str, Any]) -> Handler:
        if self.handler is not None:
            return self.handler
        assert self.select is not None
        return self.select(data)


@dataclass
class ConnectionState:
    """Trạng thái của một kết nối: địa chỉ client và phiên đăng nhập gắn với kết nối."""

    peer: tuple[str, int]
    token: str | None = None
    username: str | None = None
    packets: int = 0


@dataclass
class Reply:
    """Kết quả xử lý một gói tin, kèm thông tin để ghi nhật ký."""

    header: dict[str, Any]
    file_name: str | None = None
    file_bytes: bytes | None = None
    elapsed_ms: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)


class _Address(typing.NamedTuple):
    host: str
    port: int


class SocketRequest:
    """Thay cho ``Request`` của web ở vài hàm xử lý: chỉ cần IP client và tham số lọc."""

    def __init__(self, peer: tuple[str, int], params: dict[str, Any]) -> None:
        self.client = _Address(peer[0], peer[1])
        self.query_params = {k: str(v) for k, v in params.items() if v is not None}


def _error(
    status: int, code: str, message: str, details: dict[str, Any] | None = None
) -> tuple[int, dict[str, Any]]:
    return status, error_response(code=code, message=message, details=details)


def _model_type(annotation: Any) -> type[BaseModel] | None:
    """Trả về lớp Pydantic nếu tham số là thân yêu cầu (``Model`` hoặc ``Model | None``)."""
    candidates = [annotation]
    if typing.get_origin(annotation) in (typing.Union, types.UnionType):
        candidates = [a for a in typing.get_args(annotation) if a is not type(None)]
    for cand in candidates:
        if inspect.isclass(cand) and issubclass(cand, BaseModel):
            return cand
    return None


def _is_permission_checker(dep: Any) -> bool:
    return getattr(dep, "__name__", "") == "permission_checker"


class Dispatcher:
    """Tra bảng lệnh và gọi hàm xử lý cho từng gói tin."""

    def __init__(self, commands: list[Command]) -> None:
        self.commands: dict[str, Command] = {}
        for cmd in commands:
            if cmd.name in self.commands:
                raise ValueError(f"Trùng tên lệnh {cmd.name}")
            self.commands[cmd.name] = cmd
        self._hints: dict[Handler, dict[str, Any]] = {}

    # ------------------------------------------------------------------ gói tin -> gói tin
    def handle(self, packet: Packet, conn: ConnectionState) -> Reply:
        started = time.perf_counter()
        header = packet.header
        name = str(header.get("cmd") or "").strip().upper()
        req_id = header.get("id")
        rid_token = request_id_ctx.set(str(uuid.uuid4()))
        extra: dict[str, Any] = {}
        try:
            if header.get("v", PROTOCOL_VERSION) != PROTOCOL_VERSION:
                status, content = _error(
                    400,
                    "PROTOCOL_VERSION",
                    f"Server dùng giao thức phiên bản {PROTOCOL_VERSION}",
                )
            else:
                status, content = self._dispatch(name, header, packet, conn, extra)
        except Exception:  # lỗi ngoài dự kiến: không làm sập luồng phục vụ client
            logger.exception("Lỗi khi xử lý lệnh %s", name)
            status, content = _error(
                500,
                "INTERNAL_SERVER_ERROR",
                "Đã xảy ra lỗi nội bộ hệ thống, vui lòng thử lại sau",
            )
        finally:
            request_id_ctx.reset(rid_token)
        reply_header = {
            "v": PROTOCOL_VERSION,
            "id": req_id,
            "cmd": name,
            "ok": status < 400,
            "status": status,
            **content,
        }
        return Reply(
            header=reply_header,
            elapsed_ms=(time.perf_counter() - started) * 1000,
            extra=extra,
        )

    def _dispatch(
        self,
        name: str,
        header: dict[str, Any],
        packet: Packet,
        conn: ConnectionState,
        extra: dict[str, Any],
    ) -> tuple[int, dict[str, Any]]:
        data = header.get("data") or {}
        if not isinstance(data, dict):
            return _error(422, "VALIDATION_ERROR", 'Khóa "data" phải là một đối tượng JSON')

        # Lệnh của chính tầng socket (không cần CSDL)
        if name == "PING":
            return 200, {"data": {"pong": True, "server_time": time.time()}}
        if name == "HELP":
            return 200, {"data": self.describe()}
        if name == "LOGOUT":
            conn.token, conn.username = None, None
            return 200, {"data": {"logged_out": True}}

        cmd = self.commands.get(name)
        if cmd is None:
            return _error(
                404, "UNKNOWN_COMMAND", f"Server không có lệnh `{name}`. Gửi HELP để xem danh sách"
            )

        token = header.get("token") or conn.token
        body = data.get("body")
        if cmd.file_body and packet.file_bytes is not None:
            try:
                body = json.loads(packet.file_bytes.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                return _error(
                    422, "VALIDATION_ERROR", f"File {packet.file_name} không phải JSON: {exc}"
                )
            extra["file"] = f"{packet.file_name} ({len(packet.file_bytes)} B)"

        status, content = self._invoke(cmd, data, body, token, conn, extra)
        if name == "LOGIN" and status == 200:
            conn.token = content["data"]["access_token"]
            conn.username = content["data"]["user"]["username"]
        return status, content

    # ------------------------------------------------------------------ gọi hàm xử lý
    def _invoke(
        self,
        cmd: Command,
        data: dict[str, Any],
        body: Any,
        token: str | None,
        conn: ConnectionState,
        extra: dict[str, Any],
    ) -> tuple[int, dict[str, Any]]:
        try:
            handler = cmd.resolve(data)
        except BusinessError as exc:
            return _error(exc.http_status, exc.code, exc.message, exc.details)

        db: Session = SessionLocal()
        try:
            try:
                kwargs = self._bind(handler, data, body, token, conn, db, extra)
                result = handler(**kwargs)
            except BusinessError as exc:
                db.rollback()
                return _error(exc.http_status, exc.code, exc.message, exc.details)
            except ValidationError as exc:
                db.rollback()
                errors = [
                    f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" if e["loc"] else e["msg"]
                    for e in exc.errors()
                ]
                return _error(
                    422,
                    "VALIDATION_ERROR",
                    "Dữ liệu yêu cầu không hợp lệ hoặc thiếu trường bắt buộc",
                    {"errors": errors},
                )
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

        if isinstance(result, Response):
            return result.status_code, json.loads(bytes(result.body))
        return cmd.status_code, jsonable_encoder(result)

    def _type_hints(self, handler: Handler) -> dict[str, Any]:
        if handler not in self._hints:
            self._hints[handler] = typing.get_type_hints(handler)
        return self._hints[handler]

    def _bind(
        self,
        handler: Handler,
        data: dict[str, Any],
        body: Any,
        token: str | None,
        conn: ConnectionState,
        db: Session,
        extra: dict[str, Any],
    ) -> dict[str, Any]:
        """Dựng đối số cho hàm xử lý từ dữ liệu gói tin, đúng như phía web dựng."""
        hints = self._type_hints(handler)
        user: UserContext | None = None

        def current_user() -> UserContext:
            nonlocal user
            if user is None:
                user = get_current_user(
                    authorization=f"Bearer {token}" if token else None,
                    db=db,
                )
                extra["user"] = user.username
            return user

        kwargs: dict[str, Any] = {}
        for name, param in inspect.signature(handler).parameters.items():
            annotation = hints.get(name, Any)
            default = param.default

            if isinstance(default, fastapi_params.Depends):
                dep = default.dependency
                if dep is None:
                    raise RuntimeError(f"Phụ thuộc rỗng ở {handler.__name__}")
                if dep is get_db:
                    kwargs[name] = db
                elif dep is get_current_user:
                    kwargs[name] = current_user()
                elif _is_permission_checker(dep):
                    kwargs[name] = dep(user=current_user())
                else:
                    raise RuntimeError(f"Chưa hỗ trợ phụ thuộc {dep!r} của {handler.__name__}")
                continue

            if annotation is Request:
                params = {k: v for k, v in data.items() if k not in ("body", "resource")}
                kwargs[name] = SocketRequest(conn.peer, params)
                continue

            model = _model_type(annotation)
            if model is not None and not isinstance(default, fastapi_params.Param):
                if body is None and default is inspect.Parameter.empty:
                    body = {}
                kwargs[name] = TypeAdapter(annotation).validate_python(body)
                continue

            alias = default.alias if isinstance(default, fastapi_params.Param) else None
            key = alias if alias and alias in data else name
            if key in data:
                kwargs[name] = TypeAdapter(annotation).validate_python(data[key])
                continue
            fallback = default.default if isinstance(default, fastapi_params.Param) else default
            if fallback is inspect.Parameter.empty or fallback is PydanticUndefined:
                raise BusinessError(
                    code="VALIDATION_ERROR",
                    message=f"Thiếu tham số bắt buộc `{name}` trong data",
                    http_status=422,
                    details={"errors": [f"{name}: thiếu tham số"]},
                )
            kwargs[name] = fallback
        return kwargs

    # ------------------------------------------------------------------ danh sách lệnh
    def describe(self) -> list[dict[str, Any]]:
        builtins = [
            {"cmd": "PING", "group": "Hệ thống", "summary": "Kiểm tra kết nối"},
            {"cmd": "HELP", "group": "Hệ thống", "summary": "Danh sách lệnh server hỗ trợ"},
            {"cmd": "LOGOUT", "group": "Hệ thống", "summary": "Đăng xuất khỏi kết nối"},
        ]
        return builtins + [
            {
                "cmd": c.name,
                "group": c.group,
                "summary": c.summary,
                **({"file": True} if c.file_body else {}),
            }
            for c in self.commands.values()
        ]
