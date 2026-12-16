"""Global hotkeys through Win32 RegisterHotKey (no extra dependency, no admin).

Hotkeys are registered on a dedicated thread with hWnd = NULL, so WM_HOTKEY
messages arrive in that thread's own message queue — no hidden window class and
no WndProc callback is needed. The callback runs on the hotkey thread and must
only hand the action off (the launcher pushes it into its Tk event queue).

    parse_hotkey("Ctrl+Alt+G")  -> (MOD_CONTROL | MOD_ALT, ord("G"))
    format_hotkey(mods, vk)     -> "Ctrl+Alt+G"
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import threading
from typing import Callable

WM_QUIT = 0x0012
WM_HOTKEY = 0x0312

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_MOD_NAMES = {
    "ctrl": MOD_CONTROL,
    "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT,
    "win": MOD_WIN,
    "windows": MOD_WIN,
}
_MOD_ORDER = ((MOD_CONTROL, "Ctrl"), (MOD_ALT, "Alt"), (MOD_SHIFT, "Shift"), (MOD_WIN, "Win"))

_SPECIAL_KEYS = {
    "space": 0x20,
    "enter": 0x0D,
    "tab": 0x09,
    "esc": 0x1B,
    "escape": 0x1B,
    "insert": 0x2D,
    "delete": 0x2E,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
}
for _i in range(1, 13):
    _SPECIAL_KEYS[f"f{_i}"] = 0x6F + _i

_VK_NAMES = {
    0x20: "Space",
    0x0D: "Enter",
    0x09: "Tab",
    0x1B: "Esc",
    0x2D: "Insert",
    0x2E: "Delete",
    0x24: "Home",
    0x23: "End",
    0x21: "PageUp",
    0x22: "PageDown",
    0x26: "Up",
    0x25: "Left",
    0x28: "Down",
    0x27: "Right",
}
for _i in range(1, 13):
    _VK_NAMES[0x6F + _i] = f"F{_i}"

#: default global hotkeys (action -> spec); shown in the launcher footer
DEFAULT_HOTKEYS: dict[str, str] = {
    "toggle": "Ctrl+Alt+G",       # start / stop the session
    "overlay": "Ctrl+Alt+O",      # hide / show the overlay without stopping
    "history": "Ctrl+Alt+H",      # toggle the dialogue history window
    "retranslate": "Ctrl+Alt+R",  # re-OCR + re-translate the line on screen now
}


def parse_hotkey(spec: str) -> tuple[int, int]:
    """Parse "Ctrl+Alt+G" into (modifiers, virtual-key code).

    At least one modifier is required — registering a bare letter globally would
    swallow that key in every application.
    """
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError("empty hotkey")
    mods = 0
    vk: int | None = None
    for raw in spec.split("+"):
        token = raw.strip().lower()
        if not token:
            raise ValueError(f"empty token in hotkey {spec!r}")
        if token in _MOD_NAMES:
            bit = _MOD_NAMES[token]
            if mods & bit:
                raise ValueError(f"duplicate modifier {raw.strip()!r} in {spec!r}")
            mods |= bit
            continue
        if vk is not None:
            raise ValueError(f"more than one key in {spec!r}")
        if len(token) == 1 and ("a" <= token <= "z" or "0" <= token <= "9"):
            vk = ord(token.upper())
        elif token in _SPECIAL_KEYS:
            vk = _SPECIAL_KEYS[token]
        else:
            raise ValueError(f"unknown key {raw.strip()!r} in {spec!r}")
    if mods == 0:
        raise ValueError(f"hotkey {spec!r} needs at least one modifier (Ctrl/Alt/Shift/Win)")
    if vk is None:
        raise ValueError(f"hotkey {spec!r} has no key")
    return mods, vk


def format_hotkey(mods: int, vk: int) -> str:
    """Canonical display form: Ctrl+Alt+G."""
    parts = [name for bit, name in _MOD_ORDER if mods & bit]
    if vk in _VK_NAMES:
        key = _VK_NAMES[vk]
    elif 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
        key = chr(vk)
    else:
        key = f"0x{vk:02X}"
    parts.append(key)
    return "+".join(parts)


class HotkeyManager:
    """Registers the bindings on a background thread and reports presses via callback."""

    def __init__(
        self,
        bindings: dict[str, str] | None = None,
        on_action: Callable[[str], None] | None = None,
    ) -> None:
        self.bindings = dict(DEFAULT_HOTKEYS if bindings is None else bindings)
        self.on_action = on_action
        self.registered: dict[str, str] = {}
        self.failed: dict[str, str] = {}
        self._thread: threading.Thread | None = None
        self._tid: int | None = None
        self._ready = threading.Event()
        self._base_id = 0x4A4C  # "JL"

    def start(self) -> None:
        if self._thread is not None:
            return
        self.registered.clear()
        self.failed.clear()
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="hotkey-loop", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=5)

    def stop(self) -> None:
        thread, tid = self._thread, self._tid
        if thread is None:
            return
        if tid:
            try:
                ctypes.windll.user32.PostThreadMessageW(wt.DWORD(tid), WM_QUIT, 0, 0)
            except Exception:
                pass
        thread.join(timeout=3)
        self._thread = None
        self._tid = None

    def _run(self) -> None:
        u = ctypes.windll.user32
        k = ctypes.windll.kernel32
        self._tid = int(k.GetCurrentThreadId())
        msg = wt.MSG()
        # create this thread's message queue before anyone (stop()) posts to it
        u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        id_to_action: dict[int, str] = {}
        try:
            for i, (action, spec) in enumerate(self.bindings.items()):
                hid = self._base_id + i
                try:
                    mods, vk = parse_hotkey(spec)
                except ValueError:
                    self.failed[action] = spec
                    continue
                if u.RegisterHotKey(None, hid, mods | MOD_NOREPEAT, vk):
                    self.registered[action] = format_hotkey(mods, vk)
                    id_to_action[hid] = action
                else:
                    self.failed[action] = spec
            self._ready.set()
            while True:
                r = u.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if r == 0 or r == -1:
                    break
                if msg.message == WM_HOTKEY and self.on_action is not None:
                    action = id_to_action.get(int(msg.wParam))
                    if action:
                        try:
                            self.on_action(action)
                        except Exception:
                            pass
        finally:
            for hid in id_to_action:
                try:
                    u.UnregisterHotKey(None, hid)
                except Exception:
                    pass
            self._ready.set()
