"""Socket server ghi thêm nhật ký vào file khi chạy với ``--log-file``."""

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from server.socket_app import __main__ as socket_main


@pytest.fixture
def restore_logging() -> Iterator[None]:
    root = logging.getLogger()
    server_log = logging.getLogger("socket_server")
    saved = (root.handlers[:], root.level, server_log.level)
    yield
    for handler in root.handlers:
        if handler not in saved[0]:
            handler.close()
    root.handlers[:] = saved[0]
    root.setLevel(saved[1])
    server_log.setLevel(saved[2])


@pytest.mark.usefixtures("restore_logging")
def test_log_file_gets_server_lines_in_utf8_and_appends(tmp_path: Path) -> None:
    log_file = tmp_path / "logs" / "server.log"  # thư mục chưa có: server tự tạo

    socket_main._setup_logging(str(log_file))
    socket_main.log.info("Kết nối #1 từ 100.81.8.118")
    socket_main._setup_logging(str(log_file))  # lần bật sau ghi nối, không ghi đè
    socket_main.log.info("Kết nối #2 từ 192.168.1.3")
    for handler in logging.getLogger().handlers:
        handler.flush()

    lines = log_file.read_text(encoding="utf-8").splitlines()
    assert [line.split(" ", 2)[2] for line in lines] == [
        "Kết nối #1 từ 100.81.8.118",
        "Kết nối #2 từ 192.168.1.3",
    ]
    # Mỗi dòng có cả ngày lẫn giờ: YYYY-MM-DD HH:MM:SS
    date, time = lines[0].split(" ")[:2]
    assert len(date) == 10 and date[4] == "-" and len(time) == 8


@pytest.mark.usefixtures("restore_logging")
def test_without_log_file_only_console() -> None:
    socket_main._setup_logging()
    assert not any(isinstance(h, logging.FileHandler) for h in logging.getLogger().handlers)
