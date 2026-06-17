from __future__ import annotations

import ctypes
import tkinter as tk
from ctypes import wintypes
from dataclasses import dataclass

from PIL import Image, ImageGrab, ImageTk


SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79


user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
try:
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    pass


@dataclass(frozen=True, slots=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return max(0, self.right - self.left)

    @property
    def height(self) -> int:
        return max(0, self.bottom - self.top)

    def normalized(self) -> "Rect":
        return Rect(
            min(self.left, self.right),
            min(self.top, self.bottom),
            max(self.left, self.right),
            max(self.top, self.bottom),
        )

    def as_bbox(self) -> tuple[int, int, int, int]:
        return (self.left, self.top, self.right, self.bottom)


@dataclass(frozen=True, slots=True)
class CaptureSelection:
    rect: Rect
    image: Image.Image


def virtual_screen_rect() -> Rect:
    left = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    top = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    width = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    height = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    return Rect(left, top, left + width, top + height)


def cursor_position() -> tuple[int, int]:
    point = wintypes.POINT()
    if not user32.GetCursorPos(ctypes.byref(point)):
        raise RuntimeError("Could not read cursor position.")
    return int(point.x), int(point.y)


def rect_around_cursor(width: int, height: int) -> Rect:
    x, y = cursor_position()
    screen = virtual_screen_rect()
    left = max(screen.left, x - width // 2)
    top = max(screen.top, y - height // 2)
    right = min(screen.right, left + width)
    bottom = min(screen.bottom, top + height)
    return Rect(left, top, right, bottom)


def grab_rect(rect: Rect) -> Image.Image:
    normalized = rect.normalized()
    if normalized.width < 4 or normalized.height < 4:
        raise RuntimeError("Selected area is too small.")
    return ImageGrab.grab(bbox=normalized.as_bbox(), all_screens=True)


def grab_rect_for_ocr(rect: Rect) -> Image.Image:
    image = grab_rect(rect).convert("RGB")
    width, height = image.size
    if width < 1400 or height < 420:
        scale = min(3.0, max(1.5, 1400 / max(width, 1), 420 / max(height, 1)))
        image = image.resize((int(width * scale), int(height * scale)), Image.Resampling.LANCZOS)
    return image


class RegionSelector:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self._start: tuple[int, int] | None = None
        self._rect_id: int | None = None
        self._crosshair_x_id: int | None = None
        self._crosshair_y_id: int | None = None
        self._result: Rect | None = None

    def select(self) -> Rect | None:
        self._start = None
        self._rect_id = None
        self._crosshair_x_id = None
        self._crosshair_y_id = None
        self._result = None

        screen = virtual_screen_rect()
        overlay_bg = "#f6f8ff"
        preview_image: Image.Image | None = None
        try:
            preview_image = grab_rect(screen).convert("RGB")
        except Exception:
            preview_image = None

        overlay = tk.Toplevel(self.root)
        overlay.withdraw()
        overlay.title("CVRX Screen OCR")
        overlay.overrideredirect(True)
        overlay.attributes("-topmost", True)
        overlay.geometry(f"{screen.width}x{screen.height}+{screen.left}+{screen.top}")
        overlay.configure(bg=overlay_bg)

        canvas = tk.Canvas(
            overlay,
            cursor="crosshair",
            highlightthickness=0,
            bg=overlay_bg,
        )
        canvas.pack(fill="both", expand=True)

        if preview_image is not None:
            preview_photo = ImageTk.PhotoImage(preview_image)
            canvas.create_image(0, 0, image=preview_photo, anchor="nw")
            canvas.preview_photo = preview_photo
        else:
            canvas.create_rectangle(0, 0, screen.width, screen.height, fill=overlay_bg, outline="")

        def to_screen(event: tk.Event[tk.Misc]) -> tuple[int, int]:
            return screen.left + int(event.x), screen.top + int(event.y)

        def on_down(event: tk.Event[tk.Misc]) -> None:
            self._start = to_screen(event)
            self._result = Rect(self._start[0], self._start[1], self._start[0], self._start[1])
            if self._rect_id:
                canvas.delete(self._rect_id)
            self._rect_id = canvas.create_rectangle(
                event.x,
                event.y,
                event.x,
                event.y,
                outline="#0078ff",
                width=3,
            )

        def on_drag(event: tk.Event[tk.Misc]) -> None:
            if not self._start or not self._rect_id:
                return
            end = to_screen(event)
            self._result = Rect(self._start[0], self._start[1], end[0], end[1]).normalized()
            canvas.coords(
                self._rect_id,
                self._start[0] - screen.left,
                self._start[1] - screen.top,
                event.x,
                event.y,
            )

        def on_motion(event: tk.Event[tk.Misc]) -> None:
            x = max(0, min(screen.width, int(event.x)))
            y = max(0, min(screen.height, int(event.y)))
            if self._crosshair_x_id is None:
                self._crosshair_x_id = canvas.create_line(
                    x,
                    0,
                    x,
                    screen.height,
                    fill="#0099ff",
                    width=2,
                    dash=(5, 5),
                )
                self._crosshair_y_id = canvas.create_line(
                    0,
                    y,
                    screen.width,
                    y,
                    fill="#0099ff",
                    width=2,
                    dash=(5, 5),
                )
                return
            canvas.coords(self._crosshair_x_id, x, 0, x, screen.height)
            if self._crosshair_y_id is not None:
                canvas.coords(self._crosshair_y_id, 0, y, screen.width, y)

        def on_up(event: tk.Event[tk.Misc]) -> None:
            if not self._start:
                overlay.destroy()
                return
            end = to_screen(event)
            self._result = Rect(self._start[0], self._start[1], end[0], end[1]).normalized()
            overlay.destroy()

        def on_escape(_event: tk.Event[tk.Misc]) -> None:
            self._result = None
            overlay.destroy()

        canvas.bind("<ButtonPress-1>", on_down)
        canvas.bind("<B1-Motion>", on_drag)
        canvas.bind("<Motion>", on_motion)
        canvas.bind("<ButtonRelease-1>", on_up)
        overlay.bind("<Escape>", on_escape)
        overlay.deiconify()
        overlay.lift()
        overlay.update_idletasks()
        try:
            overlay.focus_force()
            overlay.grab_set()
        except tk.TclError:
            pass
        self.root.wait_window(overlay)

        if self._result and self._result.width >= 4 and self._result.height >= 4:
            return self._result
        return None
