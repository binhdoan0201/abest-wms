"""Đóng gói và mở gói tin trên một kết nối TCP.

Mỗi gói tin gồm 3 phần nối liền nhau trên luồng byte của socket:

    +------------------+--------------------------+------------------------------+
    | 4 byte: độ dài N | N byte: phần đầu (JSON)  | file.size byte: nội dung file |
    | (big-endian)     | mã hóa UTF-8             | (chỉ có khi phần đầu có file) |
    +------------------+--------------------------+------------------------------+

Phần đầu là một đối tượng JSON. Gói chuỗi chỉ có phần đầu. Gói file thêm khóa
``"file": {"name": ..., "size": ...}`` vào phần đầu, rồi gửi tiếp đúng ``size`` byte nội dung.

TCP là luồng byte, không giữ ranh giới gói. Vì vậy bên nhận đọc 4 byte độ dài trước, rồi đọc
cho đủ N byte phần đầu và đủ ``size`` byte file (``recv_exact``), không giả định một lần
``recv`` trả về trọn một gói.
"""

from __future__ import annotations

import json
import socket
import struct
from dataclasses import dataclass
from typing import Any

PROTOCOL_VERSION = 1
DEFAULT_PORT = 9000
MAX_HEADER_BYTES = 8 * 1024 * 1024
MAX_FILE_BYTES = 20 * 1024 * 1024

_LENGTH = struct.Struct("!I")


class ProtocolError(Exception):
    """Gói tin sai khuôn dạng: độ dài vượt giới hạn, JSON hỏng, đứt giữa gói."""


class ConnectionClosed(Exception):
    """Bên kia đóng kết nối đúng ở ranh giới giữa hai gói tin."""


@dataclass
class Packet:
    """Một gói tin đã mở: phần đầu JSON và nội dung file kèm theo (nếu có)."""

    header: dict[str, Any]
    file_name: str | None = None
    file_bytes: bytes | None = None
    size: int = 0  # tổng số byte của gói trên đường truyền


def encode_packet(
    header: dict[str, Any], file_name: str | None = None, file_bytes: bytes | None = None
) -> bytes:
    """Đóng gói phần đầu (và file nếu có) thành chuỗi byte để gửi."""
    head = dict(header)
    if file_bytes is not None:
        if len(file_bytes) > MAX_FILE_BYTES:
            raise ProtocolError(f"File {len(file_bytes)} byte vượt giới hạn {MAX_FILE_BYTES} byte")
        head["file"] = {"name": file_name or "file.bin", "size": len(file_bytes)}
    raw = json.dumps(head, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")
    if len(raw) > MAX_HEADER_BYTES:
        raise ProtocolError(f"Phần đầu {len(raw)} byte vượt giới hạn {MAX_HEADER_BYTES} byte")
    return _LENGTH.pack(len(raw)) + raw + (file_bytes or b"")


def send_packet(
    sock: socket.socket,
    header: dict[str, Any],
    file_name: str | None = None,
    file_bytes: bytes | None = None,
) -> int:
    """Gửi một gói tin, trả về số byte đã gửi."""
    data = encode_packet(header, file_name, file_bytes)
    sock.sendall(data)
    return len(data)


def recv_exact(sock: socket.socket, n: int) -> bytes:
    """Đọc đúng ``n`` byte; ném ``ProtocolError`` nếu kết nối đứt giữa chừng."""
    chunks: list[bytes] = []
    remaining = n
    while remaining > 0:
        chunk = sock.recv(min(remaining, 65536))
        if not chunk:
            raise ProtocolError(f"Kết nối đứt khi còn thiếu {remaining}/{n} byte của gói tin")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def recv_packet(sock: socket.socket) -> Packet:
    """Nhận trọn một gói tin.

    Ném ``ConnectionClosed`` nếu bên kia đóng kết nối trước byte đầu tiên của gói (kết thúc
    bình thường), ``ProtocolError`` nếu gói sai khuôn dạng hoặc đứt giữa gói.
    """
    first = sock.recv(_LENGTH.size)
    if not first:
        raise ConnectionClosed()
    if len(first) < _LENGTH.size:
        first += recv_exact(sock, _LENGTH.size - len(first))
    (length,) = _LENGTH.unpack(first)
    if length == 0 or length > MAX_HEADER_BYTES:
        raise ProtocolError(f"Độ dài phần đầu {length} byte không hợp lệ")
    try:
        header = json.loads(recv_exact(sock, length).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProtocolError(f"Phần đầu không phải JSON UTF-8 hợp lệ: {exc}") from None
    if not isinstance(header, dict):
        raise ProtocolError("Phần đầu phải là một đối tượng JSON")

    size = _LENGTH.size + length
    file_meta = header.get("file")
    if file_meta is None:
        return Packet(header=header, size=size)
    if not isinstance(file_meta, dict) or not isinstance(file_meta.get("size"), int):
        raise ProtocolError('Khóa "file" phải có dạng {"name": ..., "size": <số byte>}')
    file_size = file_meta["size"]
    if file_size < 0 or file_size > MAX_FILE_BYTES:
        raise ProtocolError(f"File {file_size} byte vượt giới hạn {MAX_FILE_BYTES} byte")
    file_bytes = recv_exact(sock, file_size) if file_size else b""
    return Packet(
        header=header,
        file_name=str(file_meta.get("name") or "file.bin"),
        file_bytes=file_bytes,
        size=size + file_size,
    )
