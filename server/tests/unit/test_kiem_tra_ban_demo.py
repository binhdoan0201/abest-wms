"""Công cụ kiểm tra bản demo (scripts/kiem_tra_ban_demo.py) khớp với mã nguồn hiện tại."""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[3]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "kiem_tra_ban_demo", ROOT / "scripts" / "kiem_tra_ban_demo.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_expected_counts_match_current_code() -> None:
    pytest.importorskip("tkinter")
    from desktop import trinh_dien
    from server.socket_app.dispatcher import BUILTIN_COMMANDS
    from server.socket_app.handlers import COMMANDS

    checker = _load()
    assert checker.STEP_COUNT == len(trinh_dien.STEPS)
    assert trinh_dien.BAD_PO_FILE.is_file()
    assert checker.COMMAND_COUNT == len(COMMANDS) + len(BUILTIN_COMMANDS)  # bằng kết quả HELP
