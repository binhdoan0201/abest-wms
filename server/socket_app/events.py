"""Sự kiện của socket server cho màn hình theo dõi (``python -m server.socket_app --gui``).

Server phát ra bốn loại sự kiện có cấu trúc thay vì chỉ in dòng chữ ra console:

- ``ConnectionEvent``: client kết nối, ngắt kết nối (tab "Kết nối & yêu cầu").
- ``RequestEvent``: một lượt gói tin lệnh → gói kết quả (tab "Kết nối & yêu cầu").
- ``ProblemEvent``: lỗi xử lý lệnh, lỗi CSDL, lệnh chạy chậm, gói sai khuôn dạng, client ngắt
  đột ngột (tab "Sự cố & CSDL"); kèm lời giải thích "chuyện gì xảy ra" và "nên làm gì".
- ``AuditEvent``: một thao tác nghiệp vụ đã ghi vào ``audit_logs`` và đã commit (tab "Hoạt động
  người dùng").

Mật khẩu, token trong gói tin được che trước khi đưa vào sự kiện. Không ai đăng ký nghe thì
server không dựng sự kiện (không tốn thêm gì khi chạy chế độ console).
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Union

from server.app.core.audit import add_audit_listener, remove_audit_listener
from server.app.core.logging import mask_sensitive_value

SLOW_REQUEST_MS = 1000.0


@dataclass(frozen=True)
class ConnectionEvent:
    kind: str  # "open" | "close"
    conn_no: int
    peer: tuple[str, int]
    open_count: int
    packets: int = 0
    reason: str = ""
    at: float = field(default_factory=time.time)


@dataclass(frozen=True)
class RequestEvent:
    conn_no: int
    peer: tuple[str, int]
    user: str | None
    cmd: str
    summary: str
    status: int
    ok: bool
    error_code: str | None
    error_message: str | None
    size_in: int
    size_out: int
    file: str | None
    elapsed_ms: float
    request: dict[str, Any]
    response: dict[str, Any]
    at: float = field(default_factory=time.time)


@dataclass(frozen=True)
class ProblemEvent:
    level: str  # "ERROR" | "WARNING"
    source: str  # "Xử lý lệnh" | "CSDL" | "Hiệu năng" | "Giao thức" | "Mạng" | tên logger
    title: str
    what: str  # chuyện gì xảy ra
    todo: str  # nên làm gì
    detail: str = ""  # chi tiết kỹ thuật (traceback, câu SQL...)
    cmd: str | None = None
    user: str | None = None
    peer: tuple[str, int] | None = None
    conn_no: int | None = None
    at: float = field(default_factory=time.time)


@dataclass(frozen=True)
class AuditEvent:
    audit_id: int
    action_code: str
    entity_name: str
    entity_id: str | None
    username: str | None
    full_name: str | None
    warehouse: str | None
    ip_address: str | None
    reauth_verified: bool
    delegated: bool
    old_values: Any
    new_values: Any
    at: float = field(default_factory=time.time)


ServerEvent = Union[ConnectionEvent, RequestEvent, ProblemEvent, AuditEvent]
Subscriber = Callable[[ServerEvent], None]


class EventBus:
    """Kênh phát sự kiện dùng chung giữa các luồng phục vụ client và màn hình."""

    def __init__(self) -> None:
        self._subs: list[Subscriber] = []
        self._lock = threading.Lock()

    @property
    def active(self) -> bool:
        return bool(self._subs)

    def subscribe(self, fn: Subscriber) -> Callable[[], None]:
        """Đăng ký nghe; trả về hàm hủy đăng ký. Người nghe đầu tiên bật luôn nguồn audit."""
        with self._lock:
            first = not self._subs
            self._subs.append(fn)
        if first:
            add_audit_listener(_audit_to_bus)

        def unsubscribe() -> None:
            with self._lock:
                if fn in self._subs:
                    self._subs.remove(fn)
                last = not self._subs
            if last:
                remove_audit_listener(_audit_to_bus)

        return unsubscribe

    def emit(self, event: ServerEvent) -> None:
        for fn in list(self._subs):
            try:
                fn(event)
            except Exception:  # noqa: BLE001 - lỗi màn hình không được làm rơi kết nối client
                logging.getLogger("socket_server").debug("Subscriber lỗi", exc_info=True)


bus = EventBus()


def mask(value: Any) -> Any:
    """Bản sao đã che mật khẩu, token (dùng chung bộ lọc log của server)."""
    return mask_sensitive_value(value)


def _audit_to_bus(entry: dict[str, Any]) -> None:
    at = entry.get("at")
    bus.emit(
        AuditEvent(
            audit_id=int(entry.get("audit_id") or 0),
            action_code=str(entry.get("action_code") or ""),
            entity_name=str(entry.get("entity_name") or ""),
            entity_id=str(entry["entity_id"]) if entry.get("entity_id") else None,
            username=entry.get("username"),
            full_name=entry.get("full_name"),
            warehouse=entry.get("warehouse"),
            ip_address=str(entry["ip_address"]) if entry.get("ip_address") else None,
            reauth_verified=bool(entry.get("reauth_verified")),
            delegated=bool(entry.get("delegated")),
            old_values=mask(entry.get("old_values")),
            new_values=mask(entry.get("new_values")),
            at=at.timestamp() if isinstance(at, datetime) else time.time(),
        )
    )


# ---------------------------------------------------------------------- giải thích sự cố
def explain_exception(exc_type: str, module: str, message: str) -> tuple[str, str, str]:
    """(nguồn, chuyện gì xảy ra, nên làm gì) cho một lỗi ngoài dự kiến khi xử lý lệnh."""
    low = message.lower()
    is_db = module.startswith(("sqlalchemy", "psycopg"))
    if exc_type == "OperationalError" or (
        is_db and ("connection" in low or "could not connect" in low or "refused" in low)
    ):
        return (
            "CSDL",
            "Server không gửi được truy vấn tới PostgreSQL (mất kết nối hoặc CSDL đang tắt). "
            "Client nhận mã 503 DB_UNAVAILABLE, thao tác chưa được ghi; server vẫn chạy.",
            "Kiểm tra dịch vụ PostgreSQL còn chạy (docker compose ps hoặc service postgresql "
            "status), đúng host/cổng trong .env, rồi để client thử lại.",
        )
    if exc_type == "IntegrityError":
        return (
            "CSDL",
            "Dữ liệu vi phạm ràng buộc của CSDL (trùng khóa duy nhất, sai khóa ngoại, thiếu "
            "trường bắt buộc). Giao dịch đã rollback, không có dữ liệu dở dang.",
            "Xem câu SQL trong chi tiết kỹ thuật; bổ sung kiểm tra ở tầng nghiệp vụ để trả lỗi "
            "4xx dễ hiểu thay vì 500.",
        )
    if exc_type in ("ProgrammingError", "DataError", "UndefinedTable", "UndefinedColumn"):
        return (
            "CSDL",
            "Câu SQL sai hoặc kiểu dữ liệu không khớp lược đồ CSDL.",
            "Đối chiếu database/schema.sql và các migration; CSDL có thể chưa nạp migration mới "
            "nhất (make db-reset).",
        )
    if "timeout" in low or exc_type in ("TimeoutError", "QueuePool"):
        return (
            "CSDL",
            "Hết thời gian chờ kết nối hoặc truy vấn CSDL (pool kết nối đầy hoặc truy vấn bị "
            "khóa).",
            "Xem có giao dịch nào giữ khóa lâu không; giảm số client đồng thời hoặc tăng pool.",
        )
    if is_db:
        return (
            "CSDL",
            f"CSDL báo lỗi {exc_type}. Giao dịch đã rollback.",
            "Xem chi tiết kỹ thuật để biết câu SQL và dòng mã gây lỗi.",
        )
    return (
        "Xử lý lệnh",
        f"Mã xử lý lệnh gặp lỗi ngoài dự kiến ({exc_type}). Client nhận mã 500, phần mềm "
        "client và server không bị văng.",
        "Xem traceback trong chi tiết kỹ thuật để biết dòng gây lỗi và sửa mã xử lý.",
    )


def problem_from_reply(
    *,
    cmd: str,
    user: str | None,
    peer: tuple[str, int],
    conn_no: int,
    status: int,
    elapsed_ms: float,
    extra: dict[str, Any],
) -> list[ProblemEvent]:
    """Các sự cố rút ra từ một lượt xử lý lệnh: lỗi 5xx và lệnh chạy chậm."""
    problems: list[ProblemEvent] = []
    exc = extra.get("exception")
    if status >= 500:
        exc_type = exc["type"] if exc else "Lỗi nội bộ"
        source, what, todo = explain_exception(
            exc_type, exc["module"] if exc else "", exc["message"] if exc else ""
        )
        first_line = (exc["message"] if exc else "").strip().splitlines()[:1]
        title = f"Lỗi khi xử lý lệnh {cmd}" + (f": {exc_type}" if exc else f" (mã {status})")
        problems.append(
            ProblemEvent(
                level="ERROR",
                source=source,
                title=title,
                what=what,
                todo=todo,
                detail=(exc["traceback"] if exc else "") or "\n".join(first_line),
                cmd=cmd,
                user=user,
                peer=peer,
                conn_no=conn_no,
            )
        )
    if elapsed_ms >= SLOW_REQUEST_MS:
        problems.append(
            ProblemEvent(
                level="WARNING",
                source="Hiệu năng",
                title=f"Lệnh {cmd} chạy chậm: {elapsed_ms / 1000:.1f} giây",
                what=f"Lệnh mất {elapsed_ms:.0f} ms, vượt ngưỡng {SLOW_REQUEST_MS:.0f} ms. "
                "Người dùng sẽ thấy phần mềm bị đứng trong lúc chờ.",
                todo="Kiểm tra truy vấn trong service của lệnh: thêm chỉ mục, phân trang, "
                "tránh truy vấn lặp trong vòng for.",
                cmd=cmd,
                user=user,
                peer=peer,
                conn_no=conn_no,
            )
        )
    return problems


class ProblemLogHandler(logging.Handler):
    """Đưa cảnh báo, lỗi từ các logger khác (SQLAlchemy, thư viện...) vào tab Sự cố.

    Bỏ qua logger ``socket_server.*``: các sự cố đó đã được phát có cấu trúc, đủ ngữ cảnh.
    """

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)

    def emit(self, record: logging.LogRecord) -> None:
        if record.name == "socket_server" or record.name.startswith("socket_server."):
            return
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001
            message = str(record.msg)
        detail = ""
        if record.exc_info:
            detail = logging.Formatter().formatException(record.exc_info)
        is_db = record.name.startswith(("sqlalchemy", "psycopg"))
        bus.emit(
            ProblemEvent(
                level="ERROR" if record.levelno >= logging.ERROR else "WARNING",
                source="CSDL" if is_db else record.name,
                title=str(mask(message)).splitlines()[0][:200] if message else record.name,
                what=str(mask(message)),
                todo="Xem chi tiết kỹ thuật; nếu lặp lại nhiều lần, kiểm tra cấu hình và "
                "tình trạng CSDL.",
                detail=str(mask(detail)),
                at=record.created,
            )
        )
