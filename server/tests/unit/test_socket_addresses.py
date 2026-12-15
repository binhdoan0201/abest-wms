"""Địa chỉ server in cho client: card mạng ra ngoài (Wi-Fi) đứng đầu, 127.0.0.1 ở cuối."""

import socket
from typing import Any

import pytest

from server.socket_app import local_ipv4_addresses


class _Probe:
    def __init__(self, *args: Any) -> None:
        pass

    def __enter__(self) -> "_Probe":
        return self

    def __exit__(self, *exc: object) -> None:
        pass

    def connect(self, addr: tuple[str, int]) -> None:
        pass

    def getsockname(self) -> tuple[str, int]:
        return ("192.168.1.3", 50000)


def test_outgoing_interface_first_then_others_loopback_last(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Tailscale (100.x) và card ảo đứng trước Wi-Fi nếu chỉ sắp theo chữ
    host_ips = ["100.81.8.118", "172.24.128.1", "192.168.1.3", "192.168.106.1"]
    monkeypatch.setattr(socket, "gethostbyname_ex", lambda _name: ("may-a", [], host_ips))
    monkeypatch.setattr(socket, "socket", _Probe)

    assert local_ipv4_addresses() == [
        "192.168.1.3",
        "100.81.8.118",
        "172.24.128.1",
        "192.168.106.1",
        "127.0.0.1",
    ]
