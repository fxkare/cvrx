import unittest

from cvrx_translator.hotkeys import (
    HOTKEY_IMAGE_OCR,
    HOTKEY_SCREEN_OCR,
    HOTKEY_SHOW_MAIN,
    HOTKEY_TRANSLATE_SELECTION,
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    build_hotkey_bindings,
    normalize_hotkey_text,
)


class HotkeyParsingTests(unittest.TestCase):
    def test_default_hotkeys_are_normalized(self) -> None:
        bindings = build_hotkey_bindings()

        self.assertEqual(bindings[HOTKEY_TRANSLATE_SELECTION].text, "Ctrl+Alt+T")
        self.assertEqual(bindings[HOTKEY_SCREEN_OCR].text, "Ctrl+Alt+O")
        self.assertEqual(bindings[HOTKEY_IMAGE_OCR].text, "Ctrl+Alt+R")
        self.assertEqual(bindings[HOTKEY_SHOW_MAIN].text, "Ctrl+Alt+C")

    def test_ctrl_alt_shift_hotkey_is_supported(self) -> None:
        self.assertEqual(normalize_hotkey_text("ctrl+alt+shift+o"), "Ctrl+Alt+Shift+O")

    def test_alt_letter_hotkey_is_supported_but_not_default(self) -> None:
        bindings = build_hotkey_bindings("Alt+T", "Alt+O", "Alt+R", "Alt+C")

        self.assertEqual(bindings[HOTKEY_TRANSLATE_SELECTION].modifiers, MOD_ALT)
        self.assertEqual(bindings[HOTKEY_TRANSLATE_SELECTION].key, ord("T"))
        self.assertEqual(bindings[HOTKEY_SCREEN_OCR].text, "Alt+O")
        self.assertEqual(bindings[HOTKEY_IMAGE_OCR].text, "Alt+R")
        self.assertEqual(bindings[HOTKEY_SHOW_MAIN].text, "Alt+C")

    def test_fn_modifier_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Fn cannot be used"):
            normalize_hotkey_text("Fn+T")

    def test_hotkey_must_have_modifier(self) -> None:
        with self.assertRaisesRegex(ValueError, "at least one modifier"):
            normalize_hotkey_text("T")

    def test_modifier_flags_are_combined(self) -> None:
        bindings = build_hotkey_bindings(
            "Ctrl+Shift+T",
            "Ctrl+Alt+Shift+O",
            "Ctrl+Alt+R",
            "Ctrl+Alt+C",
        )

        self.assertEqual(
            bindings[HOTKEY_TRANSLATE_SELECTION].modifiers,
            MOD_CONTROL | MOD_SHIFT,
        )
        self.assertEqual(
            bindings[HOTKEY_SCREEN_OCR].modifiers,
            MOD_CONTROL | MOD_ALT | MOD_SHIFT,
        )


if __name__ == "__main__":
    unittest.main()
