from __future__ import annotations

import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

from .config import default_settings_path


def log_path() -> Path:
    return default_settings_path().parent / "cvrx.log"


def log_exception(context: str, exc: BaseException) -> None:
    try:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now().isoformat(timespec='seconds')}] {context}\n")
            f.write(f"{type(exc).__name__}: {exc}\n")
            f.write("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
            f.write("\n")
    except Exception:
        pass


def install_global_exception_logging() -> None:
    def handle_exception(exc_type, exc, exc_traceback) -> None:  # noqa: ANN001
        log_exception("Unhandled exception", exc)
        sys.__excepthook__(exc_type, exc, exc_traceback)

    def handle_thread_exception(args: threading.ExceptHookArgs) -> None:
        log_exception(f"Unhandled thread exception in {args.thread.name}", args.exc_value)

    sys.excepthook = handle_exception
    threading.excepthook = handle_thread_exception
