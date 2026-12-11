"""Bảng lệnh của socket server: mọi lệnh của các phân hệ (khai báo trong ``handlers/``)."""

from server.socket_app.handlers import COMMANDS
from server.socket_app.registry import Command

__all__ = ["COMMANDS", "Command"]
