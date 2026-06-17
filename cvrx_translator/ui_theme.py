from __future__ import annotations

import tkinter as tk
from tkinter import ttk


FONT_FAMILY = "Segoe UI"
BG = "#f4f7fb"
PANEL_BG = "#ffffff"
PANEL_ALT_BG = "#eef4ff"
TEXT = "#172033"
MUTED = "#5f6b7a"
ACCENT = "#2563eb"
ACCENT_DARK = "#1d4ed8"
SOFT_BORDER = "#d8e0ef"
SUCCESS = "#0f766e"
DANGER = "#b42318"


def configure_ttk_style(root: tk.Misc) -> None:
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(".", font=(FONT_FAMILY, 10), background=BG, foreground=TEXT)
    style.configure("App.TFrame", background=BG)
    style.configure("Panel.TFrame", background=PANEL_BG, relief="flat")
    style.configure("Header.TFrame", background=ACCENT)
    style.configure("ToolRow.TFrame", background=PANEL_BG)
    style.configure("Status.TFrame", background=PANEL_ALT_BG)

    style.configure("Title.TLabel", background=ACCENT, foreground="#ffffff", font=(FONT_FAMILY, 18, "bold"))
    style.configure("Subtitle.TLabel", background=ACCENT, foreground="#dbeafe", font=(FONT_FAMILY, 10))
    style.configure("Section.TLabel", background=PANEL_BG, foreground=TEXT, font=(FONT_FAMILY, 12, "bold"))
    style.configure("Field.TLabel", background=PANEL_BG, foreground=TEXT)
    style.configure("Muted.TLabel", background=PANEL_BG, foreground=MUTED)
    style.configure("Status.TLabel", background=PANEL_ALT_BG, foreground=SUCCESS, font=(FONT_FAMILY, 9))

    style.configure("TEntry", fieldbackground="#ffffff", bordercolor=SOFT_BORDER, lightcolor=SOFT_BORDER)
    style.configure("TCombobox", fieldbackground="#ffffff", bordercolor=SOFT_BORDER, lightcolor=SOFT_BORDER)

    style.configure("Primary.TButton", padding=(14, 8), background=ACCENT, foreground="#ffffff")
    style.configure("Secondary.TButton", padding=(12, 7), background="#e8eefc", foreground=TEXT)
    style.configure("Quiet.TButton", padding=(11, 7), background="#f3f6fb", foreground=TEXT)
    style.configure("Danger.TButton", padding=(11, 7), background="#fee4e2", foreground=DANGER)

    style.map(
        "Primary.TButton",
        background=[("active", ACCENT_DARK), ("pressed", "#1e40af"), ("disabled", "#93c5fd")],
        foreground=[("disabled", "#eff6ff")],
    )
    style.map("Secondary.TButton", background=[("active", "#dbe7ff"), ("pressed", "#cbdafe")])
    style.map("Quiet.TButton", background=[("active", "#e8edf5"), ("pressed", "#dce4ef")])
    style.map("Danger.TButton", background=[("active", "#fecdca"), ("pressed", "#fda29b")])


def style_text_box(widget: tk.Text, *, readonly: bool = False) -> None:
    widget.configure(
        background="#ffffff",
        foreground=TEXT,
        insertbackground=TEXT,
        relief="solid",
        borderwidth=1,
        highlightthickness=1,
        highlightbackground=SOFT_BORDER,
        highlightcolor=ACCENT,
        padx=10,
        pady=8,
        font=(FONT_FAMILY, 10),
    )
    if readonly:
        widget.configure(state="disabled")
