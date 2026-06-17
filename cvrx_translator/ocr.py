from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Protocol

from PIL import Image, ImageOps


class OcrError(RuntimeError):
    pass


class OcrEngine(Protocol):
    def recognize(self, image: Image.Image) -> str:
        ...


def hidden_subprocess_kwargs() -> dict[str, object]:
    if os.name != "nt":
        return {}

    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE
    return {
        "creationflags": subprocess.CREATE_NO_WINDOW,
        "startupinfo": startupinfo,
    }


class CompositeOcrEngine:
    def __init__(self, engines: list[OcrEngine]) -> None:
        self.engines = engines

    def recognize(self, image: Image.Image) -> str:
        errors: list[str] = []
        for engine in self.engines:
            name = engine.__class__.__name__.replace("OcrEngine", "")
            try:
                text = engine.recognize(image).strip()
            except OcrError as exc:
                errors.append(f"{name}: {exc}")
                continue
            if text:
                return text
            errors.append(f"{name}: no text found")

        detail = "; ".join(errors) if errors else "no OCR engines are configured"
        raise OcrError(f"OCR failed. {detail}")


class WindowsOcrEngine:
    def __init__(
        self,
        language_tag: str = "tr",
        powershell_command: str = "powershell.exe",
    ) -> None:
        self.language_tag = language_tag
        self.powershell_command = powershell_command

    def recognize(self, image: Image.Image) -> str:
        command = self._resolve_command()
        prepared = self._prepare_image(image)
        temp_path: Path | None = None

        try:
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
                temp_path = Path(f.name)
            prepared.save(temp_path)

            env = os.environ.copy()
            env["CVRX_OCR_IMAGE"] = str(temp_path)
            env["CVRX_OCR_LANGUAGE"] = self.language_tag
            result = subprocess.run(
                [
                    command,
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    WINDOWS_OCR_SCRIPT,
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
                check=False,
                env=env,
                **hidden_subprocess_kwargs(),
            )
            if result.returncode != 0:
                detail = (result.stderr or result.stdout).strip()
                raise OcrError(detail or "Windows OCR failed.")
            return result.stdout.strip()
        finally:
            if temp_path:
                temp_path.unlink(missing_ok=True)

    def _resolve_command(self) -> str:
        if Path(self.powershell_command).exists():
            return self.powershell_command
        found = shutil.which(self.powershell_command)
        if found:
            return found
        raise OcrError("PowerShell was not found, so Windows OCR cannot run.")

    @staticmethod
    def _prepare_image(image: Image.Image) -> Image.Image:
        prepared = image.convert("RGB")
        width, height = prepared.size
        max_dimension = 2400

        if width < 900 or height < 240:
            scale = min(3.0, max(1.5, 900 / max(width, 1), 240 / max(height, 1)))
            next_width = int(width * scale)
            next_height = int(height * scale)
            if max(next_width, next_height) > max_dimension:
                scale = max_dimension / max(next_width, next_height)
                next_width = int(next_width * scale)
                next_height = int(next_height * scale)
            prepared = prepared.resize((next_width, next_height), Image.Resampling.LANCZOS)

        return ImageOps.autocontrast(prepared.convert("L")).convert("RGB")


class TesseractOcrEngine:
    def __init__(self, command: str = "tesseract", languages: str = "eng+tur") -> None:
        self.command = command
        self.languages = languages

    def recognize(self, image: Image.Image) -> str:
        command = self._resolve_command()
        processed = self._preprocess(image)
        temp_path: Path | None = None

        try:
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
                temp_path = Path(f.name)
            processed.save(temp_path)

            args = [
                command,
                str(temp_path),
                "stdout",
                "-l",
                self.languages,
                "--psm",
                "6",
            ]
            result = subprocess.run(
                args,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
                **hidden_subprocess_kwargs(),
            )
            if result.returncode != 0:
                detail = (result.stderr or result.stdout).strip()
                raise OcrError(detail or "Tesseract OCR failed.")
            return result.stdout.strip()
        finally:
            if temp_path:
                temp_path.unlink(missing_ok=True)

    def _resolve_command(self) -> str:
        if Path(self.command).exists():
            return self.command
        found = shutil.which(self.command)
        if found:
            return found
        raise OcrError(
            "Tesseract is not installed or not on PATH. "
            "Install Tesseract OCR, then set tesseract_command in settings.json."
        )

    @staticmethod
    def _preprocess(image: Image.Image) -> Image.Image:
        gray = image.convert("L")
        gray = ImageOps.autocontrast(gray)
        width, height = gray.size
        if width < 1200:
            scale = min(3, max(2, 1200 // max(width, 1)))
            gray = gray.resize((width * scale, height * scale), Image.Resampling.LANCZOS)
        return gray


def build_ocr_engine(settings) -> OcrEngine:  # noqa: ANN001 - Settings import would only add coupling here.
    provider = settings.ocr_provider.lower().strip()
    engines: list[OcrEngine] = []

    if provider in ("auto", "windows"):
        engines.append(
            WindowsOcrEngine(
                language_tag=settings.windows_ocr_language,
                powershell_command=settings.powershell_command,
            )
        )
    if provider in ("auto", "tesseract"):
        engines.append(
            TesseractOcrEngine(
                command=settings.tesseract_command,
                languages=settings.ocr_languages,
            )
        )

    if not engines:
        raise OcrError(f"Unknown OCR provider: {settings.ocr_provider}")
    return CompositeOcrEngine(engines)


WINDOWS_OCR_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and
    $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await-WinRt($operation, [Type]$resultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($resultType)
    $iunknown = [System.Runtime.InteropServices.Marshal]::GetIUnknownForObject($operation)
    try {
        $typedOperation = [System.Runtime.InteropServices.Marshal]::GetObjectForIUnknown($iunknown)
        $task = $asTask.Invoke($null, @($typedOperation))
        $task.Wait()
        return $task.Result
    }
    finally {
        [System.Runtime.InteropServices.Marshal]::Release($iunknown) | Out-Null
    }
}

[Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.Streams.IRandomAccessStreamWithContentType, Windows.Storage.Streams, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Media.Ocr.OcrResult, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime] | Out-Null

$imagePath = $env:CVRX_OCR_IMAGE
$languageTag = $env:CVRX_OCR_LANGUAGE
if ([string]::IsNullOrWhiteSpace($imagePath)) {
    throw 'Image path was not provided.'
}

$engine = $null
if (-not [string]::IsNullOrWhiteSpace($languageTag)) {
    try {
        $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage(
            [Windows.Globalization.Language]::new($languageTag)
        )
    }
    catch {
        $engine = $null
    }
}
if ($null -eq $engine) {
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
}
if ($null -eq $engine) {
    throw 'No Windows OCR engine is available for this language.'
}

$file = Await-WinRt ([Windows.Storage.StorageFile]::GetFileFromPathAsync($imagePath)) ([Windows.Storage.StorageFile])
$stream = Await-WinRt ($file.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType])
$decoder = Await-WinRt ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await-WinRt ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$result = Await-WinRt ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
if ($null -ne $result.Text) {
    [Console]::Out.Write($result.Text)
}
"""
