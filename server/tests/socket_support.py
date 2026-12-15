"""Tiện ích test: chạy socket server thật trên cổng ngẫu nhiên của 127.0.0.1 trong một luồng."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from sqlalchemy import event

from server.app.core.database import engine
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


class DbOutage:
    """Giả lập CSDL tắt (như ``docker stop``) cho server chạy trong tiến trình test.

    ``stop()`` bỏ các kết nối đang có trong pool và từ chối mọi kết nối mới bằng lỗi của
    psycopg (không mã SQLSTATE, giống "connection refused"); ``start()`` cho kết nối lại.
    """

    def __init__(self) -> None:
        self.down = False
        event.listen(engine, "do_connect", self._refuse)

    def _refuse(self, *_args: Any, **_kwargs: Any) -> None:
        if self.down:
            raise psycopg.OperationalError(
                'connection to server at "127.0.0.1", port 5432 failed: Connection refused '
                "(giả lập CSDL tắt)"
            )

    def stop(self) -> None:
        self.down = True
        engine.dispose()

    def start(self) -> None:
        self.down = False

    def remove(self) -> None:
        self.down = False
        event.remove(engine, "do_connect", self._refuse)


@contextmanager
def db_outage() -> Iterator[DbOutage]:
    outage = DbOutage()
    try:
        yield outage
    finally:
        outage.remove()
