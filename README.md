# CVRX Translator

Windows-first desktop translator prototype.

The app is designed to work above browsers and ordinary desktop apps by using
global hotkeys, clipboard selection capture, screen-region capture, OCR, and a
pluggable translation backend.

## Current MVP

- `Ctrl+Alt+T`: translate the currently selected text by default.
- `Ctrl+Alt+O`: draw a screen rectangle by default, then the app captures that area in the background, OCRs it, and translates it.
- `Ctrl+Alt+R`: select a rectangle over an image by default, then the app
  captures that area in the background, OCRs it, and translates it.
- `Ctrl+Alt+C`: show the hidden/main CVRX window by default.
- Settings, Hotkeys, and Info are opened from separate main-window buttons.
- Hotkeys are configurable from the Hotkeys window. If Windows cannot register
  a hotkey, the app shows a warning because another application may already use it.
- Always-on-top popup with source text, translated text, copy, and close.
- Translation providers: Google Translate, DeepL, Microsoft Translator,
  LibreTranslate, or no-op.
- OCR provider: Windows OCR first, with Tesseract command-line fallback.

## Requirements

- Windows 10/11.
- Python 3.13 64-bit.
- A project-local `.venv` created from Python 3.13.
- Python packages: PyInstaller, Pillow, psutil.
- Optional: Tesseract OCR installed and available on `PATH` for fallback OCR.

Use only the project `.venv` for development and packaging:

```powershell
& "C:\Users\sxkare\AppData\Local\Programs\Python\Python313\python.exe" -m venv .venv
& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip pyinstaller pillow psutil
& ".\.venv\Scripts\python.exe" main.py
```

Run tests and build from the same `.venv`:

```powershell
& ".\.venv\Scripts\python.exe" -m unittest discover -s tests
& ".\.venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean CVRXTranslator.spec
```

The packaged app is created at `dist\CVRXTranslator\CVRXTranslator.exe`.

## Project Info

sybaskan tarafindan Codex araciligiyla gelistirilmistir.

GitHub: <https://github.com/sybaskan/cvrx>

## Configuration

On first run the app creates:

```text
%APPDATA%\CVRX Translator\settings.json
```

You can also copy `settings.example.json` and edit the values.

Important fields:

- `provider`: `google_free`, `none`, `deepl`, `microsoft`, or `libretranslate`.
- `target_language`: `TR` for DeepL, `tr` for Microsoft/LibreTranslate.
- `fallback_to_google_web`: open Google Translate when an API provider has no key.
- `browser_command`: optional full path to Chrome/Edge.
- `deepl_api_key`: DeepL API key.
- `microsoft_key`: Azure Translator key.
- `microsoft_region`: Azure region, if your resource requires it.
- `libretranslate_url`: default `http://localhost:5000/translate`.
- `ocr_provider`: `auto`, `windows`, or `tesseract`.
- `windows_ocr_language`: Windows OCR language tag, for example `tr` or `en`.
- `ocr_languages`: Tesseract language codes such as `eng+tur`.
- `tesseract_command`: usually `tesseract`.
- `translate_selection_hotkey`: default `Ctrl+Alt+T`.
- `screen_ocr_hotkey`: default `Ctrl+Alt+O`.
- `image_ocr_hotkey`: default `Ctrl+Alt+R`.
- `show_main_hotkey`: default `Ctrl+Alt+C`.

Supported hotkey modifiers are `Ctrl`, `Alt`, `Shift`, and `Win`. `Fn` is not a
reliable Windows global hotkey modifier and is intentionally rejected.

Environment variables can also provide API keys:

- `DEEPL_API_KEY`
- `AZURE_TRANSLATOR_KEY`
- `AZURE_TRANSLATOR_REGION`

## Notes

The selected-text hotkey uses a controlled `Ctrl+C` fallback. It restores text
clipboard content after reading, but the first prototype does not preserve rich
clipboard formats such as images or formatted HTML. OCR is the universal
fallback for apps that render text as pixels, including many games, video
players, and custom browser canvases.
