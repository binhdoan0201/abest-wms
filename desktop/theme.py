"""Màu, phông chữ và kiểu ttk của client desktop."""

from __future__ import annotations

import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

PRIMARY = "#4f46e5"
PRIMARY_DARK = "#4338ca"
PRIMARY_DEEP = "#312e81"
BG = "#f1f5f9"
CARD = "#ffffff"
BORDER = "#e2e8f0"
TEXT = "#0f172a"
MUTED = "#64748b"
SUCCESS = "#059669"
DANGER = "#e11d48"
WARNING = "#d97706"
INFO = "#2563eb"

TONES = {"ok": SUCCESS, "danger": DANGER, "warn": WARNING, "info": INFO, "muted": MUTED}

FAMILY = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"
MONO = "Consolas" if sys.platform == "win32" else "DejaVu Sans Mono"


def enable_dpi_awareness() -> None:
    """Windows: vẽ theo độ phân giải thật để chữ không bị mờ trên màn hình scale 125–150%."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass


def setup_style(root: tk.Tk) -> None:
    default = tkfont.nametofont("TkDefaultFont")
    default.configure(family=FAMILY, size=10)
    tkfont.nametofont("TkTextFont").configure(family=FAMILY, size=10)
    tkfont.nametofont("TkHeadingFont").configure(family=FAMILY, size=10, weight="bold")
    root.configure(background=BG)

    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=TEXT, font=(FAMILY, 10))
    style.configure("TFrame", background=BG)
    style.configure("Card.TFrame", background=CARD, relief="flat")
    style.configure("TLabel", background=BG, foreground=TEXT)
    style.configure("Card.TLabel", background=CARD)
    style.configure("Muted.TLabel", background=BG, foreground=MUTED)
    style.configure("CardMuted.TLabel", background=CARD, foreground=MUTED)
    style.configure("Title.TLabel", font=(FAMILY, 16, "bold"))
    style.configure("Section.TLabel", background=CARD, font=(FAMILY, 11, "bold"))
    style.configure("Error.TLabel", background=CARD, foreground=DANGER)

    style.configure(
        "TButton", padding=(12, 6), background=CARD, bordercolor=BORDER, focuscolor=PRIMARY
    )
    style.map("TButton", background=[("active", "#eef2ff")])
    style.configure(
        "Primary.TButton",
        background=PRIMARY,
        foreground="#ffffff",
        bordercolor=PRIMARY,
        font=(FAMILY, 10, "bold"),
    )
    style.map(
        "Primary.TButton",
        background=[("disabled", "#a5b4fc"), ("active", PRIMARY_DARK)],
        foreground=[("disabled", "#eef2ff")],
    )
    style.configure("TEntry", padding=6, fieldbackground="#ffffff", bordercolor=BORDER)
    style.configure("TCombobox", padding=4, fieldbackground="#ffffff", bordercolor=BORDER)
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", "#ffffff")],
        selectbackground=[("readonly", "#ffffff")],
        selectforeground=[("readonly", TEXT)],
        # clam mặc định chữ trắng khi ô chỉ đọc được focus → mất chữ trên nền trắng
        foreground=[("readonly", "focus", TEXT)],
    )

    style.configure(
        "Treeview",
        rowheight=28,
        background=CARD,
        fieldbackground=CARD,
        bordercolor=BORDER,
        font=(FAMILY, 10),
    )
    style.configure(
        "Treeview.Heading",
        background="#f8fafc",
        foreground=MUTED,
        font=(FAMILY, 9, "bold"),
        relief="flat",
        padding=(6, 6),
    )
    style.map(
        "Treeview",
        background=[("selected", "#e0e7ff")],
        foreground=[("selected", TEXT)],
    )
    style.configure("Card.TCheckbutton", background=CARD)
    style.configure("Danger.TButton", background=CARD, foreground=DANGER, bordercolor="#fecdd3")
    style.map("Danger.TButton", background=[("active", "#fff1f2")])
    style.configure("TNotebook", background=BG, borderwidth=0)
    style.configure("TNotebook.Tab", padding=(14, 6), font=(FAMILY, 10))
    style.map("TNotebook.Tab", background=[("selected", CARD)])
    style.configure("TPanedwindow", background=BG)
