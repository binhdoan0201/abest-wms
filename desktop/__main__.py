"""Chạy client desktop: ``python -m desktop [--host 192.168.1.15] [--port 9000]``."""

from __future__ import annotations

import argparse

from desktop import theme


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ABEST WMS client desktop (TCP socket)")
    parser.add_argument("--host", help="IP máy chủ (mặc định: lần kết nối trước)")
    parser.add_argument("--port", type=int, help="cổng socket server (mặc định 9000)")
    args = parser.parse_args(argv)
    theme.enable_dpi_awareness()  # phải gọi trước khi tạo cửa sổ Tk

    from desktop.app import DesktopApp

    app = DesktopApp(args.host, args.port)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
