"""Click-through, per-pixel-transparent overlay window.

Tk's -transparentcolor gives us a colour key, so the plate we paint is opaque and
everything else passes through to the game. WS_EX_TRANSPARENT keeps mouse input
with the game, which is the difference between "an overlay" and "a window that
steals your clicks"."""
from __future__ import annotations

import ctypes
from dataclasses import dataclass

import tkinter as tk

from .layout import wrap_text
from .platform_win import Rect

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011
WDA_NONE = 0x00000000
KEY = "#ff00fe"


@dataclass
class RenderItem:
    box: tuple[int, int, int, int]      # client-area pixels
    text: str
    plate: tuple[int, int, int]
    font_px: int
    color: str = "#f4f6fb"
    pad: int = 8


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


class Overlay:
    def __init__(self, master: tk.Misc, rect: Rect) -> None:
        self.rect = rect
        self.origin = (rect.x, rect.y)
        self.top = tk.Toplevel(master)
        self.top.overrideredirect(True)
        self.top.attributes("-topmost", True)
        self.top.geometry(f"{rect.w}x{rect.h}+{rect.x}+{rect.y}")
        self.top.configure(bg=KEY)
        self.top.wm_attributes("-transparentcolor", KEY)
        self.canvas = tk.Canvas(
            self.top, width=rect.w, height=rect.h, bg=KEY, highlightthickness=0, bd=0
        )
        self.canvas.pack(fill="both", expand=True)
        self.top.update_idletasks()
        self._click_through()
        # hidden = temporarily blanked (Ctrl+Alt+O) without tearing the window down;
        # the last rendered items are cached so showing it again is instant.
        self.hidden = False
        self._last_items: list[RenderItem] = []
        # minimized = the GAME window is minimized; we withdraw the overlay until
        # the game comes back (separate from `hidden`, which the user toggles).
        self.minimized = False

    def set_rect(self, rect: Rect) -> None:
        """Follow the game window: move and/or resize the overlay to match its client area."""
        if rect == self.rect:
            return
        resized = (rect.w, rect.h) != (self.rect.w, self.rect.h)
        self.rect = rect
        self.origin = (rect.x, rect.y)
        if self.minimized:
            return  # geometry is applied again when the game is restored
        try:
            self.top.geometry(f"{rect.w}x{rect.h}+{rect.x}+{rect.y}")
            self.canvas.configure(width=rect.w, height=rect.h)
            self.top.update_idletasks()
            if resized:
                # cached boxes were laid out for the old client size; the live loop
                # re-OCRs right after a resize and sends fresh items within ~0.2 s
                self.canvas.delete("all")
            elif not self.hidden and self._last_items:
                self._draw(self._last_items)
        except tk.TclError:
            pass

    def set_minimized(self, minimized: bool) -> None:
        """Withdraw while the game window is minimized, restore at the latest rect."""
        minimized = bool(minimized)
        if minimized == self.minimized:
            return
        self.minimized = minimized
        try:
            if minimized:
                self.top.withdraw()
            else:
                self.top.deiconify()
                self.top.overrideredirect(True)
                self.top.attributes("-topmost", True)
                self.top.geometry(f"{self.rect.w}x{self.rect.h}+{self.rect.x}+{self.rect.y}")
                self.top.update_idletasks()
                self._click_through()
                if not self.hidden and self._last_items:
                    self._draw(self._last_items)
        except tk.TclError:
            pass

    def _hwnd(self) -> int:
        u = ctypes.windll.user32
        return u.GetParent(self.top.winfo_id()) or self.top.winfo_id()

    def _click_through(self) -> None:
        u = ctypes.windll.user32
        hwnd = self._hwnd()
        style = u.GetWindowLongW(hwnd, GWL_EXSTYLE)
        u.SetWindowLongW(
            hwnd,
            GWL_EXSTYLE,
            style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
        )
        # Hide ourselves from BitBlt/screen capture (verified on this machine: mss
        # returns the desktop behind the window). Without this the next frame's
        # OCR reads our own Chinese back and the cache loops on itself.
        self._set_capture_visible(False)

    def _set_capture_visible(self, visible: bool) -> bool:
        u = ctypes.windll.user32
        return bool(u.SetWindowDisplayAffinity(self._hwnd(), WDA_NONE if visible else WDA_EXCLUDEFROMCAPTURE))

    def capture_visible(self, visible: bool) -> bool:
        """Toggle only for screenshots/verification; the live loop keeps it hidden."""
        return self._set_capture_visible(visible)

    def render(self, items: list[RenderItem]) -> None:
        self._last_items = list(items)
        if self.hidden or self.minimized:
            self.canvas.delete("all")
            return
        self._draw(items)

    def _draw(self, items: list[RenderItem]) -> None:
        self.canvas.delete("all")
        for it in items:
            x0, y0, x1, y1 = it.box
            px = it.pad
            self.canvas.create_rectangle(
                x0 - px, y0 - px, x1 + px, y1 + px,
                fill="#%02x%02x%02x" % it.plate, outline="",
            )
            wrapped = wrap_text(it.text, it.font_px, max(24, x1 - x0 + 2 * px))
            self.canvas.create_text(
                x0 - px + 2, y0 - px + 2,
                text=wrapped,
                anchor="nw",
                fill=it.color,
                font=("Microsoft YaHei UI", -it.font_px),
                justify="left",
            )
        self.top.update_idletasks()
        self.top.update()

    def clear(self) -> None:
        self._last_items = []
        self.canvas.delete("all")

    def set_hidden(self, hidden: bool) -> bool:
        """Hide or restore the overlay without stopping the live session."""
        self.hidden = bool(hidden)
        if self.hidden:
            self.canvas.delete("all")
        elif self._last_items:
            self._draw(self._last_items)
        return self.hidden

    def toggle_hidden(self) -> bool:
        return self.set_hidden(not self.hidden)

    def destroy(self) -> None:
        self.top.destroy()
