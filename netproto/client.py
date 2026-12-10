"""Client socket dùng chung: mở kết nối TCP tới server, gửi gói lệnh, chờ gói kết quả."""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from netproto.protocol import (
    DEFAULT_PORT,
    PROTOCOL_VERSION,
    encode_packet,
    recv_packet,
)


@dataclass
class Exchange:
    """Một lượt hỏi đáp: gói gửi đi, gói nhận về, kích thước và thời gian."""

    request: dict[str, Any]
    response: dict[str, Any]
    sent_bytes: int
    received_bytes: int
    elapsed_ms: float
    file_name: str | None = None


class SocketClient:
    """Một kết nối tới ABEST WMS socket server.

    Phiên đăng nhập gắn với kết nối: sau ``LOGIN`` thành công, các lệnh sau trên cùng kết nối
    không cần gửi lại token. ``on_exchange`` (nếu có) được gọi sau mỗi lượt, dùng để hiện
    nhật ký gói tin trên giao diện client.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = DEFAULT_PORT,
        timeout: float = 30.0,
        on_exchange: Callable[[Exchange], None] | None = None,
    ) -> None:
        self.host, self.port, self.timeout = host, port, timeout
        self.on_exchange = on_exchange
        self._sock: socket.socket | None = None
        self._lock = threading.Lock()
        self._next_id = 0
        self.user: dict[str, Any] | None = None

    # ------------------------------------------------------------------ kết nối
    def connect(self) -> None:
        sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._sock = sock

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            finally:
                self._sock = None
                self.user = None

    @property
    def connected(self) -> bool:
        return self._sock is not None

    @property
    def local_address(self) -> tuple[str, int] | None:
        return self._sock.getsockname() if self._sock else None

    def __enter__(self) -> SocketClient:
        if self._sock is None:
            self.connect()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ------------------------------------------------------------------ gửi lệnh
    def request(
        self,
        cmd: str,
        data: dict[str, Any] | None = None,
        file_path: str | Path | None = None,
        file_bytes: bytes | None = None,
        file_name: str | None = None,
    ) -> dict[str, Any]:
        """Gửi một lệnh, trả về phần đầu gói kết quả: ``ok``, ``status``, ``data``/``error``."""
        return self.exchange(cmd, data, file_path, file_bytes, file_name).response

    def exchange(
        self,
        cmd: str,
        data: dict[str, Any] | None = None,
        file_path: str | Path | None = None,
        file_bytes: bytes | None = None,
        file_name: str | None = None,
    ) -> Exchange:
        if self._sock is None:
            self.connect()
        assert self._sock is not None
        if file_path is not None:
            path = Path(file_path)
            file_bytes, file_name = path.read_bytes(), path.name
        with self._lock:
            self._next_id += 1
            header = {"v": PROTOCOL_VERSION, "id": self._next_id, "cmd": cmd, "data": data or {}}
            raw = encode_packet(header, file_name, file_bytes)
            started = time.perf_counter()
            self._sock.sendall(raw)
            reply = recv_packet(self._sock)
            elapsed = (time.perf_counter() - started) * 1000
        if cmd.upper() == "LOGIN" and reply.header.get("ok"):
            self.user = reply.header["data"]["user"]
        elif cmd.upper() == "LOGOUT":
            self.user = None
        ex = Exchange(
            request=header,
            response=reply.header,
            sent_bytes=len(raw),
            received_bytes=reply.size,
            elapsed_ms=elapsed,
            file_name=file_name,
        )
        if self.on_exchange is not None:
            self.on_exchange(ex)
        return ex

    def login(self, username: str, password: str) -> dict[str, Any]:
        return self.request("LOGIN", {"body": {"username": username, "password": password}})
