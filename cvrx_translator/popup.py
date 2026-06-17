from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from collections.abc import Callable

from .clipboard import Clipboard


class TranslationPopup:
    def __init__(self, root: tk.Tk, clipboard: Clipboard) -> None:
        self.root = root
        self.clipboard = clipboard
        self.window: tk.Toplevel | None = None
        self.source_box: tk.Text | None = None
        self.translation_box: tk.Text | None = None
        self._on_close: Callable[[], None] | None = None

    def show(self, source: str, translation: str, on_close: Callable[[], None] | None = None) -> None:
        window = self._ensure_window()
        self._on_close = on_close

        if self.source_box is not None:
            self.source_box.configure(state="normal")
            self.source_box.delete("1.0", "end")
            self.source_box.insert("1.0", source)
            self.source_box.configure(state="disabled")

        if self.translation_box is not None:
            self.translation_box.configure(state="normal")
            self.translation_box.delete("1.0", "end")
            self.translation_box.insert("1.0", translation)

        window.deiconify()
        window.lift()
        window.focus_force()
        if self.translation_box is not None:
            self.translation_box.focus_set()

    def hide(self, notify: bool = True) -> None:
        if not self.window or not self.window.winfo_exists():
            return

        self.window.withdraw()
        if notify and self._on_close:
            on_close = self._on_close
            self._on_close = None
            on_close()

    def destroy(self) -> None:
        if self.window and self.window.winfo_exists():
            self.window.destroy()
        self.window = None
        self.source_box = None
        self.translation_box = None
        self._on_close = None

    def _ensure_window(self) -> tk.Toplevel:
        if self.window and self.window.winfo_exists():
            return self.window

        window = tk.Toplevel(self.root)
        self.window = window
        window.title("CVRX Translation")
        window.attributes("-topmost", True)
        window.geometry("620x520+80+80")
        window.minsize(420, 320)
        window.withdraw()

        container = ttk.Frame(window, padding=12)
        container.pack(fill="both", expand=True)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(1, weight=1)
        container.rowconfigure(3, weight=2)

        ttk.Label(container, text="Source").grid(row=0, column=0, sticky="w")
        source_box = tk.Text(container, height=7, wrap="word", undo=False)
        source_box.grid(row=1, column=0, sticky="nsew", pady=(4, 10))
        source_box.configure(state="disabled")
        self.source_box = source_box

        ttk.Label(container, text="Translation").grid(row=2, column=0, sticky="w")
        translation_box = tk.Text(container, height=12, wrap="word", undo=False)
        translation_box.grid(row=3, column=0, sticky="nsew", pady=(4, 10))
        self.translation_box = translation_box

        buttons = ttk.Frame(container)
        buttons.grid(row=4, column=0, sticky="e")

        ttk.Button(
            buttons,
            text="Copy translation",
            command=lambda: self.clipboard.set_text(translation_box.get("1.0", "end").strip()),
        ).pack(side="left", padx=(0, 8))

        window.protocol("WM_DELETE_WINDOW", self.hide)
        window.bind("<Escape>", lambda _event: self.hide())

        ttk.Button(buttons, text="Close", command=self.hide).pack(side="left")

        return window
