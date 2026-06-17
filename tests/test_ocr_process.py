import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from cvrx_translator.ocr import TesseractOcrEngine, WindowsOcrEngine


def assert_hidden_windows_process(test_case: unittest.TestCase, kwargs: dict) -> None:
    if not hasattr(subprocess, "CREATE_NO_WINDOW"):
        return

    test_case.assertIn("creationflags", kwargs)
    test_case.assertEqual(
        kwargs["creationflags"] & subprocess.CREATE_NO_WINDOW,
        subprocess.CREATE_NO_WINDOW,
    )
    test_case.assertIn("startupinfo", kwargs)
    startupinfo = kwargs["startupinfo"]
    test_case.assertEqual(
        startupinfo.dwFlags & subprocess.STARTF_USESHOWWINDOW,
        subprocess.STARTF_USESHOWWINDOW,
    )
    test_case.assertEqual(startupinfo.wShowWindow, subprocess.SW_HIDE)


class OcrProcessTests(unittest.TestCase):
    def test_windows_ocr_runs_powershell_without_console_window(self) -> None:
        image = Image.new("RGB", (200, 80), "white")
        completed = SimpleNamespace(returncode=0, stdout="ok", stderr="")

        with (
            patch("cvrx_translator.ocr.shutil.which", return_value="powershell.exe"),
            patch("cvrx_translator.ocr.subprocess.run", return_value=completed) as run,
        ):
            text = WindowsOcrEngine().recognize(image)

        self.assertEqual(text, "ok")
        assert_hidden_windows_process(self, run.call_args.kwargs)

    def test_tesseract_runs_without_console_window(self) -> None:
        image = Image.new("RGB", (200, 80), "white")
        completed = SimpleNamespace(returncode=0, stdout="ok", stderr="")

        with (
            patch("cvrx_translator.ocr.shutil.which", return_value="tesseract.exe"),
            patch("cvrx_translator.ocr.subprocess.run", return_value=completed) as run,
        ):
            text = TesseractOcrEngine().recognize(image)

        self.assertEqual(text, "ok")
        assert_hidden_windows_process(self, run.call_args.kwargs)


if __name__ == "__main__":
    unittest.main()
