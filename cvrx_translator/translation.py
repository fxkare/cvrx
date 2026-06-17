from __future__ import annotations

import json
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .config import Settings


class TranslationError(RuntimeError):
    pass


class Translator(Protocol):
    def translate(self, text: str) -> str:
        ...


@dataclass(slots=True)
class NullTranslator:
    target_language: str

    def translate(self, text: str) -> str:
        return (
            "[Translation provider is not configured]\n\n"
            f"Target language: {self.target_language}\n\n"
            f"{text}"
        )


@dataclass(slots=True)
class GoogleFreeTranslator:
    target_language: str
    source_language: str = ""

    def translate(self, text: str) -> str:
        source = self._normalize_source_language(self.source_language)
        target = self._normalize_target_language(self.target_language)
        query = urllib.parse.urlencode(
            {
                "client": "gtx",
                "sl": source,
                "tl": target,
                "dt": "t",
                "q": text,
            }
        )
        data = _get(f"https://translate.googleapis.com/translate_a/single?{query}")
        try:
            parsed = json.loads(data)
            parts = [item[0] for item in parsed[0] if item and item[0]]
            translation = "".join(parts).strip()
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise TranslationError("Unexpected Google Translate response.") from exc

        if not translation:
            raise TranslationError("Google Translate returned an empty result.")
        return translation

    @staticmethod
    def _normalize_target_language(language: str) -> str:
        return (language or "tr").strip().lower()

    @staticmethod
    def _normalize_source_language(language: str) -> str:
        return (language or "auto").strip().lower()


@dataclass(slots=True)
class GoogleWebTranslator:
    target_language: str
    source_language: str = ""
    browser_command: str = ""

    def translate(self, text: str) -> str:
        source = self._normalize_source_language(self.source_language)
        target = self._normalize_target_language(self.target_language)
        query = urllib.parse.urlencode(
            {
                "sl": source,
                "tl": target,
                "text": text,
                "op": "translate",
            }
        )
        url = f"https://translate.google.com/?{query}"
        self._open_url(url)
        return GoogleFreeTranslator(
            target_language=self.target_language,
            source_language=self.source_language,
        ).translate(text)

    def _open_url(self, url: str) -> None:
        command = self._resolve_browser_command()
        if command:
            subprocess.Popen([command, url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        webbrowser.open(url, new=2, autoraise=True)

    def _resolve_browser_command(self) -> str:
        if self.browser_command:
            if Path(self.browser_command).exists():
                return self.browser_command
            found = shutil.which(self.browser_command)
            if found:
                return found

        for candidate in (
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        ):
            if Path(candidate).exists():
                return candidate
        return ""

    @staticmethod
    def _normalize_target_language(language: str) -> str:
        return (language or "tr").strip().lower()

    @staticmethod
    def _normalize_source_language(language: str) -> str:
        return (language or "auto").strip().lower()


@dataclass(slots=True)
class DeepLTranslator:
    api_key: str
    target_language: str
    source_language: str = ""
    use_free_api: bool = True

    def translate(self, text: str) -> str:
        if not self.api_key:
            raise TranslationError("DeepL API key is missing.")

        endpoint = (
            "https://api-free.deepl.com/v2/translate"
            if self.use_free_api
            else "https://api.deepl.com/v2/translate"
        )
        fields = {
            "auth_key": self.api_key,
            "text": text,
            "target_lang": self.target_language.upper(),
        }
        if self.source_language:
            fields["source_lang"] = self.source_language.upper()

        payload = urllib.parse.urlencode(fields).encode("utf-8")
        data = _post(endpoint, payload, {"Content-Type": "application/x-www-form-urlencoded"})
        try:
            parsed = json.loads(data)
            return parsed["translations"][0]["text"]
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise TranslationError("Unexpected DeepL response.") from exc


@dataclass(slots=True)
class MicrosoftTranslator:
    api_key: str
    target_language: str
    source_language: str = ""
    region: str = ""

    def translate(self, text: str) -> str:
        if not self.api_key:
            raise TranslationError("Microsoft Translator key is missing.")

        query = {"api-version": "3.0", "to": self.target_language.lower()}
        if self.source_language:
            query["from"] = self.source_language.lower()
        endpoint = "https://api.cognitive.microsofttranslator.com/translate"
        url = f"{endpoint}?{urllib.parse.urlencode(query)}"
        payload = json.dumps([{"Text": text}]).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Ocp-Apim-Subscription-Key": self.api_key,
        }
        if self.region:
            headers["Ocp-Apim-Subscription-Region"] = self.region

        data = _post(url, payload, headers)
        try:
            parsed = json.loads(data)
            return parsed[0]["translations"][0]["text"]
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise TranslationError("Unexpected Microsoft Translator response.") from exc


@dataclass(slots=True)
class LibreTranslateTranslator:
    url: str
    target_language: str
    source_language: str = ""

    def translate(self, text: str) -> str:
        payload = json.dumps(
            {
                "q": text,
                "source": self.source_language.lower() or "auto",
                "target": self.target_language.lower(),
                "format": "text",
            }
        ).encode("utf-8")
        data = _post(self.url, payload, {"Content-Type": "application/json"})
        try:
            parsed = json.loads(data)
            return parsed["translatedText"]
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise TranslationError("Unexpected LibreTranslate response.") from exc


def build_translator(settings: Settings) -> Translator:
    provider = settings.provider.lower().strip()
    if provider in (
        "google_free",
        "google_web",
        "google",
        "google_api_free",
        "chrome",
        "chrome_translate",
    ):
        return GoogleFreeTranslator(
            target_language=settings.target_language,
            source_language=settings.source_language,
        )
    if provider == "deepl":
        if not settings.deepl_api_key and settings.fallback_to_google_web:
            return GoogleFreeTranslator(
                target_language=settings.target_language,
                source_language=settings.source_language,
            )
        return DeepLTranslator(
            api_key=settings.deepl_api_key,
            target_language=settings.target_language,
            source_language=settings.source_language,
            use_free_api=settings.deepl_use_free_api,
        )
    if provider == "microsoft":
        if not settings.microsoft_key and settings.fallback_to_google_web:
            return GoogleFreeTranslator(
                target_language=settings.target_language,
                source_language=settings.source_language,
            )
        return MicrosoftTranslator(
            api_key=settings.microsoft_key,
            target_language=settings.target_language,
            source_language=settings.source_language,
            region=settings.microsoft_region,
        )
    if provider == "libretranslate":
        return LibreTranslateTranslator(
            url=settings.libretranslate_url,
            target_language=settings.target_language,
            source_language=settings.source_language,
        )
    return NullTranslator(settings.target_language)


def build_fallback_translator(settings: Settings) -> Translator:
    return GoogleFreeTranslator(
        target_language=settings.target_language,
        source_language=settings.source_language,
    )


def _post(url: str, payload: bytes, headers: dict[str, str]) -> str:
    request = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise TranslationError(f"HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise TranslationError(str(exc.reason)) from exc


def _get(url: str) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125 Safari/537.36"
            )
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise TranslationError(f"HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise TranslationError(str(exc.reason)) from exc
