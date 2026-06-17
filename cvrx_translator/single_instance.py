from __future__ import annotations

import ctypes
import os
from ctypes import wintypes


ERROR_ALREADY_EXISTS = 183
EVENT_MODIFY_STATE = 0x0002
SYNCHRONIZE = 0x00100000
WAIT_OBJECT_0 = 0
WAIT_TIMEOUT = 258


class SingleInstance:
    def __init__(
        self,
        mutex_name: str = r"Local\CVRXTranslatorSingleInstance",
        activation_event_name: str = r"Local\CVRXTranslatorShowMainWindow",
    ) -> None:
        self.mutex_name = mutex_name
        self.activation_event_name = activation_event_name
        self._mutex_handle: int | None = None
        self._event_handle: int | None = None

        if os.name == "nt":
            self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            self._kernel32.CreateMutexW.argtypes = [
                wintypes.LPVOID,
                wintypes.BOOL,
                wintypes.LPCWSTR,
            ]
            self._kernel32.CreateMutexW.restype = wintypes.HANDLE
            self._kernel32.CreateEventW.argtypes = [
                wintypes.LPVOID,
                wintypes.BOOL,
                wintypes.BOOL,
                wintypes.LPCWSTR,
            ]
            self._kernel32.CreateEventW.restype = wintypes.HANDLE
            self._kernel32.OpenEventW.argtypes = [
                wintypes.DWORD,
                wintypes.BOOL,
                wintypes.LPCWSTR,
            ]
            self._kernel32.OpenEventW.restype = wintypes.HANDLE
            self._kernel32.SetEvent.argtypes = [wintypes.HANDLE]
            self._kernel32.SetEvent.restype = wintypes.BOOL
            self._kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            self._kernel32.WaitForSingleObject.restype = wintypes.DWORD
            self._kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            self._kernel32.CloseHandle.restype = wintypes.BOOL
        else:
            self._kernel32 = None

    def acquire(self) -> bool:
        if os.name != "nt":
            return True

        mutex = self._kernel32.CreateMutexW(None, False, self.mutex_name)
        if not mutex:
            raise ctypes.WinError(ctypes.get_last_error())

        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            self._kernel32.CloseHandle(mutex)
            self.signal_existing_instance()
            return False

        event = self._kernel32.CreateEventW(None, False, False, self.activation_event_name)
        if not event:
            self._kernel32.CloseHandle(mutex)
            raise ctypes.WinError(ctypes.get_last_error())

        self._mutex_handle = int(mutex)
        self._event_handle = int(event)
        return True

    def signal_existing_instance(self) -> None:
        if os.name != "nt":
            return

        event = self._kernel32.OpenEventW(EVENT_MODIFY_STATE, False, self.activation_event_name)
        if event:
            self._kernel32.SetEvent(event)
            self._kernel32.CloseHandle(event)

    def consume_activation_signal(self) -> bool:
        if os.name != "nt" or not self._event_handle:
            return False

        result = self._kernel32.WaitForSingleObject(self._event_handle, 0)
        if result == WAIT_OBJECT_0:
            return True
        if result == WAIT_TIMEOUT:
            return False
        return False

    def release(self) -> None:
        if os.name != "nt":
            return

        for handle in (self._event_handle, self._mutex_handle):
            if handle:
                self._kernel32.CloseHandle(handle)
        self._event_handle = None
        self._mutex_handle = None
