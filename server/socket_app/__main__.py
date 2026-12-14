"""Chạy socket server: ``python -m server.socket_app [--host h] [--port p] [--log-file f] [--gui]``.

``--log-file`` ghi thêm nhật ký vào file. ``--gui`` mở thêm màn hình theo dõi 3 tab (kết nối &
yêu cầu, sự cố & CSDL, hoạt động người dùng); console vẫn in nhật ký như chế độ thường.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import make_url

from server.app.core.config import get_settings
from server.app.core.database import engine
from server.socket_app import COMMANDS, WmsSocketServer, create_server, local_ipv4_addresses

log = logging.getLogger("socket_server")


def _setup_logging(log_file: str | None = None) -> None:
    """Nhật ký ra màn hình; có ``log_file`` thì ghi thêm vào file (UTF-8, ghi nối, kèm ngày)."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", datefmt="%H:%M:%S"))
    handlers: list[logging.Handler] = [handler]
    if log_file:
        path = Path(log_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(path, mode="a", encoding="utf-8")
        file_handler.setFormatter(
            logging.Formatter("%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
        )
        handlers.append(file_handler)
    root = logging.getLogger()
    root.handlers[:] = handlers
    root.setLevel(logging.WARNING)
    logging.getLogger("socket_server").setLevel(logging.INFO)


def main(argv: list[str] | None = None) -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="ABEST WMS socket server (TCP)")
    parser.add_argument("--host", default=settings.SOCKET_HOST, help="địa chỉ lắng nghe")
    parser.add_argument("--port", type=int, default=settings.SOCKET_PORT, help="cổng TCP")
    parser.add_argument("--log-file", help="ghi thêm nhật ký server vào file này")
    parser.add_argument(
        "--gui", action="store_true", help="mở màn hình theo dõi server (Tkinter, 3 tab nhật ký)"
    )
    args = parser.parse_args(argv)
    _setup_logging(args.log_file)

    db_url = make_url(settings.DATABASE_URL)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001 - báo lỗi rõ ràng rồi thoát
        log.error("Không kết nối được CSDL %s@%s: %s", db_url.database, db_url.host, exc)
        return 1

    try:
        server = create_server(args.host, args.port)
    except OSError as exc:
        log.error("Không mở được cổng %s:%d: %s", args.host, args.port, exc)
        return 1

    host, port = server.server_address[:2]
    line = "=" * 64
    log.info(line)
    log.info("ABEST WMS - Socket Server (TCP, không dùng HTTP)")
    log.info("  Socket lắng nghe : %s:%d", host, port)
    for ip in local_ipv4_addresses():
        note = " (chỉ máy này)" if ip.startswith("127.") else " (client trong mạng LAN)"
        log.info("  Địa chỉ kết nối  : %s:%d%s", ip, port, note)
    log.info("  CSDL             : %s@%s:%s", db_url.database, db_url.host, db_url.port)
    log.info("  Số lệnh hỗ trợ   : %d (gửi HELP để xem)", len(COMMANDS) + 3)
    if args.log_file:
        log.info("  Ghi nhật ký vào  : %s", Path(args.log_file).resolve())
    log.info("  Dừng server      : %s", "nút Dừng server / đóng cửa sổ" if args.gui else "Ctrl+C")
    log.info(line)
    if args.gui:
        return _run_gui(server, port, f"{db_url.database}@{db_url.host}:{db_url.port}")
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        log.info("Đang dừng server...")
    finally:
        server.server_close()
    log.info("Đã dừng socket server")
    return 0


def _run_gui(server: WmsSocketServer, port: int, db_label: str) -> int:
    try:
        from server.socket_app.gui import run_gui
    except ImportError as exc:  # Python cài thiếu Tkinter (vd. Linux chưa có python3-tk)
        log.error("Không mở được màn hình (thiếu Tkinter: %s); chạy lại không có --gui", exc)
        server.server_close()
        return 1
    try:
        run_gui(server, addresses=local_ipv4_addresses(), db_label=db_label)
    except KeyboardInterrupt:
        log.info("Đang dừng server...")
    finally:
        server.server_close()
    log.info("Đã dừng socket server")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
