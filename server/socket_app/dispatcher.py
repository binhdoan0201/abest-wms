"""Bộ phân loại lệnh: nhận gói tin đã mở, gọi đúng hàm xử lý nghiệp vụ, đóng gói kết quả.

Với mỗi gói tin lệnh:

1. Tra bảng lệnh theo ``cmd``; lệnh của chính tầng socket (PING, HELP, LOGOUT) trả lời ngay.
2. Mở một phiên CSDL cho gói tin (commit khi xử lý xong, rollback khi lỗi).
3. Xác thực phiên đăng nhập gắn với kết nối (token cấp khi LOGIN), đọc lại trạng thái, vai trò,
   quyền từ CSDL; kiểm quyền của lệnh (admin bị chặn khỏi nghiệp vụ kho).
4. Gọi hàm xử lý của phân hệ (``handlers/``); hàm này kiểm dữ liệu vào theo schema Pydantic rồi
   gọi thẳng tầng nghiệp vụ (service), cùng tầng mà bộ test của dự án đã kiểm.
5. Đổi kết quả sang JSON, trả mã trạng thái và mã lỗi như đặc tả.
"""

from __future__ import annotations

import json
import logging
import time
import traceback
import uuid
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError

from netproto import PROTOCOL_VERSION, Packet
from server.app.core.database import SessionLocal
from server.app.core.errors import BusinessError
from server.app.core.rbac import check_permission
from server.app.core.responses import error_response, request_id_ctx, success_response
from server.socket_app.context import Ctx, Out, Page, to_jsonable
from server.socket_app.registry import Command

logger = logging.getLogger("socket_server.dispatcher")

BUILTIN_COMMANDS: tuple[dict[str, str], ...] = (
    {"cmd": "PING", "group": "Hệ thống", "summary": "Kiểm tra kết nối"},
    {"cmd": "HELP", "group": "Hệ thống", "summary": "Danh sách lệnh server hỗ trợ"},
    {"cmd": "LOGOUT", "group": "Hệ thống", "summary": "Đăng xuất khỏi kết nối"},
)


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


def db_unavailable(exc: BaseException) -> bool:
    """Lỗi do không nói chuyện được với PostgreSQL (CSDL tắt, mất mạng, bị ngắt giữa chừng).

    Lỗi kết nối của psycopg không có mã SQLSTATE; lỗi khác cùng loại OperationalError như
    deadlock (40P01) hay hết thời gian câu lệnh (57014) có mã, nên vẫn là 500 như cũ.
    """
    if isinstance(exc, DBAPIError) and exc.connection_invalidated:
        return True
    if isinstance(exc, (OperationalError, InterfaceError)):
        return getattr(exc.orig, "sqlstate", None) is None
    return False


def _error(
    status: int, code: str, message: str, details: dict[str, Any] | None = None
) -> tuple[int, dict[str, Any]]:
    return status, error_response(code=code, message=message, details=details)


_VI_MESSAGES: dict[str, str] = {
    "missing": "thiếu trường bắt buộc",
    "greater_than": "phải lớn hơn {gt}",
    "greater_than_equal": "phải lớn hơn hoặc bằng {ge}",
    "less_than": "phải nhỏ hơn {lt}",
    "less_than_equal": "phải nhỏ hơn hoặc bằng {le}",
    "string_too_short": "phải có ít nhất {min_length} ký tự",
    "string_too_long": "tối đa {max_length} ký tự",
    "too_short": "phải có ít nhất {min_length} phần tử",
    "uuid_parsing": "không phải mã UUID hợp lệ",
    "uuid_type": "không phải mã UUID hợp lệ",
    "int_parsing": "phải là số nguyên",
    "int_type": "phải là số nguyên",
    "decimal_parsing": "phải là số",
    "float_parsing": "phải là số",
    "bool_parsing": "phải là true hoặc false",
    "date_from_datetime_parsing": "không phải ngày hợp lệ",
    "date_parsing": "không phải ngày hợp lệ",
    "datetime_parsing": "không phải ngày giờ hợp lệ",
    "literal_error": "chỉ nhận một trong các giá trị {expected}",
    "enum": "chỉ nhận một trong các giá trị {expected}",
    "extra_forbidden": "trường không được phép",
    "string_type": "phải là chuỗi",
    "list_type": "phải là danh sách",
    "dict_type": "phải là đối tượng JSON",
    "model_type": "phải là đối tượng JSON",
}


def _vi_message(e: Any) -> str:
    """Thông báo tiếng Việt cho một lỗi pydantic; loại chưa dịch thì giữ thông báo gốc."""
    template = _VI_MESSAGES.get(str(e.get("type")))
    if template is None:
        return str(e["msg"])
    try:
        return template.format(**(e.get("ctx") or {}))
    except (KeyError, IndexError):
        return str(e["msg"])


def _validation_error(exc: ValidationError) -> tuple[int, dict[str, Any]]:
    errors = [
        f"{'.'.join(str(p) for p in e['loc'])}: {_vi_message(e)}" if e["loc"] else _vi_message(e)
        for e in exc.errors()
    ]
    return _error(
        422,
        "VALIDATION_ERROR",
        "Dữ liệu yêu cầu không hợp lệ hoặc thiếu trường bắt buộc",
        {"errors": errors},
    )


def _content(cmd: Command, result: Any) -> tuple[int, dict[str, Any]]:
    """Kết quả của hàm xử lý → (mã trạng thái, nội dung gói trả về)."""
    if isinstance(result, Out):
        if result.error is not None:
            return result.status, {"error": to_jsonable(result.error)}
        return result.status, to_jsonable(success_response(data=result.data))
    if isinstance(result, Page):
        content = success_response(
            data=result.items, page=result.page, page_size=result.page_size, total=result.total
        )
        return cmd.status, to_jsonable(content)
    return cmd.status, to_jsonable(success_response(data=result))


class Dispatcher:
    """Tra bảng lệnh và gọi hàm xử lý cho từng gói tin."""

    def __init__(self, commands: list[Command]) -> None:
        self.commands: dict[str, Command] = {}
        for cmd in commands:
            if cmd.name in self.commands:
                raise ValueError(f"Trùng tên lệnh {cmd.name}")
            self.commands[cmd.name] = cmd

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
        except Exception as exc:  # lỗi ngoài dự kiến: không làm sập luồng phục vụ client
            if db_unavailable(exc):
                # một dòng là đủ trên console; traceback đầy đủ ở màn hình theo dõi (--gui)
                first = str(getattr(exc, "orig", exc)).strip().splitlines()[:1]
                logger.error("Mất kết nối CSDL khi xử lý lệnh %s: %s", name, "".join(first))
            else:
                logger.exception("Lỗi khi xử lý lệnh %s", name)
            # Cho màn hình server (tab "Sự cố & CSDL"): loại lỗi, thông báo, traceback đầy đủ
            extra["exception"] = {
                "type": type(exc).__name__,
                "module": type(exc).__module__,
                "message": str(exc),
                "traceback": traceback.format_exc(),
            }
            if db_unavailable(exc):
                status, content = _error(
                    503,
                    "DB_UNAVAILABLE",
                    "Máy chủ CSDL không phản hồi (mất kết nối tới PostgreSQL). Thao tác chưa được "
                    "ghi, dữ liệu không thay đổi; thử lại khi CSDL hoạt động trở lại",
                )
            else:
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

        body = data.get("body")
        if cmd.file_body and packet.file_bytes is not None:
            try:
                body = json.loads(packet.file_bytes.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                return _error(
                    422, "VALIDATION_ERROR", f"File {packet.file_name} không phải JSON: {exc}"
                )
            extra["file"] = f"{packet.file_name} ({len(packet.file_bytes)} B)"

        token = header.get("token") or conn.token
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
        db = SessionLocal()
        ctx = Ctx(db=db, peer=conn.peer, data=data, raw_body=body, token=token, log=extra)
        try:
            try:
                if not cmd.public:
                    user = ctx.user  # 401 nếu chưa đăng nhập hoặc tài khoản đã bị khóa
                    if cmd.perms:
                        ctx.access = check_permission(user, *cmd.perms)  # 403 nếu thiếu quyền
                result = cmd.handler(ctx)
                status, content = _content(cmd, result)
            except BusinessError as exc:
                db.rollback()
                return _error(exc.http_status, exc.code, exc.message, exc.details)
            except ValidationError as exc:
                db.rollback()
                return _validation_error(exc)
            db.commit()  # cả khi kết quả là lỗi có chủ đích (Out): giữ dòng nhật ký đồng bộ
            return status, content
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    # ------------------------------------------------------------------ danh sách lệnh
    def summary(self, name: str) -> str:
        """Mô tả ngắn của lệnh (để hiện trên màn hình server); lệnh lạ trả về chuỗi rỗng."""
        cmd = self.commands.get(name)
        if cmd is not None:
            return cmd.summary
        return next((b["summary"] for b in BUILTIN_COMMANDS if b["cmd"] == name), "")

    def describe(self) -> list[dict[str, Any]]:
        builtins = [dict(b) for b in BUILTIN_COMMANDS]
        return builtins + [
            {
                "cmd": c.name,
                "group": c.group,
                "summary": c.summary,
                **({"perms": list(c.perms)} if c.perms else {}),
                **({"file": True} if c.file_body else {}),
            }
            for c in self.commands.values()
        ]
