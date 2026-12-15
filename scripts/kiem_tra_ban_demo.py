"""Kiểm tra máy đã có đúng bản demo mới chưa, trước buổi thuyết trình.

Chạy ở thư mục gốc của mã nguồn (thư mục có ``desktop``, ``netproto``, ``server``):

    python scripts/kiem_tra_ban_demo.py                          # máy B: chỉ kiểm tra mã nguồn
    python scripts/kiem_tra_ban_demo.py --host 192.168.1.3       # máy B: thêm kiểm tra server máy A
    .\\.venv\\Scripts\\python.exe scripts/kiem_tra_ban_demo.py --host 127.0.0.1   # máy A

Phần mã nguồn kiểm tra: commit có chứa bản Phần 7 chưa, có tệp nào bị sửa tay không, Python và
Tkinter, kịch bản trình diễn đủ 52 bước. Phần server (khi có ``--host``) kiểm tra: kết nối được
cổng 9000, server chạy code mới (thông báo lỗi tiếng Việt, 93 lệnh), CSDL demo đã được nạp lại
(admin xem được Tổng quan, PO-DEMO-001 chưa được gửi). Chỉ dùng thư viện có sẵn của Python.
Mỗi dòng in ``[ĐẠT]`` hoặc ``[LỖI]`` kèm cách sửa; mã thoát 0 khi mọi dòng đạt.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

MIN_COMMIT = "850ae6c"  # Merge #91: Phần 7, kịch bản 52 bước, thông báo lỗi tiếng Việt
STEP_COUNT = 52
COMMAND_COUNT = 93
PASSWORD = "Demo@123456"  # mật khẩu chung của tài khoản demo (dữ liệu thử)

failures = 0


def report(ok: bool, what: str, fix: str = "") -> None:
    global failures
    print(f"[{'ĐẠT' if ok else 'LỖI'}] {what}")
    if not ok:
        failures += 1
        if fix:
            print(f"       → {fix}")


def git(*args: str) -> tuple[int, str]:
    try:
        done = subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8"
        )
    except FileNotFoundError:
        return 127, "chưa cài git"
    return done.returncode, done.stdout.strip() or done.stderr.strip()


def check_source() -> None:
    print("== Mã nguồn trên máy này ==")
    code, head = git("log", "-1", "--format=%h %ad %s", "--date=format:%d/%m/%Y %H:%M")
    if code != 0:
        report(False, f"Không đọc được git: {head}", "chạy lệnh trong thư mục đã git clone")
        return
    _, branch = git("rev-parse", "--abbrev-ref", "HEAD")
    print(f"       nhánh {branch}, commit {head}")
    code, _ = git("merge-base", "--is-ancestor", MIN_COMMIT, "HEAD")
    report(
        code == 0,
        f"Có bản Phần 7 (commit {MIN_COMMIT} nằm trong lịch sử)",
        "git fetch origin; git checkout develop; git pull origin develop",
    )
    code, behind = git("rev-list", "--count", "HEAD..origin/develop")
    if code == 0:
        report(
            behind == "0",
            f"Không thiếu commit nào so với origin/develop (thiếu {behind})",
            "git pull origin develop (chạy git fetch origin trước để biết bản mới nhất)",
        )
    _, dirty = git("status", "--porcelain", "--untracked-files=no")
    report(
        not dirty,
        "Không có tệp mã nguồn bị sửa tay",
        "xem git status; bỏ thay đổi bằng git restore <tệp> nếu không cần giữ",
    )

    report(
        sys.version_info >= (3, 12),
        f"Python {sys.version.split()[0]} (cần 3.12 trở lên)",
        "cài Python 3.12 từ python.org, chọn Add python.exe to PATH",
    )
    try:
        import tkinter  # noqa: F401

        report(True, "Có Tkinter (cửa sổ client)")
    except ImportError:
        report(False, "Thiếu Tkinter", "cài lại Python, giữ tùy chọn tcl/tk and IDLE")
        return

    try:
        from desktop import trinh_dien
    except Exception as exc:  # thiếu tệp, sai thư mục...
        report(False, f"Không nạp được chế độ trình diễn: {exc}", "chạy ở thư mục gốc mã nguồn")
        return
    parts = sorted({s.part.split(" · ")[0] for s in trinh_dien.STEPS})
    report(
        len(trinh_dien.STEPS) == STEP_COUNT,
        f"Kịch bản trình diễn có {len(trinh_dien.STEPS)} bước (cần {STEP_COUNT}), "
        f"{parts[0]} đến {parts[-1]}",
        "git pull origin develop",
    )
    report(
        trinh_dien.BAD_PO_FILE.is_file(),
        f"Có tệp mẫu {trinh_dien.BAD_PO_FILE.relative_to(ROOT).as_posix()}",
        "git pull origin develop",
    )


def check_server(host: str, port: int) -> None:
    from netproto.client import SocketClient

    print(f"\n== Server {host}:{port} ==")
    client = SocketClient(host, port, timeout=10)
    try:
        client.connect()
    except OSError as exc:
        report(
            False,
            f"Không kết nối được {host}:{port}: {exc}",
            "máy A đã chạy chuan_bi_demo.ps1 chưa? hai máy cùng Wi-Fi chưa? "
            f"thử Test-NetConnection {host} -Port {port}; mở cổng {port} trên tường lửa máy A",
        )
        return
    with client:
        local = client.local_address
        report(True, f"Kết nối TCP được (cổng client {local[1] if local else '?'})")
        ask: Callable[..., dict[str, Any]] = client.request
        report(ask("PING").get("status") == 200, "PING trả 200")

        commands = ask("HELP").get("data") or []
        report(
            len(commands) == COMMAND_COUNT,
            f"Server có {len(commands)} lệnh (cần {COMMAND_COUNT})",
            "máy A: git pull origin develop rồi chạy lại chuan_bi_demo.ps1 -Gui",
        )
        bad = ask("LOGIN", {"body": {"username": "kiem_tra"}})  # thiếu mật khẩu: 422, không đếm sai
        errors = (bad.get("error") or {}).get("details", {}).get("errors") or []
        report(
            "password: thiếu trường bắt buộc" in errors,
            f"Server chạy code mới: lỗi 422 bằng tiếng Việt ({errors[0] if errors else bad})",
            "máy A đang chạy server bản cũ: Ctrl+C, git pull origin develop, "
            "chạy lại chuan_bi_demo.ps1 -Gui",
        )

        login = client.login("admin", PASSWORD)
        if not login.get("ok"):
            report(False, f"admin không đăng nhập được: {login.get('error')}", "nạp lại dữ liệu")
            return
        report(
            ask("DASH_INVENTORY").get("status") == 200,
            "CSDL demo đã nạp lại sau khi cập nhật (admin xem được Tổng quan)",
            "máy A: chạy lại chuan_bi_demo.ps1 -Gui (không có -GiuDuLieu)",
        )
        logs = ask("SYNC_LOG_LIST", {"doc_type": "PO", "page_size": "100"}).get("data") or []
        used = "PO-DEMO-001" in json.dumps(logs, ensure_ascii=False)
        report(
            not used,
            "Dữ liệu demo còn mới (PO-DEMO-001 chưa được gửi)",
            "đã có người chạy demo trên dữ liệu này; máy A chạy lại chuan_bi_demo.ps1 -Gui",
        )
        ask("LOGOUT")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Kiểm tra bản demo trên máy này và server")
    parser.add_argument("--host", help="IP máy A; bỏ trống thì chỉ kiểm tra mã nguồn")
    parser.add_argument("--port", type=int, default=9000)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    check_source()
    if args.host:
        check_server(args.host, args.port)
    print(
        "\nKết quả: "
        + ("mọi mục đạt, sẵn sàng demo." if failures == 0 else f"{failures} mục lỗi, sửa theo →.")
    )
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
