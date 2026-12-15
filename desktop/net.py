"""Lớp mạng của client desktop: mọi lời gọi socket chạy ở một luồng nền.

Tkinter chỉ được cập nhật từ luồng giao diện, còn chờ server (đăng nhập ~0,3 s, mạng LAN chậm)
không được làm đơ cửa sổ. Vì vậy:

- Luồng giao diện gọi ``call(...)``: chỉ đưa việc vào hàng đợi rồi trả về ngay.
- Luồng nền lấy việc, gửi gói tin, chờ gói kết quả, đưa callback vào hàng đợi kết quả.
- Luồng giao diện gọi ``pump()`` định kỳ (``root.after``) để chạy các callback đó.

Một kết nối chỉ chở một lượt hỏi đáp tại một thời điểm, nên một luồng nền là đủ và các lệnh
được gửi đúng thứ tự người dùng bấm.
"""

from __future__ import annotations

import queue
import socket
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from netproto import ProtocolError
from netproto.client import Exchange, SocketClient

OkCallback = Callable[[Any, dict[str, Any]], None]
ErrCallback = Callable[[dict[str, Any]], None]

NETWORK_ERROR = "NETWORK_ERROR"


class NetWorker:
    """Chạy lệnh socket ở luồng nền, trả kết quả về luồng giao diện qua ``pump()``."""

    def __init__(
        self,
        on_exchange: Callable[[Exchange], None] | None = None,
        on_disconnect: Callable[[str], None] | None = None,
        on_busy: Callable[[int], None] | None = None,
    ) -> None:
        self.client: SocketClient | None = None
        self.on_exchange = on_exchange
        self.on_disconnect = on_disconnect
        self.on_busy = on_busy
        self.in_flight = 0
        self._jobs: queue.Queue[Callable[[], None] | None] = queue.Queue()
        self._results: queue.Queue[Callable[[], None]] = queue.Queue()
        self._thread = threading.Thread(target=self._run, name="wms-net", daemon=True)
        self._thread.start()

    # ------------------------------------------------------------------ luồng giao diện
    @property
    def connected(self) -> bool:
        return self.client is not None and self.client.connected

    def connect(
        self,
        host: str,
        port: int,
        on_ok: Callable[[tuple[str, int]], None],
        on_err: ErrCallback,
    ) -> None:
        def job() -> None:
            client = SocketClient(host, port, timeout=30, on_exchange=self._exchange_hook)
            try:
                client.connect()
            except OSError as exc:
                self._post(on_err, _network_error(f"Không kết nối được {host}:{port}", exc))
                return
            self.client = client
            local = client.local_address or ("?", 0)
            self._post(on_ok, (str(local[0]), int(local[1])))

        self._submit(job)

    def call(
        self,
        cmd: str,
        data: dict[str, Any] | None = None,
        *,
        on_ok: OkCallback | None = None,
        on_err: ErrCallback | None = None,
        file_path: str | Path | None = None,
    ) -> None:
        """Gửi lệnh; ``on_ok(data, reply)`` khi thành công, ``on_err(error)`` khi lỗi."""

        def job() -> None:
            client = self.client
            if client is None or not client.connected:
                if on_err:
                    self._post(on_err, _network_error("Chưa kết nối tới server", None))
                return
            try:
                reply = client.request(cmd, data or {}, file_path=file_path)
            except (OSError, ProtocolError) as exc:
                client.close()
                self.client = None
                err = _network_error("Mất kết nối tới server", exc)
                if on_err:
                    self._post(on_err, err)
                if self.on_disconnect:
                    self._post(self.on_disconnect, err["message"])
                return
            if reply.get("ok"):
                if on_ok:
                    self._post(lambda: on_ok(reply.get("data"), reply))
            elif on_err:
                self._post(on_err, reply.get("error") or {"code": "?", "message": "Lỗi không rõ"})

        self._submit(job)

    def disconnect(self) -> None:
        def job() -> None:
            if self.client is not None:
                self.client.close()
                self.client = None

        self._submit(job)

    def shutdown(self) -> None:
        self.disconnect()
        self._jobs.put(None)

    def pump(self) -> int:
        """Chạy các callback đã có kết quả; gọi từ luồng giao diện. Trả về số callback đã chạy."""
        count = 0
        while True:
            try:
                callback = self._results.get_nowait()
            except queue.Empty:
                return count
            callback()
            count += 1

    # ------------------------------------------------------------------ nội bộ
    def _submit(self, job: Callable[[], None]) -> None:
        self.in_flight += 1
        if self.on_busy:
            self.on_busy(self.in_flight)

        def wrapped() -> None:
            try:
                job()
            finally:
                self._results.put(self._done)

        self._jobs.put(wrapped)

    def _done(self) -> None:
        self.in_flight -= 1
        if self.on_busy:
            self.on_busy(self.in_flight)

    def _post(self, callback: Callable[..., None], *args: Any) -> None:
        self._results.put(lambda: callback(*args))

    def _exchange_hook(self, ex: Exchange) -> None:
        if self.on_exchange is not None:
            hook = self.on_exchange
            self._results.put(lambda: hook(ex))

    def _run(self) -> None:
        while True:
            job = self._jobs.get()
            if job is None:
                return
            job()


def _network_error(message: str, exc: BaseException | None) -> dict[str, Any]:
    if isinstance(exc, ConnectionRefusedError):
        detail = ": máy đích từ chối kết nối, server chưa chạy hoặc sai cổng"
    elif isinstance(exc, TimeoutError):
        detail = ": hết thời gian chờ, kiểm tra IP, cùng mạng và tường lửa của máy server"
    elif isinstance(exc, socket.gaierror):
        detail = ": không tìm thấy máy chủ có tên này"
    else:
        detail = f": {exc}" if exc else ""
    return {"code": NETWORK_ERROR, "message": f"{message}{detail}", "details": {}}
