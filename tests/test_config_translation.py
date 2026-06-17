import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from cvrx_translator.config import Settings
from cvrx_translator.translation import (
    GoogleFreeTranslator,
    GoogleWebTranslator,
    NullTranslator,
    build_translator,
)


class SettingsTests(unittest.TestCase):
    def test_load_filters_unknown_fields_and_migrates_old_none_provider(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(
                json.dumps({"provider": "none", "target_language": "TR", "unknown": True}),
                encoding="utf-8",
            )

            settings = Settings.load(path)

        self.assertEqual(settings.provider, "google_free")
        self.assertEqual(settings.target_language, "TR")

    def test_load_preserves_explicit_none_provider_after_migration_field_exists(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(
                json.dumps(
                    {
                        "provider": "none",
                        "target_language": "TR",
                        "fallback_to_google_web": True,
                    }
                ),
                encoding="utf-8",
            )

            settings = Settings.load(path)

        self.assertEqual(settings.provider, "none")

    def test_load_migrates_google_web_provider_to_popup_provider(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(
                json.dumps({"provider": "google_web", "target_language": "TR"}),
                encoding="utf-8",
            )

            settings = Settings.load(path)

        self.assertEqual(settings.provider, "google_free")

    def test_load_accepts_utf8_bom_settings_file(self) -> None:
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            data = json.dumps({"provider": "none", "fallback_to_google_web": False})
            path.write_bytes(b"\xef\xbb\xbf" + data.encode("utf-8"))

            settings = Settings.load(path)

        self.assertEqual(settings.provider, "none")


class TranslationFactoryTests(unittest.TestCase):
    def test_default_provider_is_null_translator(self) -> None:
        translator = build_translator(Settings(provider="none", target_language="TR"))

        self.assertIsInstance(translator, NullTranslator)
        self.assertIn("hello", translator.translate("hello"))

    def test_google_free_translator_parses_google_response(self) -> None:
        with patch(
            "cvrx_translator.translation._get",
            return_value='[[["Merhaba dünya","Hello world",null,null,10]],null,"en"]',
        ):
            translated = GoogleFreeTranslator(target_language="tr").translate("Hello world")

        self.assertEqual(translated, "Merhaba dünya")

    def test_google_web_translator_returns_translation_not_status_text(self) -> None:
        with (
            patch(
                "cvrx_translator.translation._get",
                return_value='[[["Merhaba dünya","Hello world",null,null,10]],null,"en"]',
            ),
            patch.object(GoogleWebTranslator, "_open_url"),
        ):
            translated = GoogleWebTranslator(target_language="tr").translate("Hello world")

        self.assertEqual(translated, "Merhaba dünya")


if __name__ == "__main__":
    unittest.main()
