"""Drag a rectangle over a game window to define a capture region.

Used by the launcher for games without a rule (or with a stale layout): we grab
the window client once, show it full size with a dim mask, and let the user drag
the dialogue box / speaker strip. Result is a normalised manifest rect.
"""
from __future__ import annotations

import time
import tkinter as tk

from PIL import ImageTk

from .platform_win import client_rect, grab, restore_window

ACCENT = "#4da3ff"


class RegionPicker:
    def __init__(self, master: tk.Misc, hwnd: int, title: str = "框选区域") -> None:
        self.master = master
        self.hwnd = hwnd
        self.result: dict | None = None
        self._start: tuple[int, int] | None = None
        self._rect_id: int | None = None
        self.top: tk.Toplevel | None = None

        restore_window(hwnd)
        try:
            master.update()
        except Exception:
            pass
        time.sleep(0.25)
        try:
            self.crect = client_rect(hwnd)
        except RuntimeError as exc:
            raise RuntimeError(f"目标窗口当前不可见或已最小化：{exc}") from exc
        img = grab(self.crect)

        top = tk.Toplevel(master)
        self.top = top
        top.title(title)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        top.geometry(f"{self.crect.w}x{self.crect.h}+{self.crect.x}+{self.crect.y}")
        top.configure(bg="#000000")
        top.focus_force()

        self.canvas = tk.Canvas(top, width=self.crect.w, height=self.crect.h, highlightthickness=0, bd=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)
        self._photo = ImageTk.PhotoImage(img)
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo)
        self._dim_id = self.canvas.create_rectangle(
            0, 0, self.crect.w, self.crect.h, fill="#000000", stipple="gray50", outline=""
        )
        self._hint = self.canvas.create_text(
            self.crect.w // 2,
            28,
            text=f"{title} · 按住左键拖动框选 · Esc 取消",
            fill="#ffffff",
            font=("Microsoft YaHei UI", 15, "bold"),
        )

        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        top.bind("<Escape>", lambda _e: self._cancel())
        self.canvas.bind("<ButtonPress-3>", lambda _e: self._cancel())
        top.protocol("WM_DELETE_WINDOW", self._cancel)

    def _press(self, ev) -> None:
        self._start = (ev.x, ev.y)
        if self._rect_id is not None:
            self.canvas.delete(self._rect_id)
        self._rect_id = self.canvas.create_rectangle(
            ev.x, ev.y, ev.x, ev.y, outline=ACCENT, width=3, dash=()
        )

    def _dim_around(self, x0: int, y0: int, x1: int, y1: int) -> None:
        w, h = self.crect.w, self.crect.h
        self.canvas.delete("dimpart")
        for coords in (
            (0, 0, w, y0),
            (0, y1, w, h),
            (0, y0, x0, y1),
            (x1, y0, w, y1),
        ):
            x_a, y_a, x_b, y_b = coords
            if x_b > x_a and y_b > y_a:
                self.canvas.create_rectangle(
                    x_a, y_a, x_b, y_b, fill="#000000", stipple="gray50", outline="", tags="dimpart"
                )
        self.canvas.tag_lower("dimpart")
        self.canvas.tag_raise(self._rect_id)
        self.canvas.tag_raise(self._hint)

    def _drag(self, ev) -> None:
        if self._start is None or self._rect_id is None:
            return
        x0, y0 = self._start
        x1, y1 = ev.x, ev.y
        self.canvas.coords(self._rect_id, min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
        self.canvas.delete(self._dim_id)
        self._dim_around(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))

    def _release(self, ev) -> None:
        if self._start is None:
            return
        x0, y0 = self._start
        x1, y1 = ev.x, ev.y
        w, h = max(1, self.crect.w), max(1, self.crect.h)
        left, top = max(0, min(x0, x1)), max(0, min(y0, y1))
        right, bottom = min(w, max(x0, x1)), min(h, max(y0, y1))
        rw, rh = right - left, bottom - top
        if rw / w < 0.03 or rh / h < 0.02:
            # accidental click: keep picking
            self._start = None
            if self._rect_id is not None:
                self.canvas.delete(self._rect_id)
                self._rect_id = None
            return
        self.result = {
            "x": round(left / w, 4),
            "y": round(top / h, 4),
            "w": round(rw / w, 4),
            "h": round(rh / h, 4),
        }
        self._close()

    def _cancel(self) -> None:
        self.result = None
        self._close()

    def _close(self) -> None:
        if self.top is not None:
            try:
                self.top.destroy()
            except Exception:
                pass
            self.top = None

    def pick(self) -> dict | None:
        if self.top is not None:
            self.master.wait_window(self.top)
        return self.result


def pick_region(master: tk.Misc, hwnd: int, title: str = "框选区域") -> dict | None:
    return RegionPicker(master, hwnd, title=title).pick()
