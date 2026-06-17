from __future__ import annotations

import ctypes
import threading
from collections.abc import Callable
from ctypes import wintypes
from dataclasses import dataclass


MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

HOTKEY_TRANSLATE_SELECTION = 1
HOTKEY_SCREEN_OCR = 2
HOTKEY_IMAGE_OCR = 3
HOTKEY_SHOW_MAIN = 4
DEFAULT_TRANSLATE_SELECTION_HOTKEY = "Ctrl+Alt+T"
DEFAULT_SCREEN_OCR_HOTKEY = "Ctrl+Alt+O"
DEFAULT_IMAGE_OCR_HOTKEY = "Ctrl+Alt+R"
DEFAULT_SHOW_MAIN_HOTKEY = "Ctrl+Alt+C"


MODIFIER_ALIASES = {
    "CTRL": ("Ctrl", MOD_CONTROL),
    "CONTROL": ("Ctrl", MOD_CONTROL),
    "ALT": ("Alt", MOD_ALT),
    "SHIFT": ("Shift", MOD_SHIFT),
    "WIN": ("Win", MOD_WIN),
    "WINDOWS": ("Win", MOD_WIN),
}

KEY_ALIASES = {
    "SPACE": ("Space", 0x20),
    "TAB": ("Tab", 0x09),
    "ENTER": ("Enter", 0x0D),
    "RETURN": ("Enter", 0x0D),
    "ESC": ("Esc", 0x1B),
    "ESCAPE": ("Esc", 0x1B),
    "BACKSPACE": ("Backspace", 0x08),
    "DELETE": ("Delete", 0x2E),
    "DEL": ("Delete", 0x2E),
    "INSERT": ("Insert", 0x2D),
    "INS": ("Insert", 0x2D),
    "HOME": ("Home", 0x24),
    "END": ("End", 0x23),
    "PAGEUP": ("PageUp", 0x21),
    "PAGEDOWN": ("PageDown", 0x22),
    "UP": ("Up", 0x26),
    "DOWN": ("Down", 0x28),
    "LEFT": ("Left", 0x25),
    "RIGHT": ("Right", 0x27),
}


user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", POINT),
    ]


user32.RegisterHotKey.argtypes = [
    wintypes.HWND,
    ctypes.c_int,
    wintypes.UINT,
    wintypes.UINT,
]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.GetMessageW.argtypes = [
    ctypes.POINTER(MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
]
user32.GetMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(MSG)]
user32.DispatchMessageW.restype = wintypes.LPARAM
user32.PostThreadMessageW.argtypes = [
    wintypes.DWORD,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
user32.PostThreadMessageW.restype = wintypes.BOOL
kernel32.GetCurrentThreadId.argtypes = []
kernel32.GetCurrentThreadId.restype = wintypes.DWORD


@dataclass(frozen=True, slots=True)
class HotkeyBinding:
    hotkey_id: int
    label: str
    text: str
    modifiers: int
    key: int


def build_hotkey_bindings(
    translate_selection_hotkey: str = DEFAULT_TRANSLATE_SELECTION_HOTKEY,
    screen_ocr_hotkey: str = DEFAULT_SCREEN_OCR_HOTKEY,
    image_ocr_hotkey: str = DEFAULT_IMAGE_OCR_HOTKEY,
    show_main_hotkey: str = DEFAULT_SHOW_MAIN_HOTKEY,
) -> dict[int, HotkeyBinding]:
    return {
        HOTKEY_TRANSLATE_SELECTION: parse_hotkey(
            HOTKEY_TRANSLATE_SELECTION,
            "Translate selected text",
            translate_selection_hotkey,
        ),
        HOTKEY_SCREEN_OCR: parse_hotkey(
            HOTKEY_SCREEN_OCR,
            "Screen OCR",
            screen_ocr_hotkey,
        ),
        HOTKEY_IMAGE_OCR: parse_hotkey(
            HOTKEY_IMAGE_OCR,
            "Image OCR",
            image_ocr_hotkey,
        ),
        HOTKEY_SHOW_MAIN: parse_hotkey(
            HOTKEY_SHOW_MAIN,
            "Show main window",
            show_main_hotkey,
        ),
    }


def normalize_hotkey_text(text: str) -> str:
    return _parse_hotkey_text(text)[2]


def parse_hotkey(hotkey_id: int, label: str, text: str) -> HotkeyBinding:
    modifiers, key, normalized = _parse_hotkey_text(text)
    return HotkeyBinding(
        hotkey_id=hotkey_id,
        label=label,
        text=normalized,
        modifiers=modifiers,
        key=key,
    )


def _parse_hotkey_text(text: str) -> tuple[int, int, str]:
    raw_parts = [part.strip() for part in (text or "").replace("-", "+").split("+")]
    parts = [part for part in raw_parts if part]
    if not parts:
        raise ValueError("Hotkey cannot be empty.")

    modifiers = 0
    modifier_names: list[str] = []
    key: int | None = None
    key_name = ""

    for part in parts:
        token = part.upper()
        if token == "FN":
            raise ValueError("Fn cannot be used as a reliable Windows global hotkey modifier.")
        if token in MODIFIER_ALIASES:
            modifier_name, modifier_value = MODIFIER_ALIASES[token]
            if modifiers & modifier_value:
                continue
            modifiers |= modifier_value
            modifier_names.append(modifier_name)
            continue
        if key is not None:
            raise ValueError(f"Hotkey has more than one main key: {text}")
        key_name, key = _parse_key(token)

    if key is None:
        raise ValueError(f"Hotkey needs a main key: {text}")
    if modifiers == 0:
        raise ValueError(f"Hotkey needs at least one modifier: {text}")

    ordered_modifier_names = [
        name
        for name, value in (("Ctrl", MOD_CONTROL), ("Alt", MOD_ALT), ("Shift", MOD_SHIFT), ("Win", MOD_WIN))
        if modifiers & value
    ]
    return modifiers, key, "+".join([*ordered_modifier_names, key_name])


def _parse_key(token: str) -> tuple[str, int]:
    if len(token) == 1 and token.isalpha():
        return token, ord(token)
    if len(token) == 1 and token.isdigit():
        return token, ord(token)
    if token.startswith("F") and token[1:].isdigit():
        function_key = int(token[1:])
        if 1 <= function_key <= 24:
            return f"F{function_key}", 0x70 + function_key - 1
    if token in KEY_ALIASES:
        return KEY_ALIASES[token]
    raise ValueError(f"Unsupported hotkey key: {token}")


class HotkeyManager:
    def __init__(
        self,
        callbacks: dict[int, Callable[[], None]],
        bindings: dict[int, HotkeyBinding],
    ) -> None:
        self._callbacks = callbacks
        self._bindings = bindings
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._ready = threading.Event()
        self._error: str | None = None
        self._registered: list[int] = []

    @property
    def error(self) -> str | None:
        return self._error

    def start(self) -> None:
        self._ready.clear()
        self._error = None
        self._registered = []
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=2)

    def stop(self) -> None:
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        if self._thread:
            self._thread.join(timeout=1)
        self._thread = None
        self._thread_id = 0

    def _run(self) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()
        try:
            errors: list[str] = []
            for binding in self._bindings.values():
                try:
                    self._register(binding)
                except RuntimeError as exc:
                    errors.append(str(exc))
            if errors:
                self._error = "\n".join(errors)
            self._ready.set()

            msg = MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0):
                if msg.message == WM_HOTKEY:
                    callback = self._callbacks.get(int(msg.wParam))
                    if callback:
                        callback()
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as exc:  # noqa: BLE001 - surface hotkey setup failures to UI.
            self._error = str(exc)
            self._ready.set()
        finally:
            for hotkey_id in self._registered:
                user32.UnregisterHotKey(None, hotkey_id)

    def _register(self, binding: HotkeyBinding) -> None:
        modifiers = binding.modifiers | MOD_NOREPEAT
        if not user32.RegisterHotKey(None, binding.hotkey_id, modifiers, binding.key):
            raise RuntimeError(
                f"{binding.label}: {binding.text} could not be registered. "
                "Another application may already be using this hotkey."
            )
        self._registered.append(binding.hotkey_id)
