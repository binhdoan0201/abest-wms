"""Socket server TCP đa luồng của ABEST WMS.

Mỗi client kết nối được phục vụ bởi một luồng riêng (``ThreadingTCPServer``). Trên một kết
nối, client gửi lần lượt nhiều gói tin; server đọc từng gói, đưa cho bộ phân loại lệnh, rồi
gửi gói kết quả về đúng kết nối đó. Màn hình server ghi lại địa chỉ lắng nghe, từng kết nối
và từng gói tin (không ghi mật khẩu, token).
"""

from __future__ import annotations

import logging
import socket
import socketserver
import threading
from typing import Any

from netproto import (
    PROTOCOL_VERSION,
    ConnectionClosed,
    ProtocolError,
    recv_packet,
    send_packet,
)
from server.socket_app.dispatcher import ConnectionState, Dispatcher

log = logging.getLogger("socket_server")


def local_ipv4_addresses() -> list[str]:
    """Các địa chỉ IPv4 của máy chủ để client trong mạng LAN kết nối tới."""
    ips: set[str] = set()
    try:
        ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    try:
        # Chọn card mạng mà hệ điều hành dùng để ra ngoài; UDP connect không gửi gói nào.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))
            ips.add(probe.getsockname()[0])
    except OSError:
        pass
    ips.discard("0.0.0.0")
    ips.add("127.0.0.1")
    return sorted(ips, key=lambda ip: (ip.startswith("127."), ip))


def _fmt_size(n: int) -> str:
    return f"{n} B" if n < 1024 else f"{n / 1024:.1f} KB"


class WmsSocketServer(socketserver.ThreadingTCPServer):
    """TCP server: mỗi kết nối một luồng, luồng tự dừng khi tắt server."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], dispatcher: Dispatcher) -> None:
        self.dispatcher = dispatcher
        self._lock = threading.Lock()
        self._next_conn = 0
        self.open_connections = 0
        super().__init__(address, ConnectionHandler)

    def register_connection(self) -> int:
        with self._lock:
            self._next_conn += 1
            self.open_connections += 1
            return self._next_conn

    def unregister_connection(self) -> int:
        with self._lock:
            self.open_connections -= 1
            return self.open_connections


class ConnectionHandler(socketserver.BaseRequestHandler):
    """Phục vụ một client từ lúc kết nối tới lúc ngắt."""

    server: WmsSocketServer
    request: socket.socket

    def handle(self) -> None:
        sock = self.request
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        peer = (str(self.client_address[0]), int(self.client_address[1]))
        conn_no = self.server.register_connection()
        state = ConnectionState(peer=peer)
        log.info(
            "[+] Kết nối #%d từ %s:%d (đang mở: %d)",
            conn_no,
            peer[0],
            peer[1],
            self.server.open_connections,
        )
        reason = "client đóng kết nối"
        try:
            while True:
                try:
                    packet = recv_packet(sock)
                except ConnectionClosed:
                    break
                except ProtocolError as exc:
                    reason = f"gói tin sai khuôn dạng: {exc}"
                    self._send_protocol_error(sock, str(exc))
                    break
                state.packets += 1
                reply = self.server.dispatcher.handle(packet, state)
                sent = send_packet(sock, reply.header, reply.file_name, reply.file_bytes)
                self._log_packet(conn_no, packet.header, packet.size, reply, sent, state)
        except OSError as exc:
            reason = f"mất kết nối ({exc.__class__.__name__})"
        finally:
            remaining = self.server.unregister_connection()
            log.info(
                "[-] Đóng kết nối #%d %s:%d sau %d gói tin, %s (đang mở: %d)",
                conn_no,
                peer[0],
                peer[1],
                state.packets,
                reason,
                remaining,
            )

    @staticmethod
    def _send_protocol_error(sock: socket.socket, message: str) -> None:
        try:
            send_packet(
                sock,
                {
                    "v": PROTOCOL_VERSION,
                    "ok": False,
                    "status": 400,
                    "error": {"code": "PROTOCOL_ERROR", "message": message, "details": {}},
                },
            )
        except OSError:
            pass

    @staticmethod
    def _log_packet(
        conn_no: int,
        header: dict[str, Any],
        size_in: int,
        reply: Any,
        size_out: int,
        state: ConnectionState,
    ) -> None:
        cmd = reply.header.get("cmd") or "?"
        who = reply.extra.get("user") or state.username or "chưa đăng nhập"
        file_note = f" + file {reply.extra['file']}" if "file" in reply.extra else ""
        status = reply.header.get("status")
        if reply.header.get("ok"):
            result = f"{status} OK"
        else:
            result = f"{status} {reply.header.get('error', {}).get('code', 'LỖI')}"
        log.info(
            "    #%d ← %-22s %7s%s [%s] → %s, %s, %.0f ms",
            conn_no,
            cmd,
            _fmt_size(size_in),
            file_note,
            who,
            result,
            _fmt_size(size_out),
            reply.elapsed_ms,
        )
