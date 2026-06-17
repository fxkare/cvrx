from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes


user32 = ctypes.WinDLL("user32", use_last_error=True)

user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL


class ForegroundTracker:
    def __init__(self) -> None:
        self.own_pid = os.getpid()
        self.last_external_hwnd = 0

    def poll(self) -> None:
        hwnd = int(user32.GetForegroundWindow() or 0)
        if hwnd and not self.is_own_window(hwnd):
            self.last_external_hwnd = hwnd

    def activate_last_external_if_needed(self) -> None:
        current = int(user32.GetForegroundWindow() or 0)
        if current and not self.is_own_window(current):
            return
        if not self.last_external_hwnd or not user32.IsWindow(self.last_external_hwnd):
            return

        user32.SetForegroundWindow(self.last_external_hwnd)
        time.sleep(0.18)

    def is_own_window(self, hwnd: int) -> bool:
        if not hwnd:
            return False
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value) == self.own_pid
