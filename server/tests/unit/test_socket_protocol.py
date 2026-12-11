"""Giao thức gói tin TCP (netproto): đóng gói, mở gói, gói file, gói hỏng."""

import socket
import struct
import threading

import pytest

from netproto import (
    MAX_HEADER_BYTES,
    ConnectionClosed,
    ProtocolError,
    encode_packet,
    recv_packet,
    send_packet,
)


def _pair() -> tuple[socket.socket, socket.socket]:
    a, b = socket.socketpair()
    a.settimeout(5)
    b.settimeout(5)
    return a, b


def test_string_packet_roundtrip_keeps_unicode() -> None:
    a, b = _pair()
    with a, b:
        sent = send_packet(a, {"cmd": "GRN_LIST", "data": {"ghi_chu": "Hàng hư, móp méo"}})
        pkt = recv_packet(b)
    assert pkt.header == {"cmd": "GRN_LIST", "data": {"ghi_chu": "Hàng hư, móp méo"}}
    assert pkt.file_bytes is None and pkt.size == sent


def test_file_packet_roundtrip() -> None:
    a, b = _pair()
    content = b'{"erp_po_number": "PO-1"}' * 1000
    with a, b:
        send_packet(a, {"cmd": "ERP_PUSH_PO"}, "po.json", content)
        pkt = recv_packet(b)
    assert pkt.header["file"] == {"name": "po.json", "size": len(content)}
    assert pkt.file_name == "po.json" and pkt.file_bytes == content


def test_packet_split_into_tiny_chunks_is_reassembled() -> None:
    """TCP không giữ ranh giới gói: gửi từng byte một vẫn phải nhận đúng một gói."""
    a, b = _pair()
    raw = encode_packet({"cmd": "PING", "data": {"x": "é" * 50}}, "f.txt", b"abc" * 100)

    def trickle() -> None:
        for i in range(len(raw)):
            a.sendall(raw[i : i + 1])

    with a, b:
        t = threading.Thread(target=trickle)
        t.start()
        pkt = recv_packet(b)
        t.join()
    assert pkt.header["data"]["x"] == "é" * 50 and pkt.file_bytes == b"abc" * 100


def test_two_packets_back_to_back_are_separated() -> None:
    a, b = _pair()
    with a, b:
        a.sendall(encode_packet({"id": 1}) + encode_packet({"id": 2}))
        assert recv_packet(b).header == {"id": 1}
        assert recv_packet(b).header == {"id": 2}


def test_clean_close_between_packets_raises_connection_closed() -> None:
    a, b = _pair()
    with b:
        a.close()
        with pytest.raises(ConnectionClosed):
            recv_packet(b)


def test_close_mid_packet_raises_protocol_error() -> None:
    a, b = _pair()
    raw = encode_packet({"cmd": "PING"})
    with b:
        a.sendall(raw[:-3])
        a.close()
        with pytest.raises(ProtocolError):
            recv_packet(b)


@pytest.mark.parametrize(
    "raw",
    [
        struct.pack("!I", 0),
        struct.pack("!I", MAX_HEADER_BYTES + 1),
        struct.pack("!I", 5) + b"khong",
        struct.pack("!I", 2) + b"[]",
        struct.pack("!I", 14) + b'{"file": "x"} ',
    ],
    ids=["do-dai-0", "qua-lon", "khong-phai-json", "khong-phai-object", "file-sai-dang"],
)
def test_malformed_packets_are_rejected(raw: bytes) -> None:
    a, b = _pair()
    with a, b:
        a.sendall(raw)
        with pytest.raises(ProtocolError):
            recv_packet(b)
