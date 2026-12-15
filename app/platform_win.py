"""Windows window discovery, client-area geometry and screen capture."""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
from dataclasses import dataclass

import mss
from PIL import Image

user32 = ctypes.windll.user32
try:  # per-monitor v2 so tkinter geometry is physical pixels, not DIPs
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:  # pragma: no cover - older builds
    user32.SetProcessDPIAware()

DWMWA_CLOAKED = 14


def _is_cloaked(hwnd: int) -> bool:
    val = ctypes.c_int(0)
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(
            wt.HWND(hwnd), DWMWA_CLOAKED, ctypes.byref(val), ctypes.sizeof(val)
        )
        return val.value != 0
    except Exception:
        return False


def list_windows() -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        title = buf.value.strip()
        if title and not _is_cloaked(hwnd):
            out.append((hwnd, title))
        return True

    user32.EnumWindows(cb, 0)
    return out


def find_window(title_substr: str) -> int:
    needle = title_substr.lower()
    for hwnd, title in list_windows():
        if needle in title.lower():
            return hwnd
    raise LookupError(f"no visible window matching {title_substr!r}; running: {[t for _, t in list_windows()]}")


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    title: str
    exe: str
    pid: int


def _window_pid(hwnd: int) -> int:
    pid = wt.DWORD(0)
    user32.GetWindowThreadProcessId(wt.HWND(hwnd), ctypes.byref(pid))
    return int(pid.value)


def _process_exe(pid: int) -> str:
    k32 = ctypes.windll.kernel32
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, wt.DWORD(pid))
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(len(buf))
        if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value.rsplit("\\", 1)[-1]
        return ""
    finally:
        k32.CloseHandle(h)


def list_windows_detailed() -> list[WindowInfo]:
    """Visible titled windows with their process id and executable name — enough
    for the launcher to find a started game by exe, or let the user pick a window."""
    out: list[WindowInfo] = []
    for hwnd, title in list_windows():
        pid = _window_pid(hwnd)
        out.append(WindowInfo(hwnd=hwnd, title=title, exe=_process_exe(pid), pid=pid))
    return out


def find_game_window(
    executables: list[str] | None = None,
    titles: list[str] | None = None,
    exclude_hwnds: set[int] | None = None,
    exclude_titles: list[str] | None = None,
) -> WindowInfo | None:
    exes = {e.lower() for e in (executables or []) if e}
    title_needles = [t.lower() for t in (titles or []) if t]
    skip_titles = [t.lower() for t in (exclude_titles or []) if t]
    wins = list_windows_detailed()
    if exes:
        for w in wins:
            if w.exe.lower() in exes and w.hwnd not in (exclude_hwnds or set()):
                return w
    for w in wins:
        if w.hwnd in (exclude_hwnds or set()):
            continue
        tl = w.title.lower()
        if any(s in tl for s in skip_titles):
            continue
        if any(n in tl for n in title_needles):
            return w
    return None


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int

    def sub(self, nx: float, ny: float, nw: float, nh: float) -> "Rect":
        """Normalised manifest rect -> absolute pixels inside this rect."""
        return Rect(
            self.x + round(nx * self.w),
            self.y + round(ny * self.h),
            round(nw * self.w),
            round(nh * self.h),
        )


def client_rect(hwnd: int) -> Rect:
    _client, _frame = wt.RECT(), wt.RECT()
    user32.GetClientRect(wt.HWND(hwnd), ctypes.byref(_client))
    pt = wt.POINT(0, 0)
    user32.ClientToScreen(wt.HWND(hwnd), ctypes.byref(pt))
    rect = Rect(pt.x, pt.y, _client.right - _client.left, _client.bottom - _client.top)
    if rect.w <= 0 or rect.h <= 0 or rect.x <= -30000:
        raise RuntimeError(f"window {hwnd} is minimised or not on screen (rect={rect})")
    return rect


def restore_window(hwnd: int) -> None:
    """Un-minimise a window (SW_RESTORE = 9) — a shared desktop session can
    minimise our window mid-run (screen lock / show-desktop)."""
    SW_RESTORE = 9
    user32.ShowWindow(wt.HWND(hwnd), SW_RESTORE)
    user32.SetForegroundWindow(wt.HWND(hwnd))


def grab(rect: Rect) -> Image.Image:
    with mss.mss() as sct:
        shot = sct.grab({"left": rect.x, "top": rect.y, "width": rect.w, "height": rect.h})
    return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")


def capture_cost_ms(rect: Rect, rounds: int = 5) -> float:
    import time

    grab(rect)
    best = float("inf")
    for _ in range(rounds):
        t = time.perf_counter()
        grab(rect)
        best = min(best, time.perf_counter() - t)
    return best * 1000
