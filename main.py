import os
import sys
from pathlib import Path

from cvrx_translator.diagnostics import install_global_exception_logging, log_exception


def _configure_tcl_tk() -> None:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        base = Path(local_app_data) / "Programs" / "Python" / "Python313" / "tcl"
        os.environ["TCL_LIBRARY"] = str(base / "tcl8.6")
        os.environ["TK_LIBRARY"] = str(base / "tk8.6")
        return

    candidates = [Path(sys.base_prefix) / "tcl", Path(sys.prefix) / "tcl"]
    for base in candidates:
        tcl_dir = base / "tcl8.6"
        tk_dir = base / "tk8.6"
        try:
            has_tcl_tk = (tcl_dir / "init.tcl").exists() and (tk_dir / "tk.tcl").exists()
        except OSError:
            has_tcl_tk = False
        if has_tcl_tk:
            os.environ["TCL_LIBRARY"] = str(tcl_dir)
            os.environ["TK_LIBRARY"] = str(tk_dir)
            return


install_global_exception_logging()
_configure_tcl_tk()

try:
    from cvrx_translator.single_instance import SingleInstance
except Exception as exc:
    log_exception("Single-instance setup import failed", exc)
    raise

_single_instance = SingleInstance()
if not _single_instance.acquire():
    sys.exit(0)

try:
    from cvrx_translator.app import main
except Exception as exc:
    log_exception("Startup import failed", exc)
    _single_instance.release()
    raise


if __name__ == "__main__":
    try:
        main(_single_instance)
    finally:
        _single_instance.release()
