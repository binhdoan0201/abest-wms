"""Tiện ích test: chạy socket server thật trên cổng ngẫu nhiên của 127.0.0.1 trong một luồng."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from server.socket_app import create_server


@contextmanager
def running_socket_server() -> Iterator[tuple[str, int]]:
    server = create_server("127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
    thread.daemon = True
    thread.start()
    try:
        host, port = server.server_address[:2]
        yield str(host), int(port)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
