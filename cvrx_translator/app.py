from __future__ import annotations

import threading
import time
import webbrowser
from collections.abc import Callable
from queue import Empty, Queue
import tkinter as tk
from tkinter import messagebox, ttk

from .capture import CaptureSelection, RegionSelector, grab_rect_for_ocr
from .clipboard import Clipboard, ClipboardError
from .config import Settings, default_settings_path
from .diagnostics import install_global_exception_logging, log_exception
from .hotkeys import (
    DEFAULT_IMAGE_OCR_HOTKEY,
    DEFAULT_SCREEN_OCR_HOTKEY,
    DEFAULT_SHOW_MAIN_HOTKEY,
    DEFAULT_TRANSLATE_SELECTION_HOTKEY,
    HOTKEY_IMAGE_OCR,
    HOTKEY_SCREEN_OCR,
    HOTKEY_SHOW_MAIN,
    HOTKEY_TRANSLATE_SELECTION,
    HotkeyBinding,
    HotkeyManager,
    build_hotkey_bindings,
)
from .ocr import OcrError, build_ocr_engine
from .popup import TranslationPopup
from .translation import TranslationError, build_fallback_translator, build_translator
from .ui_theme import BG, configure_ttk_style
from .window_focus import ForegroundTracker


GITHUB_URL = "https://github.com/fxkare/cvrx"


class TranslatorApp:
    def __init__(self, single_instance=None) -> None:  # noqa: ANN001 - optional Windows guard.
        self.root = tk.Tk()
        self.root.title("CVRX Translator")
        self.root.geometry("780x430")
        self.root.minsize(700, 390)
        self.root.configure(background=BG)
        self.root.report_callback_exception = self._handle_tk_exception
        configure_ttk_style(self.root)

        self.settings = Settings.load()
        self.clipboard = Clipboard()
        self.popup = TranslationPopup(self.root, self.clipboard)
        self.status_var = tk.StringVar(value="Hazir")
        self.hotkey_summary_var = tk.StringVar()
        self.provider_var = tk.StringVar(value=self.settings.provider)
        self.target_var = tk.StringVar(value=self.settings.target_language)
        self.deepl_key_var = tk.StringVar(value=self.settings.deepl_api_key)
        self.microsoft_key_var = tk.StringVar(value=self.settings.microsoft_key)
        self.microsoft_region_var = tk.StringVar(value=self.settings.microsoft_region)
        self.ocr_provider_var = tk.StringVar(value=self.settings.ocr_provider)
        self.windows_ocr_language_var = tk.StringVar(value=self.settings.windows_ocr_language)
        self.translate_hotkey_var = tk.StringVar(value=self.settings.translate_selection_hotkey)
        self.screen_ocr_hotkey_var = tk.StringVar(value=self.settings.screen_ocr_hotkey)
        self.image_ocr_hotkey_var = tk.StringVar(value=self.settings.image_ocr_hotkey)
        self.show_main_hotkey_var = tk.StringVar(value=self.settings.show_main_hotkey)
        self._update_hotkey_summary()
        self.ui_queue: Queue[Callable[[], None]] = Queue()
        self.foreground_tracker = ForegroundTracker()
        self.single_instance = single_instance
        self.settings_window: tk.Toplevel | None = None
        self.hotkeys_window: tk.Toplevel | None = None
        self.info_window: tk.Toplevel | None = None
        self._main_hidden_for_operation = False
        self._exiting = False

        self.hotkeys: HotkeyManager | None = None
        self._hotkey_callbacks = {
            HOTKEY_TRANSLATE_SELECTION: self._schedule_translate_selection,
            HOTKEY_SCREEN_OCR: self._schedule_screen_ocr,
            HOTKEY_IMAGE_OCR: self._schedule_image_ocr,
            HOTKEY_SHOW_MAIN: self._schedule_show_main_window,
        }

        self._build_window()
        self._restart_hotkeys(show_warning=True)
        self.root.protocol("WM_DELETE_WINDOW", self.hide_to_background)
        self.root.bind("<Escape>", lambda _event: self.hide_to_background())
        self.root.after(50, self._drain_ui_queue)
        self.root.after(200, self._poll_foreground_window)
        self.root.after(250, self._poll_single_instance_activation)

    def run(self) -> None:
        self.root.mainloop()

    def hide_to_background(self) -> None:
        self._save_settings_from_ui()
        self.popup.hide(notify=False)
        self._main_hidden_for_operation = False
        self.root.withdraw()

    def show_main_window(self) -> None:
        self._main_hidden_for_operation = False
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def exit_application(self) -> None:
        self._exiting = True
        self._save_settings_from_ui()
        self.popup.destroy()
        for window in (self.settings_window, self.hotkeys_window, self.info_window):
            if window and window.winfo_exists():
                window.destroy()
        if self.hotkeys:
            self.hotkeys.stop()
        self.root.destroy()

    def _build_window(self) -> None:
        shell = ttk.Frame(self.root, padding=18, style="App.TFrame")
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(0, weight=1)

        header = ttk.Frame(shell, padding=(20, 16), style="Header.TFrame")
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text="CVRX Translator", style="Title.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            header,
            text="Ekrandaki secili metni, resmi veya OCR alanini hizli cevirir.",
            style="Subtitle.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        panel = ttk.Frame(shell, padding=18, style="Panel.TFrame")
        panel.grid(row=1, column=0, sticky="nsew", pady=(14, 0))
        panel.columnconfigure(1, weight=1)
        shell.rowconfigure(1, weight=1)

        ttk.Label(panel, text="Ceviri ayarlari", style="Section.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )
        ttk.Label(panel, text="Provider", style="Field.TLabel").grid(row=1, column=0, sticky="w", pady=5)
        provider = ttk.Combobox(
            panel,
            textvariable=self.provider_var,
            values=("google_free", "none", "deepl", "microsoft", "libretranslate"),
            state="readonly",
        )
        provider.grid(row=1, column=1, sticky="ew", pady=5)

        ttk.Label(panel, text="Hedef dil", style="Field.TLabel").grid(row=2, column=0, sticky="w", pady=5)
        target = ttk.Entry(panel, textvariable=self.target_var)
        target.grid(row=2, column=1, sticky="ew", pady=5)

        actions = ttk.Frame(panel, style="ToolRow.TFrame")
        actions.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(18, 8))
        ttk.Button(
            actions,
            text="Metni cevir",
            command=self.translate_selection,
            style="Primary.TButton",
        ).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(actions, text="Ekran OCR", command=self.screen_ocr, style="Secondary.TButton").pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(actions, text="Resim OCR", command=self.image_ocr, style="Secondary.TButton").pack(
            side="left", padx=(0, 8)
        )

        ttk.Label(
            panel,
            textvariable=self.hotkey_summary_var,
            style="Muted.TLabel",
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(0, 14))

        tools = ttk.Frame(panel, style="ToolRow.TFrame")
        tools.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        ttk.Button(tools, text="Ayarlar", command=self.open_settings_window, style="Quiet.TButton").pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(tools, text="Kisayollar", command=self.open_hotkeys_window, style="Quiet.TButton").pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(tools, text="Bilgi", command=self.open_info_window, style="Quiet.TButton").pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(tools, text="Gizle", command=self.hide_to_background, style="Quiet.TButton").pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(tools, text="Cikis", command=self.exit_application, style="Danger.TButton").pack(side="left")

        status_bar = ttk.Frame(panel, padding=(12, 9), style="Status.TFrame")
        status_bar.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ttk.Label(status_bar, textvariable=self.status_var, style="Status.TLabel").pack(side="left")

    def open_settings_window(self) -> None:
        if self.settings_window and self.settings_window.winfo_exists():
            self.settings_window.deiconify()
            self.settings_window.lift()
            return

        window = tk.Toplevel(self.root)
        self.settings_window = window
        window.title("CVRX Ayarlar")
        window.geometry("700x460+140+120")
        window.minsize(600, 400)
        window.configure(background=BG)
        window.protocol("WM_DELETE_WINDOW", self._close_settings_window)
        window.bind("<Escape>", lambda _event: self._close_settings_window())

        shell = ttk.Frame(window, padding=16, style="App.TFrame")
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(0, weight=1)

        header = ttk.Frame(shell, padding=(18, 14), style="Header.TFrame")
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text="Ayarlar", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            header,
            text="Ceviri servisleri ve OCR motoru burada duzenlenir.",
            style="Subtitle.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        frame = ttk.Frame(shell, padding=18, style="Panel.TFrame")
        frame.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        frame.columnconfigure(1, weight=1)
        shell.rowconfigure(1, weight=1)

        ttk.Label(frame, text="Provider Settings", style="Section.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )
        ttk.Label(frame, text="DeepL API key", style="Field.TLabel").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=self.deepl_key_var, show="*").grid(
            row=1, column=1, sticky="ew", pady=4
        )
        ttk.Label(frame, text="Microsoft key", style="Field.TLabel").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=self.microsoft_key_var, show="*").grid(
            row=2, column=1, sticky="ew", pady=4
        )
        ttk.Label(frame, text="Microsoft region", style="Field.TLabel").grid(row=3, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=self.microsoft_region_var).grid(
            row=3, column=1, sticky="ew", pady=4
        )

        ttk.Label(frame, text="OCR Settings", style="Section.TLabel").grid(
            row=4, column=0, columnspan=2, sticky="w", pady=(16, 8)
        )
        ttk.Label(frame, text="OCR provider", style="Field.TLabel").grid(row=5, column=0, sticky="w", pady=4)
        ttk.Combobox(
            frame,
            textvariable=self.ocr_provider_var,
            values=("auto", "windows", "tesseract"),
            state="readonly",
        ).grid(row=5, column=1, sticky="ew", pady=4)
        ttk.Label(frame, text="Windows OCR language", style="Field.TLabel").grid(
            row=6, column=0, sticky="w", pady=4
        )
        ttk.Entry(frame, textvariable=self.windows_ocr_language_var).grid(
            row=6, column=1, sticky="ew", pady=4
        )

        ttk.Label(frame, text="Settings file", style="Field.TLabel").grid(
            row=7, column=0, sticky="nw", pady=(16, 4)
        )
        ttk.Label(frame, text=str(default_settings_path()), wraplength=460, style="Muted.TLabel").grid(
            row=7, column=1, sticky="w", pady=(16, 4)
        )

        actions = ttk.Frame(frame, style="ToolRow.TFrame")
        actions.grid(row=8, column=1, sticky="w", pady=(14, 0))
        ttk.Button(actions, text="Kaydet", command=self.save_settings, style="Primary.TButton").pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(actions, text="Kapat", command=self._close_settings_window, style="Quiet.TButton").pack(
            side="left"
        )

    def _close_settings_window(self) -> None:
        if self.settings_window and self.settings_window.winfo_exists():
            self.settings_window.destroy()
        self.settings_window = None

    def open_hotkeys_window(self) -> None:
        if self.hotkeys_window and self.hotkeys_window.winfo_exists():
            self.hotkeys_window.deiconify()
            self.hotkeys_window.lift()
            return

        window = tk.Toplevel(self.root)
        self.hotkeys_window = window
        window.title("CVRX Kisayollar")
        window.geometry("700x430+170+150")
        window.minsize(600, 380)
        window.configure(background=BG)
        window.protocol("WM_DELETE_WINDOW", self._close_hotkeys_window)
        window.bind("<Escape>", lambda _event: self._close_hotkeys_window())

        shell = ttk.Frame(window, padding=16, style="App.TFrame")
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(0, weight=1)

        header = ttk.Frame(shell, padding=(18, 14), style="Header.TFrame")
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text="Kisayollar", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            header,
            text="Windows tarafindan alinabilen global tus kombinasyonlarini belirleyin.",
            style="Subtitle.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        frame = ttk.Frame(shell, padding=18, style="Panel.TFrame")
        frame.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        frame.columnconfigure(1, weight=1)
        shell.rowconfigure(1, weight=1)

        ttk.Label(frame, text="Hotkey Settings", style="Section.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )
        ttk.Label(frame, text="Translate selected text", style="Field.TLabel").grid(
            row=1, column=0, sticky="w", pady=4
        )
        ttk.Entry(frame, textvariable=self.translate_hotkey_var).grid(
            row=1, column=1, sticky="ew", pady=4
        )
        ttk.Label(frame, text="Screen OCR", style="Field.TLabel").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=self.screen_ocr_hotkey_var).grid(
            row=2, column=1, sticky="ew", pady=4
        )
        ttk.Label(frame, text="Image OCR", style="Field.TLabel").grid(row=3, column=0, sticky="w", pady=4)
        ttk.Entry(frame, textvariable=self.image_ocr_hotkey_var).grid(
            row=3, column=1, sticky="ew", pady=4
        )
        ttk.Label(frame, text="Show main window", style="Field.TLabel").grid(
            row=4, column=0, sticky="w", pady=4
        )
        ttk.Entry(frame, textvariable=self.show_main_hotkey_var).grid(
            row=4, column=1, sticky="ew", pady=4
        )
        ttk.Label(
            frame,
            text="Examples: Ctrl+Alt+C, Ctrl+Alt+T, Ctrl+Alt+R, Ctrl+Alt+Shift+O, Alt+T",
            style="Muted.TLabel",
        ).grid(row=5, column=1, sticky="w", pady=(4, 10))

        actions = ttk.Frame(frame, style="ToolRow.TFrame")
        actions.grid(row=6, column=1, sticky="w", pady=(10, 0))
        ttk.Button(actions, text="Kaydet", command=self.save_settings, style="Primary.TButton").pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(actions, text="Kapat", command=self._close_hotkeys_window, style="Quiet.TButton").pack(
            side="left"
        )

    def _close_hotkeys_window(self) -> None:
        if self.hotkeys_window and self.hotkeys_window.winfo_exists():
            self.hotkeys_window.destroy()
        self.hotkeys_window = None

    def open_info_window(self) -> None:
        if self.info_window and self.info_window.winfo_exists():
            self.info_window.deiconify()
            self.info_window.lift()
            return

        window = tk.Toplevel(self.root)
        self.info_window = window
        window.title("CVRX Bilgi")
        window.geometry("600x320+200+180")
        window.minsize(500, 280)
        window.configure(background=BG)
        window.protocol("WM_DELETE_WINDOW", self._close_info_window)
        window.bind("<Escape>", lambda _event: self._close_info_window())

        shell = ttk.Frame(window, padding=16, style="App.TFrame")
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(0, weight=1)

        header = ttk.Frame(shell, padding=(18, 14), style="Header.TFrame")
        header.grid(row=0, column=0, sticky="ew")
        ttk.Label(header, text="CVRX Translator", style="Title.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(header, text="Masaustu icin hizli ceviri yardimcisi.", style="Subtitle.TLabel").grid(
            row=1, column=0, sticky="w", pady=(4, 0)
        )

        frame = ttk.Frame(shell, padding=18, style="Panel.TFrame")
        frame.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        frame.columnconfigure(0, weight=1)
        shell.rowconfigure(1, weight=1)

        ttk.Label(
            frame,
            text="sybaskan tarafından Codex aracılığıyla geliştirilmiştir.",
            style="Field.TLabel",
        ).grid(row=0, column=0, sticky="w", pady=(0, 8))
        ttk.Label(frame, text=f"GitHub: {GITHUB_URL}", wraplength=500, style="Muted.TLabel").grid(
            row=1, column=0, sticky="w", pady=(0, 14)
        )

        actions = ttk.Frame(frame, style="ToolRow.TFrame")
        actions.grid(row=2, column=0, sticky="w")
        ttk.Button(
            actions,
            text="GitHub ac",
            command=lambda: webbrowser.open(GITHUB_URL),
            style="Primary.TButton",
        ).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(
            actions,
            text="Linki kopyala",
            command=lambda: self.clipboard.set_text(GITHUB_URL),
            style="Quiet.TButton",
        ).pack(side="left", padx=(0, 8))
        ttk.Button(actions, text="Kapat", command=self._close_info_window, style="Quiet.TButton").pack(
            side="left"
        )

    def _close_info_window(self) -> None:
        if self.info_window and self.info_window.winfo_exists():
            self.info_window.destroy()
        self.info_window = None

    def save_settings(self) -> None:
        self._save_settings_from_ui()
        try:
            bindings = self._build_hotkey_bindings_from_settings()
        except ValueError as exc:
            self._show_hotkey_warning(str(exc), show_warning=True)
            return
        self._canonicalize_hotkey_settings(bindings)
        self.settings.save()
        if self._apply_hotkeys(bindings, show_warning=True):
            self._set_status("Settings saved")
        else:
            self._set_status("Settings saved; hotkey warning")

    def translate_selection(self) -> None:
        self._save_settings_from_ui()
        self._hide_main_for_operation()
        self._set_status("Reading selected text")
        self._run_background(self._translate_selected_text)

    def screen_ocr(self) -> None:
        self._select_area_ocr("Screen OCR")

    def image_ocr(self) -> None:
        self._select_area_ocr("Image OCR")

    def _select_area_ocr(self, operation_name: str) -> None:
        self._save_settings_from_ui()
        self._hide_main_for_operation()
        try:
            self.root.update_idletasks()
            self.root.update()
            time.sleep(0.18)
            rect = RegionSelector(self.root).select()
            if not rect:
                self._show_main_after_operation()
                self._set_status(f"{operation_name} cancelled")
                return
            self.root.update_idletasks()
            self.root.update()
            time.sleep(0.22)
            selection = CaptureSelection(rect=rect, image=grab_rect_for_ocr(rect))
        except Exception as exc:  # noqa: BLE001 - keep the app visible and diagnosable.
            log_exception(f"{operation_name} selection/capture failed", exc)
            self._show_error(f"{operation_name} failed before translation: {exc}")
            return

        self._set_status(f"Running {operation_name}")
        self._run_background(lambda: self._translate_capture(selection))

    def _translate_selected_text(self) -> None:
        try:
            self.foreground_tracker.activate_last_external_if_needed()
            text = self.clipboard.read_selected_text_via_copy()
        except ClipboardError as exc:
            self._schedule_error(str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - clipboard APIs can fail per active app.
            self._schedule_error(f"Could not read selected text: {exc}")
            return

        if not text:
            self._schedule_error("No selected text was copied. Use Ctrl+Alt+O for OCR.")
            return
        self._translate_text(text)

    def _translate_capture(self, selection: CaptureSelection) -> None:
        self._translate_image(selection.image)

    def _translate_image(self, image) -> None:  # noqa: ANN001 - PIL Image type kept local to OCR.
        try:
            text = build_ocr_engine(self.settings).recognize(image)
        except OcrError as exc:
            self._schedule_error(str(exc))
            return
        except Exception as exc:  # noqa: BLE001 - show capture/OCR failure to user.
            self._schedule_error(f"OCR failed: {exc}")
            return

        if not text:
            self._schedule_error("OCR did not find text in the selected area.")
            return
        self._translate_text(text)

    def _translate_text(self, text: str) -> None:
        try:
            translation = build_translator(self.settings).translate(text)
        except TranslationError as exc:
            if self.settings.fallback_to_google_web and self.settings.provider.lower() not in (
                "google",
                "google_free",
                "google_web",
                "chrome",
                "chrome_translate",
                "none",
            ):
                try:
                    translation = build_fallback_translator(self.settings).translate(text)
                except Exception as fallback_exc:  # noqa: BLE001 - show original and fallback failure.
                    self._schedule_error(f"{exc}\n\nGoogle web fallback failed: {fallback_exc}")
                    return
            else:
                self._schedule_error(str(exc))
                return
        except Exception as exc:  # noqa: BLE001 - surface unexpected provider issues.
            self._schedule_error(f"Translation failed: {exc}")
            return

        self._post_ui(lambda: self._show_result(text, translation))

    def _show_result(self, source: str, translation: str) -> None:
        self._set_status("Done")
        self._hide_main_for_operation()
        self.popup.show(source, translation, on_close=self._show_main_after_operation)

    def _schedule_translate_selection(self) -> None:
        self._post_ui(self.translate_selection)

    def _schedule_screen_ocr(self) -> None:
        self._post_ui(self.screen_ocr)

    def _schedule_image_ocr(self) -> None:
        self._post_ui(self.image_ocr)

    def _schedule_show_main_window(self) -> None:
        self._post_ui(self.show_main_window)

    def _run_background(self, target) -> None:  # noqa: ANN001 - accepts simple callables from UI handlers.
        def guarded_target() -> None:
            try:
                target()
            except Exception as exc:  # noqa: BLE001 - last line of defense for worker failures.
                log_exception("Background task failed", exc)
                self._schedule_error(f"Background task failed: {exc}")

        threading.Thread(target=guarded_target, daemon=True).start()

    def _post_ui(self, callback: Callable[[], None]) -> None:
        self.ui_queue.put(callback)

    def _drain_ui_queue(self) -> None:
        while True:
            try:
                callback = self.ui_queue.get_nowait()
            except Empty:
                break
            try:
                callback()
            except Exception as exc:  # noqa: BLE001 - keep the hidden main window recoverable.
                log_exception("UI callback failed", exc)
                self._show_error(f"Internal UI error: {exc}")
        self.root.after(50, self._drain_ui_queue)

    def _poll_foreground_window(self) -> None:
        if self._exiting:
            return
        self.foreground_tracker.poll()
        self.root.after(200, self._poll_foreground_window)

    def _poll_single_instance_activation(self) -> None:
        if self._exiting:
            return
        if self.single_instance and self.single_instance.consume_activation_signal():
            self.show_main_window()
        self.root.after(250, self._poll_single_instance_activation)

    def _restart_hotkeys(self, show_warning: bool) -> bool:
        try:
            bindings = self._build_hotkey_bindings_from_settings()
        except ValueError as exc:
            self._show_hotkey_warning(str(exc), show_warning)
            return False
        self._canonicalize_hotkey_settings(bindings)
        return self._apply_hotkeys(bindings, show_warning)

    def _build_hotkey_bindings_from_settings(self) -> dict[int, HotkeyBinding]:
        return build_hotkey_bindings(
            self.settings.translate_selection_hotkey,
            self.settings.screen_ocr_hotkey,
            self.settings.image_ocr_hotkey,
            self.settings.show_main_hotkey,
        )

    def _canonicalize_hotkey_settings(self, bindings: dict[int, HotkeyBinding]) -> None:
        translate = bindings[HOTKEY_TRANSLATE_SELECTION].text
        screen_ocr = bindings[HOTKEY_SCREEN_OCR].text
        image_ocr = bindings[HOTKEY_IMAGE_OCR].text
        show_main = bindings[HOTKEY_SHOW_MAIN].text
        self.settings.translate_selection_hotkey = translate
        self.settings.screen_ocr_hotkey = screen_ocr
        self.settings.image_ocr_hotkey = image_ocr
        self.settings.show_main_hotkey = show_main
        self.translate_hotkey_var.set(translate)
        self.screen_ocr_hotkey_var.set(screen_ocr)
        self.image_ocr_hotkey_var.set(image_ocr)
        self.show_main_hotkey_var.set(show_main)
        self._update_hotkey_summary()

    def _update_hotkey_summary(self) -> None:
        self.hotkey_summary_var.set(
            "Kisayollar: "
            f"{self.settings.translate_selection_hotkey} metin, "
            f"{self.settings.screen_ocr_hotkey} ekran, "
            f"{self.settings.image_ocr_hotkey} resim, "
            f"{self.settings.show_main_hotkey} ana pencere"
        )

    def _apply_hotkeys(self, bindings: dict[int, HotkeyBinding], show_warning: bool) -> bool:
        if self.hotkeys:
            self.hotkeys.stop()
        self.hotkeys = HotkeyManager(self._hotkey_callbacks, bindings)
        self.hotkeys.start()
        if self.hotkeys.error:
            self._show_hotkey_warning(self.hotkeys.error, show_warning)
            return False
        return True

    def _show_hotkey_warning(self, detail: str, show_warning: bool) -> None:
        message = (
            "Hotkey could not be registered. Another application may already be using it, "
            "or the hotkey text may be invalid.\n\n"
            f"{detail}\n\n"
            "Change it from Settings > Hotkeys."
        )
        self._set_status("Hotkey warning")
        if show_warning:
            self.root.after(100, lambda: messagebox.showwarning("CVRX Translator", message))

    def _hide_main_for_operation(self) -> None:
        if self.root.winfo_viewable():
            self._main_hidden_for_operation = True
            self.root.withdraw()

    def _show_main_after_operation(self) -> None:
        if self._main_hidden_for_operation:
            self.show_main_window()

    def _save_settings_from_ui(self) -> None:
        self.settings.provider = self.provider_var.get().strip() or "none"
        self.settings.target_language = self.target_var.get().strip() or "TR"
        self.settings.deepl_api_key = self.deepl_key_var.get().strip()
        self.settings.microsoft_key = self.microsoft_key_var.get().strip()
        self.settings.microsoft_region = self.microsoft_region_var.get().strip()
        self.settings.ocr_provider = self.ocr_provider_var.get().strip() or "auto"
        self.settings.windows_ocr_language = self.windows_ocr_language_var.get().strip() or "tr"
        self.settings.translate_selection_hotkey = (
            self.translate_hotkey_var.get().strip() or DEFAULT_TRANSLATE_SELECTION_HOTKEY
        )
        self.settings.screen_ocr_hotkey = (
            self.screen_ocr_hotkey_var.get().strip() or DEFAULT_SCREEN_OCR_HOTKEY
        )
        self.settings.image_ocr_hotkey = (
            self.image_ocr_hotkey_var.get().strip() or DEFAULT_IMAGE_OCR_HOTKEY
        )
        self.settings.show_main_hotkey = (
            self.show_main_hotkey_var.get().strip() or DEFAULT_SHOW_MAIN_HOTKEY
        )

    def _set_status(self, message: str) -> None:
        self.status_var.set(message)

    def _schedule_error(self, message: str) -> None:
        self._post_ui(lambda: self._show_error(message))

    def _show_error(self, message: str) -> None:
        self._show_main_after_operation()
        self._set_status(message)
        messagebox.showerror("CVRX Translator", message)

    def _handle_tk_exception(self, exc_type, exc, exc_traceback) -> None:  # noqa: ANN001
        log_exception("Tk callback failed", exc)
        self._show_error(f"Internal UI error: {exc}")


def main(single_instance=None) -> None:  # noqa: ANN001 - startup passes optional guard.
    install_global_exception_logging()
    TranslatorApp(single_instance).run()
