"""Text-hook capture (LunaTranslator-style fast path).

When a hook profile is known for the game, the raw text comes straight from the
game's process / hook tool with zero OCR error and sub-millisecond latency. The
simplest interoperable transport is the Windows clipboard: Textractor and
Luna's hook both have a "copy hooked text" mode, and it needs no injection code
of our own (which is also the safer choice for anti-cheat heuristics).

`ClipboardHook` reads the clipboard; `HookQueue` is the in-process source used by
tests and the live demo (stands in for a real hooker).
"""
from __future__ import annotations

import ctypes
import queue
import time
from dataclasses import dataclass
from typing import Protocol

CF_UNICODETEXT = 13
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]


def read_clipboard() -> str | None:
    for _ in range(5):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.01)
    else:
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


@dataclass
class HookLine:
    text: str
    speaker: str | None = None


class HookSource(Protocol):
    def poll(self) -> list[HookLine]: ...


class ClipboardHook:
    """New clipboard text == hooked line. Deduplicates repeats."""

    def __init__(self, reader=read_clipboard) -> None:
        self._reader = reader
        self._last: str | None = None

    def poll(self) -> list[HookLine]:
        text = self._reader()
        if not text:
            return []
        text = text.strip()
        if not text or text == self._last:
            return []
        self._last = text
        return [HookLine(text=text)]


class HookQueue:
    """In-process queue for tests and the live demo (imperfect hooker): a game's
    hooker would push lines here instead."""

    def __init__(self) -> None:
        self._q: "queue.Queue[HookLine]" = queue.Queue()

    def push(self, text: str, speaker: str | None = None) -> None:
        self._q.put(HookLine(text=text, speaker=speaker))

    def poll(self) -> list[HookLine]:
        out: list[HookLine] = []
        while True:
            try:
                out.append(self._q.get_nowait())
            except queue.Empty:
                return out
