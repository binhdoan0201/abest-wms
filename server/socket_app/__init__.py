"""Socket server của ABEST WMS: phục vụ client qua TCP socket, không dùng HTTP."""

from server.socket_app.commands import COMMANDS
from server.socket_app.dispatcher import Command, ConnectionState, Dispatcher
from server.socket_app.server import WmsSocketServer, local_ipv4_addresses


def create_server(host: str, port: int) -> WmsSocketServer:
    """Tạo socket server với bảng lệnh đầy đủ (chưa bắt đầu phục vụ)."""
    return WmsSocketServer((host, port), Dispatcher(COMMANDS))


__all__ = [
    "COMMANDS",
    "Command",
    "ConnectionState",
    "Dispatcher",
    "WmsSocketServer",
    "create_server",
    "local_ipv4_addresses",
]
