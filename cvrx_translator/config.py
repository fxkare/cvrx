from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any


APP_DIR_NAME = "CVRX Translator"
SETTINGS_FILE_NAME = "settings.json"


def default_settings_path() -> Path:
    base = os.environ.get("APPDATA")
    if not base:
        base = str(Path.home() / "AppData" / "Roaming")
    return Path(base) / APP_DIR_NAME / SETTINGS_FILE_NAME


@dataclass(slots=True)
class Settings:
    provider: str = "google_free"
    target_language: str = "TR"
    source_language: str = ""
    fallback_to_google_web: bool = True
    browser_command: str = ""
    deepl_api_key: str = ""
    deepl_use_free_api: bool = True
    microsoft_key: str = ""
    microsoft_region: str = ""
    libretranslate_url: str = "http://localhost:5000/translate"
    ocr_provider: str = "auto"
    windows_ocr_language: str = "tr"
    powershell_command: str = "powershell.exe"
    ocr_languages: str = "eng+tur"
    tesseract_command: str = "tesseract"
    mouse_region_width: int = 760
    mouse_region_height: int = 320
    translate_selection_hotkey: str = "Ctrl+Alt+T"
    screen_ocr_hotkey: str = "Ctrl+Alt+O"
    image_ocr_hotkey: str = "Ctrl+Alt+R"
    show_main_hotkey: str = "Ctrl+Alt+C"

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or default_settings_path()
        data: dict[str, Any] = {}
        if path.exists():
            with path.open("r", encoding="utf-8-sig") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                data = loaded

        valid_names = {field.name for field in fields(cls)}
        filtered = {key: value for key, value in data.items() if key in valid_names}
        if filtered.get("provider") == "google_web":
            filtered["provider"] = "google_free"
        if filtered.get("provider") == "none" and "fallback_to_google_web" not in data:
            filtered["provider"] = "google_free"
        settings = cls(**filtered)
        settings.apply_environment()

        if not path.exists():
            settings.save(path)

        return settings

    def apply_environment(self) -> None:
        if not self.deepl_api_key:
            self.deepl_api_key = os.environ.get("DEEPL_API_KEY", "")
        if not self.microsoft_key:
            self.microsoft_key = os.environ.get("AZURE_TRANSLATOR_KEY", "")
        if not self.microsoft_region:
            self.microsoft_region = os.environ.get("AZURE_TRANSLATOR_REGION", "")

    def save(self, path: Path | None = None) -> None:
        path = path or default_settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2)
            f.write("\n")
