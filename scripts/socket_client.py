"""Client dòng lệnh cho ABEST WMS socket server.

Chạy tương tác:
    python -m scripts.socket_client --host 192.168.1.15 --port 9000
    wms> LOGIN thukho                  (hỏi mật khẩu)
    wms> GRN_LIST {"status": "PENDING_D1"}
    wms> GRN_GET {"grn_id": "..."}
    wms> ERP_PUSH_PO @po.json          (gửi gói tin kèm file)
    wms> HELP
    wms> quit

Chạy một loạt lệnh rồi thoát:
    python -m scripts.socket_client -c "LOGIN thukho Demo@123456" -c "APPROVAL_LIST"
"""

from __future__ import annotations

import argparse
import getpass
import json
import shlex
import sys
from typing import Any

from netproto import DEFAULT_PORT, ProtocolError
from netproto.client import Exchange, SocketClient

MAX_LINES = 60


def _size(n: int) -> str:
    return f"{n} B" if n < 1024 else f"{n / 1024:.1f} KB"


def _print_exchange(ex: Exchange, full: bool) -> None:
    res = ex.response
    file_note = f" + file {ex.file_name}" if ex.file_name else ""
    print(f"  → gửi {ex.request['cmd']}{file_note} ({_size(ex.sent_bytes)})")
    status = f"{res.get('status')} {'OK' if res.get('ok') else res.get('error', {}).get('code')}"
    print(f"  ← nhận {status} ({_size(ex.received_bytes)}, {ex.elapsed_ms:.0f} ms)")
    body: Any = res.get("data") if res.get("ok") else res.get("error")
    text = json.dumps(body, ensure_ascii=False, indent=2)
    lines = text.splitlines()
    if not full and len(lines) > MAX_LINES:
        lines = lines[:MAX_LINES] + [
            f"  ... (còn {len(lines) - MAX_LINES} dòng, gõ :full để xem hết)"
        ]
    print("\n".join("    " + ln for ln in lines))


def parse_line(line: str) -> tuple[str, dict[str, Any], str | None]:
    """Tách ``CMD [json] [@file]``; riêng ``LOGIN user [mật khẩu]``."""
    head, _, rest = line.strip().partition(" ")
    cmd = head.upper()
    rest = rest.strip()
    if cmd == "LOGIN":
        parts = shlex.split(rest)
        if not parts:
            raise ValueError("Cú pháp: LOGIN <tên đăng nhập> [mật khẩu]")
        password = parts[1] if len(parts) > 1 else getpass.getpass("Mật khẩu: ")
        return cmd, {"body": {"username": parts[0], "password": password}}, None
    file_path = None
    if rest and " @" in f" {rest}":
        idx = rest.rfind("@")
        if idx == 0 or rest[idx - 1] == " ":
            file_path = rest[idx + 1 :].strip()
            rest = rest[:idx].strip()
    data = json.loads(rest) if rest else {}
    if not isinstance(data, dict):
        raise ValueError('Dữ liệu lệnh phải là đối tượng JSON, ví dụ {"grn_id": "..."}')
    return cmd, data, file_path


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Client dòng lệnh ABEST WMS (TCP socket)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("-c", "--command", action="append", help="lệnh chạy rồi thoát")
    args = parser.parse_args(argv)

    client = SocketClient(args.host, args.port)
    try:
        client.connect()
    except OSError as exc:
        print(f"Không kết nối được {args.host}:{args.port}: {exc}")
        return 1
    local = client.local_address
    print(f"Đã kết nối {args.host}:{args.port} (cổng client {local[1] if local else '?'})")

    full = False
    failed = False
    script = list(args.command or [])
    try:
        while True:
            if args.command is not None:
                if not script:
                    break
                line = script.pop(0)
                shown = line
                if line.strip().upper().startswith("LOGIN "):
                    shown = " ".join(line.split()[:2]) + " ******"
                print(f"wms> {shown}")
            else:
                who = client.user["username"] if client.user else "chưa đăng nhập"
                try:
                    line = input(f"wms[{who}]> ")
                except EOFError:
                    break
            if not line.strip():
                continue
            if line.strip().lower() in ("quit", "exit"):
                break
            if line.strip() == ":full":
                full = not full
                print(f"  Hiện đầy đủ: {'bật' if full else 'tắt'}")
                continue
            try:
                cmd, data, file_path = parse_line(line)
                ex = client.exchange(cmd, data, file_path=file_path)
            except (ValueError, json.JSONDecodeError, FileNotFoundError) as exc:
                print(f"  Lỗi cú pháp: {exc}")
                failed = True
                continue
            except (OSError, ProtocolError) as exc:
                print(f"  Mất kết nối tới server: {exc}")
                return 1
            _print_exchange(ex, full)
            failed = failed or not ex.response.get("ok")
    finally:
        client.close()
    return 1 if failed and args.command is not None else 0


if __name__ == "__main__":
    raise SystemExit(main())
