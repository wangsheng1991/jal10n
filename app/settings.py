"""Hotkey settings dialog.

Small modal window with one entry per action. Entries are validated with
:func:`validate_entries` (pure, unit-tested): every spec must parse and no two
actions may share the same key. Saving calls ``on_save(hotkeys)``; the launcher
persists the config and re-registers the global hotkeys.
"""
from __future__ import annotations

import tkinter as tk

from .hotkeys import DEFAULT_HOTKEYS, format_hotkey, parse_hotkey

BG = "#0e1219"
PANEL = "#151b25"
CARD = "#1b2331"
CARD_HI = "#243044"
BORDER = "#2a3649"
FG = "#e9eef7"
MUTED = "#8b99ae"
DIM = "#5f6c80"
ACCENT = "#4da3ff"
DANGER = "#ff6b6b"
GOOD = "#57d68a"
FONT = "Microsoft YaHei UI"

ACTION_LABELS: dict[str, str] = {
    "toggle": "开始 / 停止汉化",
    "overlay": "显示 / 隐藏覆盖层",
    "history": "打开 / 关闭对话历史",
    "retranslate": "重译当前句",
}

EXAMPLE_HINT = (
    "写法：修饰键 + 主键，例如 Ctrl+Alt+G、Ctrl+Shift+F9、Alt+Win+1\n"
    "可用修饰键 Ctrl / Alt / Shift / Win；主键 A–Z、0–9、F1–F12、方向键、Space、Enter、Tab、Esc、Insert、Delete、Home、End、PgUp、PgDn"
)


def validate_entries(values: dict[str, str]) -> tuple[dict[str, str] | None, list[str]]:
    """Normalise the four hotkey entries and report every problem at once."""
    clean: dict[str, str] = {}
    errors: list[str] = []
    seen: dict[str, str] = {}
    for action in DEFAULT_HOTKEYS:
        raw = str(values.get(action, "")).strip()
        try:
            mods, vk = parse_hotkey(raw)
        except ValueError as exc:
            errors.append(f"{ACTION_LABELS.get(action, action)}：{exc}")
            continue
        spec = format_hotkey(mods, vk)
        key = spec.lower()
        if key in seen:
            errors.append(f"{ACTION_LABELS.get(action, action)}：{spec} 与「{ACTION_LABELS.get(seen[key], seen[key])}」重复")
            continue
        seen[key] = action
        clean[action] = spec
    return (clean, []) if not errors else (None, errors)


class SettingsWindow(tk.Toplevel):
    def __init__(self, master: tk.Misc, hotkeys: dict[str, str], on_save=None) -> None:
        super().__init__(master)
        self.title("JaL10n · 快捷键设置")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.transient(master)
        self._on_save = on_save
        self._vars: dict[str, tk.StringVar] = {}

        tk.Label(self, text="全局快捷键", font=(FONT, 14, "bold"), fg=FG, bg=BG).pack(anchor="w", padx=20, pady=(16, 2))
        tk.Label(
            self, text="按键在任意窗口都生效（游戏在前台也可以）；被其它程序占用时启动器日志会提示。",
            font=(FONT, 9), fg=MUTED, bg=BG,
        ).pack(anchor="w", padx=20, pady=(0, 12))

        panel = tk.Frame(self, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        panel.pack(fill="x", padx=20)
        for row, action in enumerate(DEFAULT_HOTKEYS):
            var = tk.StringVar(value=hotkeys.get(action, DEFAULT_HOTKEYS[action]))
            self._vars[action] = var
            line = tk.Frame(panel, bg=PANEL)
            line.pack(fill="x", padx=14, pady=8)
            tk.Label(
                line, text=ACTION_LABELS.get(action, action), font=(FONT, 10), fg=FG, bg=PANEL, width=18, anchor="w"
            ).pack(side="left")
            entry = tk.Entry(
                line, textvariable=var, font=("Consolas", 11), fg=FG, bg=CARD, insertbackground=FG,
                relief="flat", bd=0, width=22, highlightthickness=1, highlightbackground=BORDER,
                highlightcolor=ACCENT,
            )
            entry.pack(side="left", ipady=5)
            tk.Button(
                line, text="清除", font=(FONT, 8), fg=MUTED, bg=PANEL, activebackground=CARD, activeforeground=FG,
                relief="flat", bd=0, cursor="hand2", command=lambda a=action: self._vars[a].set(""),
            ).pack(side="left", padx=(8, 0))

        tk.Label(self, text=EXAMPLE_HINT, font=(FONT, 8), fg=DIM, bg=BG, justify="left", wraplength=520).pack(
            anchor="w", padx=20, pady=(10, 4)
        )
        self.error_lbl = tk.Label(self, text="", font=(FONT, 9), fg=DANGER, bg=BG, justify="left", anchor="w", wraplength=520)
        self.error_lbl.pack(fill="x", padx=20, pady=(2, 6))

        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=20, pady=(4, 16))
        tk.Button(
            bar, text="恢复默认", font=(FONT, 9), fg=MUTED, bg=BG, activebackground=CARD, activeforeground=FG,
            relief="flat", bd=0, padx=10, pady=8, cursor="hand2", command=self._reset_defaults,
        ).pack(side="left")
        tk.Button(
            bar, text="保存并应用", font=(FONT, 10, "bold"), fg="#04101e", bg=ACCENT, activebackground="#7dbbff",
            activeforeground="#04101e", relief="flat", bd=0, padx=16, pady=8, cursor="hand2", command=self._save,
        ).pack(side="right")
        tk.Button(
            bar, text="取消", font=(FONT, 9), fg=FG, bg=CARD, activebackground=CARD_HI, activeforeground=FG,
            relief="flat", bd=0, padx=14, pady=8, cursor="hand2", command=self.destroy,
        ).pack(side="right", padx=(0, 8))

        self.bind("<Escape>", lambda _e: self.destroy())
        self.update_idletasks()
        try:
            px = master.winfo_rootx() + max(40, (master.winfo_width() - self.winfo_width()) // 2)
            py = master.winfo_rooty() + max(40, (master.winfo_height() - self.winfo_height()) // 3)
            self.geometry(f"+{px}+{py}")
        except tk.TclError:
            pass
        self.grab_set()
        self.focus_set()

    def _reset_defaults(self) -> None:
        for action, spec in DEFAULT_HOTKEYS.items():
            self._vars[action].set(spec)
        self.error_lbl.configure(text="")

    def values(self) -> dict[str, str]:
        return {action: var.get() for action, var in self._vars.items()}

    def _save(self) -> None:
        clean, errors = validate_entries(self.values())
        if clean is None:
            self.error_lbl.configure(text="\n".join(errors))
            return
        cb = self._on_save
        try:
            if cb is not None:
                cb(clean)
        except Exception as exc:
            self.error_lbl.configure(text=f"保存失败：{exc}")
            return
        self.destroy()
