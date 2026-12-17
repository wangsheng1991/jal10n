"""JaL10n desktop launcher — the product shell around the offline engine.

One window: game library + rule entries on the left, rule summary and the big
"一键开启" / "停止并还原" buttons on the right, a live log and status line at the
bottom. Everything is local and read-only for the game: stopping only removes our
overlay window, nothing inside the game folder is ever written.

    python -m app.launcher
    python -m app.launcher --no-gpu            # force CPU engines
    python -m app.launcher --auto-start        # demo / smoke helper
"""
from __future__ import annotations

import argparse
import json
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.messagebox as messagebox
from pathlib import Path

from .audio import AudioPlayer
from .config import load_config, merged_overlay_style, save_config
from .history import HistoryWindow
from .hotkeys import DEFAULT_HOTKEYS, HotkeyManager
from .library import InstalledGame, scan_all
from .live import LiveSession
from .ocr_engine import OcrEngine
from .overlay import Overlay
from .preflight import DOWNLOAD_SIZE, check_models
from .rules_sync import sync_rules
from .settings import SettingsWindow
from .platform_win import (
    WindowInfo,
    client_rect,
    find_game_window,
    list_windows_detailed,
    restore_window,
)
from .region_picker import pick_region
from .rules import (
    REPO_ROOT,
    export_submission,
    home_dir,
    load_games,
    new_game_entry,
    save_local_game,
    set_region,
    validate_game_doc,
    wrap_doc,
)
from .translate import ArgosTranslator, Glossary, Pipeline

# ------------------------------------------------------------------ palette
BG = "#0e1219"
PANEL = "#151b25"
CARD = "#1b2331"
CARD_HI = "#243044"
BORDER = "#2a3649"
FG = "#e9eef7"
MUTED = "#8b99ae"
DIM = "#5f6c80"
ACCENT = "#4da3ff"
ACCENT_DARK = "#1f4f86"
GOOD = "#57d68a"
WARN = "#ffb454"
DANGER = "#ff6b6b"

FONT = "Microsoft YaHei UI"


class Launcher(tk.Tk):
    def __init__(self, args: argparse.Namespace) -> None:
        super().__init__()
        self.args = args
        self.title("JaL10n · 游戏原位汉化与配音")
        self.geometry("1160x760+60+40")
        self.minsize(1040, 680)
        self.configure(bg=BG)
        if getattr(args, "topmost", False):
            self.attributes("-topmost", True)

        self.games: dict[str, dict] = {}
        self.entries: list[dict] = []
        self.selected_id: str | None = None
        self.manual_target: WindowInfo | None = None
        self.installed: list[InstalledGame] = []
        self.warnings: list[str] = []

        self.running = False
        self.busy = False
        self.session: LiveSession | None = None
        self.overlay: Overlay | None = None
        self._seen_utt = 0
        self._tick_job = None
        self._ui_queue: queue.Queue = queue.Queue()
        self._history: HistoryWindow | None = None
        self._history_utts: list[dict] = []
        self._keys: HotkeyManager | None = None
        self._hotkeys_enabled = not getattr(args, "no_hotkeys", False)
        self.cfg, self._cfg_warnings = load_config()
        self._settings_win: SettingsWindow | None = None
        self._model_row: tk.Frame | None = None
        self._model_lbl: tk.Label | None = None
        self._models_ready: bool | None = None

        # cached heavy engines
        self._ocr: dict[bool, OcrEngine] = {}
        self._mt: Pipeline | None = None
        self._tts = None
        self._tts_failed = False
        self._player: AudioPlayer | None = None

        self.gpu_var = tk.BooleanVar(value=not args.no_gpu)
        self.tts_var = tk.BooleanVar(value=not args.no_tts)
        self.audio_var = tk.BooleanVar(value=not args.no_audio)

        self._build_ui()
        self._reload_rules()
        for w in self._cfg_warnings:
            self._log(f"配置告警：{w}", "warn")
        self.after(40, self._drain_events)
        if self._hotkeys_enabled:
            self._start_hotkeys()
        if getattr(args, "open_history", False):
            self.after(400, self._ensure_history)
        if getattr(args, "open_settings", False):
            self.after(400, self._open_settings)
        if getattr(args, "sync_rules", False):
            self.after(300, self._sync_rules_clicked)
        self.after(250, self._check_models_async)

        if args.target_title:
            self.manual_target = find_game_window(titles=[args.target_title])
        if args.select:
            self._select_by_id(args.select)
        if args.auto_start:
            self.after(700, self._start)
        if args.quit_after:
            self.after(int(args.quit_after * 1000), self._on_close)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        # header
        head = tk.Frame(self, bg=BG, height=74)
        head.pack(fill="x", padx=22, pady=(16, 8))
        brand = tk.Frame(head, bg=BG)
        brand.pack(side="left")
        tk.Label(brand, text="JaL10n", font=(FONT, 24, "bold"), fg=FG, bg=BG).pack(side="left")
        tk.Label(brand, text="  游戏原位汉化与配音 · 全离线 · 零 API Key", font=(FONT, 11), fg=MUTED, bg=BG).pack(
            side="left", pady=(9, 0)
        )
        self.engine_chip = tk.Label(head, text="引擎未加载", font=(FONT, 9), fg=MUTED, bg=CARD, padx=12, pady=6)
        self.engine_chip.pack(side="right", pady=8)

        tk.Frame(self, bg=BORDER, height=1).pack(fill="x", padx=22)

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=22, pady=14)

        # ---------------- left: game list
        left = tk.Frame(body, bg=PANEL, highlightbackground=BORDER, highlightthickness=1, width=330)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        top_l = tk.Frame(left, bg=PANEL)
        top_l.pack(fill="x", padx=14, pady=(12, 6))
        tk.Label(top_l, text="游戏与规则", font=(FONT, 11, "bold"), fg=FG, bg=PANEL).pack(side="left")
        tk.Button(
            top_l, text="重新扫描", font=(FONT, 8), fg=MUTED, bg=PANEL, activebackground=CARD,
            activeforeground=FG, relief="flat", bd=0, cursor="hand2", command=self._reload_rules,
        ).pack(side="right")

        self.listbox = tk.Listbox(
            left, bg=PANEL, fg=FG, selectbackground=ACCENT_DARK, selectforeground="#ffffff",
            highlightthickness=0, bd=0, font=(FONT, 10), activestyle="none", exportselection=False,
        )
        self.listbox.pack(fill="both", expand=True, padx=6, pady=4)
        self.listbox.bind("<<ListboxSelect>>", self._on_list_select)

        self.list_note = tk.Label(
            left, text="规则库 0 款 · 未收录游戏可手动框选", font=(FONT, 8), fg=DIM, bg=PANEL,
            justify="left", anchor="w", wraplength=290,
        )
        self.list_note.pack(fill="x", padx=14, pady=(4, 8))

        pick_btn = self._button(
            left, "选择任意窗口（未收录游戏）", self._on_window_pick, bg=CARD, fg=FG, small=True
        )
        pick_btn.pack(fill="x", padx=12, pady=(0, 12))

        # ---------------- right: details
        right = tk.Frame(body, bg=BG)
        right.pack(side="left", fill="both", expand=True, padx=(16, 0))

        self.title_lbl = tk.Label(right, text="选择左侧的游戏", font=(FONT, 18, "bold"), fg=FG, bg=BG, anchor="w")
        self.title_lbl.pack(fill="x")
        self.sub_lbl = tk.Label(right, text="", font=(FONT, 9), fg=MUTED, bg=BG, anchor="w")
        self.sub_lbl.pack(fill="x", pady=(2, 10))

        # info cards
        cards = tk.Frame(right, bg=BG)
        cards.pack(fill="x")
        self.card_region = self._card(cards, "对话区域", "—")
        self.card_voice = self._card(cards, "说话人 / 音色", "—")
        self.card_status = self._card(cards, "状态", "待机")

        # action buttons
        actions = tk.Frame(right, bg=BG)
        actions.pack(fill="x", pady=(14, 8))
        self.start_btn = tk.Button(
            actions, text="▶  一键开启汉化 + 配音", font=(FONT, 13, "bold"), fg="#04101e", bg=ACCENT,
            activebackground="#7dbbff", activeforeground="#04101e", relief="flat", bd=0,
            padx=22, pady=13, cursor="hand2", command=self._start,
        )
        self.start_btn.pack(side="left")
        self.stop_btn = tk.Button(
            actions, text="■  停止并还原", font=(FONT, 11, "bold"), fg=FG, bg=CARD,
            activebackground=CARD_HI, activeforeground=FG, relief="flat", bd=0,
            padx=18, pady=13, cursor="hand2", state="disabled", command=self._stop,
        )
        self.stop_btn.pack(side="left", padx=(10, 0))
        self.launch_btn = tk.Button(
            actions, text="启动游戏", font=(FONT, 10), fg=FG, bg=CARD, activebackground=CARD_HI,
            activeforeground=FG, relief="flat", bd=0, padx=14, pady=13, cursor="hand2",
            command=self._launch_game,
        )
        self.launch_btn.pack(side="right")

        tools = tk.Frame(right, bg=BG)
        tools.pack(fill="x", pady=(0, 10))
        self.pick_d_btn = self._button(tools, "框选对话区", lambda: self._pick("dialogue"), bg=CARD, fg=FG, small=True)
        self.pick_d_btn.pack(side="left")
        self.pick_s_btn = self._button(tools, "框选说话人", lambda: self._pick("speaker_name"), bg=CARD, fg=FG, small=True)
        self.pick_s_btn.pack(side="left", padx=(8, 0))
        self.export_btn = self._button(tools, "导出规则草稿（提交 PR）", self._export_rule, bg=CARD, fg=FG, small=True)
        self.export_btn.pack(side="left", padx=(8, 0))
        self.history_btn = self._button(tools, "对话历史", self._toggle_history, bg=CARD, fg=FG, small=True)
        self.history_btn.pack(side="left", padx=(8, 0))
        self.sync_btn = self._button(tools, "同步规则", self._sync_rules_clicked, bg=CARD, fg=FG, small=True)
        self.sync_btn.pack(side="left", padx=(8, 0))
        self.settings_btn = self._button(tools, "快捷键设置", self._open_settings, bg=CARD, fg=FG, small=True)
        self.settings_btn.pack(side="left", padx=(8, 0))

        opts = tk.Frame(right, bg=BG)
        opts.pack(fill="x", pady=(0, 4))
        for text, var in (("GPU 加速", self.gpu_var), ("中文配音", self.tts_var), ("输出到声卡", self.audio_var)):
            cb = tk.Checkbutton(
                opts, text=text, variable=var, font=(FONT, 9), fg=FG, bg=BG, activebackground=BG,
                activeforeground=FG, selectcolor=CARD, highlightthickness=0, bd=0, cursor="hand2",
            )
            cb.pack(side="left", padx=(0, 16))

        self.hotkey_lbl = tk.Label(right, text="", font=(FONT, 8), fg=DIM, bg=BG, anchor="w")
        self.hotkey_lbl.pack(fill="x", pady=(0, 6))
        self._update_hotkey_hint()

        # log
        log_frame = tk.Frame(right, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        log_frame.pack(fill="both", expand=True)
        self.log_frame = log_frame
        tk.Label(log_frame, text="运行日志", font=(FONT, 9, "bold"), fg=MUTED, bg=PANEL, anchor="w").pack(
            fill="x", padx=12, pady=(8, 2)
        )
        self.log_text = tk.Text(
            log_frame, bg=PANEL, fg=FG, font=("Consolas", 9), relief="flat", bd=0, wrap="word",
            state="disabled", padx=12, pady=4, insertbackground=FG, height=12,
        )
        self.log_text.pack(fill="both", expand=True, padx=2, pady=(0, 8))
        self.log_text.tag_configure("muted", foreground=MUTED)
        self.log_text.tag_configure("good", foreground=GOOD)
        self.log_text.tag_configure("warn", foreground=WARN)
        self.log_text.tag_configure("accent", foreground=ACCENT)

        # status line — packed before `body` so the expanding body can never clip it
        status = tk.Frame(self, bg=PANEL, height=30)
        status.pack(fill="x", side="bottom", before=body)
        self.status_lbl = tk.Label(status, text="就绪", font=(FONT, 9), fg=MUTED, bg=PANEL, anchor="w")
        self.status_lbl.pack(side="left", padx=18, pady=5)
        self.stats_lbl = tk.Label(status, text="", font=(FONT, 9), fg=DIM, bg=PANEL, anchor="e")
        self.stats_lbl.pack(side="right", padx=18, pady=5)

    def _button(self, parent, text, cmd, bg=CARD, fg=FG, small=False) -> tk.Button:
        return tk.Button(
            parent, text=text, command=cmd, font=(FONT, 9 if small else 10), fg=fg, bg=bg,
            activebackground=CARD_HI, activeforeground=FG, relief="flat", bd=0,
            padx=12 if small else 16, pady=7 if small else 10, cursor="hand2",
        )

    def _card(self, parent, title: str, value: str) -> tk.Label:
        card = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(side="left", fill="both", expand=True, padx=(0, 8))
        tk.Label(card, text=title, font=(FONT, 8), fg=MUTED, bg=CARD, anchor="w").pack(fill="x", padx=12, pady=(8, 0))
        val = tk.Label(card, text=value, font=(FONT, 10, "bold"), fg=FG, bg=CARD, anchor="w", justify="left")
        val.pack(fill="x", padx=12, pady=(2, 10))
        return val

    # ------------------------------------------------------------------ data
    def _log(self, text: str, tag: str = "") -> None:
        ts = time.strftime("%H:%M:%S")
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"{ts}  {text}\n", tag if tag else ())
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _set_status(self, text: str, color: str = MUTED) -> None:
        self.status_lbl.configure(text=text, fg=color)

    # ------------------------------------------------------------------ hotkeys / history
    def _hotkeys(self) -> dict[str, str]:
        return self.cfg.get("hotkeys") or dict(DEFAULT_HOTKEYS)

    def _update_hotkey_hint(self) -> None:
        if self._hotkeys_enabled:
            hk = self._hotkeys()
            hint = (
                f"全局快捷键  {hk['toggle']} 开始/停止 · {hk['overlay']} 显隐覆盖层 · "
                f"{hk['history']} 对话历史 · {hk['retranslate']} 重译当前句"
            )
        else:
            hint = "全局快捷键已关闭（--no-hotkeys）· 可用界面上的按钮开始/停止、打开对话历史"
        try:
            self.hotkey_lbl.configure(text=hint)
        except tk.TclError:
            pass

    def _start_hotkeys(self) -> None:
        try:
            mgr = HotkeyManager(self._hotkeys(), on_action=lambda action: self._ui_queue.put(("hotkey", action)))
            mgr.start()
            self._keys = mgr
        except Exception as exc:
            self._log(f"全局快捷键注册失败（界面按钮不受影响）：{exc}", "warn")
            return
        if mgr.failed:
            bad = "、".join(f"{spec}（{action}）" for action, spec in mgr.failed.items())
            self._log(f"以下快捷键被其它程序占用或无效，未能注册：{bad}", "warn")
        if mgr.registered:
            active = " · ".join(mgr.registered.values())
            self._log(f"全局快捷键已就绪：{active}", "muted")

    def _restart_hotkeys(self) -> None:
        if self._keys is not None:
            try:
                self._keys.stop()
            except Exception:
                pass
            self._keys = None
        if self._hotkeys_enabled:
            self._start_hotkeys()

    def _open_settings(self) -> None:
        if self._settings_win is not None:
            try:
                self._settings_win.lift()
                self._settings_win.focus_set()
                return
            except tk.TclError:
                self._settings_win = None
        try:
            win = SettingsWindow(self, self._hotkeys(), on_save=self._apply_hotkeys)
            self._settings_win = win

            def _closed(_ev=None):
                if _ev is None or _ev.widget is win:
                    self._settings_win = None

            win.bind("<Destroy>", _closed, add="+")
        except Exception as exc:
            self._log(f"打开快捷键设置失败：{exc}", "warn")

    def _apply_hotkeys(self, new_hotkeys: dict[str, str]) -> None:
        self.cfg["hotkeys"] = dict(new_hotkeys)
        save_config(self.cfg)
        self._update_hotkey_hint()
        if self._history is not None:
            try:
                self._history.set_hotkey_hint(self._hotkeys()["history"])
            except Exception:
                pass
        active = " · ".join(f"{k}={v}" for k, v in self._hotkeys().items())
        self._log(f"快捷键已保存：{active}", "accent")
        self._restart_hotkeys()

    # ------------------------------------------------------------------ rules sync / models
    def _sync_rules_clicked(self) -> None:
        if self.running or self.busy:
            self._log("请先停止当前会话再同步规则。", "muted")
            return
        try:
            self.sync_btn.configure(state="disabled", text="同步中…")
        except tk.TclError:
            pass
        self._set_status("正在从 GitHub 同步规则库…", ACCENT)

        def worker() -> None:
            try:
                res = sync_rules(home=home_dir(), repo_root=REPO_ROOT)
                self._ui_queue.put(("rules_sync_done", res))
            except Exception as exc:
                self._ui_queue.put(("rules_sync_fail", str(exc)))

        threading.Thread(target=worker, daemon=True, name="rules-sync").start()

    def _reset_sync_btn(self) -> None:
        try:
            self.sync_btn.configure(state="normal" if not self.running else "disabled", text="同步规则")
        except tk.TclError:
            pass

    def _on_rules_synced(self, res) -> None:
        self._reset_sync_btn()
        self._log(f"规则同步完成：{res.summary()}", "accent")
        for gid in res.added:
            self._log(f"  新增规则：{gid}", "good")
        for gid in res.updated:
            self._log(f"  更新规则：{gid}", "good")
        for name, reason in res.skipped:
            self._log(f"  跳过 {name}：{reason}", "warn")
        self._set_status("规则库已同步", GOOD)
        if res.added or res.updated:
            self._reload_rules()

    def _check_models_async(self) -> None:
        def worker() -> None:
            try:
                st = check_models()
                self._ui_queue.put(("models_check", (st.as_dict(), "")))
            except Exception as exc:
                self._ui_queue.put(("models_check", (None, str(exc))))

        threading.Thread(target=worker, daemon=True, name="model-check").start()

    def _on_models_checked(self, status: dict | None, err: str) -> None:
        if err or status is None:
            self._log(f"模型自检失败（不影响已有模型的使用）：{err}", "muted")
            return
        self._models_ready = bool(status.get("ready"))
        if status.get("ready"):
            self._log("离线模型自检通过：Kokoro 中文配音、Argos 翻译 en→zh 已就绪。", "muted")
            if self._model_row is not None:
                try:
                    self._model_row.pack_forget()
                except tk.TclError:
                    pass
            return
        lines = []
        if not status.get("kokoro_ok"):
            miss = ", ".join(status.get("kokoro_missing") or []) or "文件不完整"
            lines.append(f"缺少 Kokoro 模型文件：{miss}（{status.get('kokoro_dir')}）")
        if not status.get("argos_ok"):
            lines.append(f"缺少 Argos 翻译 en→zh：{status.get('argos_detail')}")
        for line in lines:
            self._log(line, "warn")
        self._show_model_banner("首次使用需要下载离线模型：" + "；".join(lines))

    def _show_model_banner(self, text: str) -> None:
        try:
            if self._model_row is None:
                row = tk.Frame(self, bg="#3a2a12", highlightbackground="#7a5620", highlightthickness=1)
                self._model_lbl = tk.Label(
                    row, text=text, font=(FONT, 9), fg="#ffd9a0", bg="#3a2a12", anchor="w",
                    justify="left", wraplength=820,
                )
                self._model_lbl.pack(side="left", fill="x", expand=True, padx=14, pady=8)
                tk.Button(
                    row, text=f"下载缺失模型（{DOWNLOAD_SIZE}）", command=self._download_models,
                    font=(FONT, 9, "bold"), fg="#04101e", bg="#ffb454", activebackground="#ffc875",
                    activeforeground="#04101e", relief="flat", bd=0, padx=12, pady=6, cursor="hand2",
                ).pack(side="right", padx=10, pady=6)
                row.pack(fill="x", side="bottom")
                self._model_row = row
            else:
                self._model_lbl.configure(text=text)
                self._model_row.pack(fill="x", side="bottom")
        except tk.TclError:
            pass

    def _download_models(self) -> None:
        exe = Path(sys.executable)
        if exe.name.lower() == "pythonw.exe":
            cand = exe.with_name("python.exe")
            if cand.exists():
                exe = cand
        script = REPO_ROOT / "scripts" / "fetch_models.py"
        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        try:
            proc = subprocess.Popen([str(exe), str(script)], cwd=str(REPO_ROOT), creationflags=flags)
        except Exception as exc:
            self._log(f"启动模型下载失败：{exc}", "warn")
            return
        self._log(f"已打开模型下载窗口（{DOWNLOAD_SIZE}，完成后自动重新自检）…", "accent")
        self._set_status("正在下载离线模型…", ACCENT)

        def wait() -> None:
            proc.wait()
            self._ui_queue.put(("models_recheck", None))

        threading.Thread(target=wait, daemon=True, name="model-download-wait").start()

    def _on_hotkey(self, action: str) -> None:
        if action == "toggle":
            if self.busy:
                self._log("引擎还在加载，请稍候……", "muted")
            elif self.running:
                self._stop()
            else:
                self._start()
        elif action == "overlay":
            self._toggle_overlay()
        elif action == "history":
            self._toggle_history()
        elif action == "retranslate":
            if self.running and self.session is not None:
                self.session.request_retranslate()
                self._log("重译当前句：重新识别并翻译屏幕上的台词…", "accent")
                self._set_status("正在重译当前句…", ACCENT)
            else:
                self._log("当前没有运行中的会话，无法重译。", "muted")

    def _toggle_overlay(self) -> None:
        if self.overlay is None:
            return
        hidden = self.overlay.toggle_hidden()
        if hidden:
            self._log("覆盖层已隐藏（游戏原文可见），再按一次恢复。", "accent")
            self._set_status(f"覆盖层已隐藏 · {self._hotkeys()['overlay']} 恢复", WARN)
            self.card_status.configure(text="运行中 · 覆盖层已隐藏", fg=WARN)
        else:
            self._log("覆盖层已恢复显示。", "accent")
            self._set_status("运行中 · 覆盖层已恢复", GOOD)
            n = len(self.session.utterances) if self.session is not None else 0
            self.card_status.configure(text=f"运行中 · 已译 {n} 句", fg=GOOD)

    def _ensure_history(self) -> HistoryWindow | None:
        if self._history is not None:
            try:
                self._history.deiconify()
                self._history.lift()
                return self._history
            except tk.TclError:
                self._history = None
        try:
            win = HistoryWindow(self, on_close=self._on_history_closed, hotkey_hint=self._hotkeys()["history"])
            win.set_rows(self._history_utts)
            self._history = win
            return win
        except Exception as exc:
            self._log(f"打开对话历史失败：{exc}", "warn")
            self._history = None
            return None

    def _toggle_history(self) -> None:
        if self._history is not None:
            self._on_history_closed()
            return
        win = self._ensure_history()
        if win is not None:
            self._log("对话历史窗口已打开（再按快捷键或点「对话历史」隐藏）。", "muted")

    def _on_history_closed(self) -> None:
        win, self._history = self._history, None
        if win is not None:
            try:
                win.destroy()
            except tk.TclError:
                pass

    def _reload_rules(self) -> None:
        if self.running:
            return
        games, warns = load_games(REPO_ROOT)
        self.warnings = warns
        try:
            self.installed = scan_all(manifest=wrap_doc(games))
        except Exception as exc:  # scanning a broken registry must never crash the launcher
            self.installed = []
            self._log(f"游戏库扫描失败：{exc}", "warn")
        matched = {g.manifest_id: g for g in self.installed if g.manifest_id}
        entries: list[dict] = []
        games_by_id: dict[str, dict] = {}
        for g in games:
            gid = g["id"]
            games_by_id[gid] = g
            path_info = rule_origin(gid)
            inst = matched.get(gid)
            origin = path_info or "规则库"
            entries.append({
                "id": gid, "title": g.get("title", gid), "game": g, "origin": origin,
                "installed": inst, "label": self._list_label(g.get("title", gid), origin, inst),
            })
        # installed games the rule repository does not know yet
        manifest_ids = set(games_by_id)
        for inst in self.installed:
            if inst.manifest_id in manifest_ids:
                continue
            exe_name = inst.exe.name if inst.exe else ""
            draft = new_game_entry(inst.title, [exe_name] if exe_name else None)
            gid = draft["id"]
            if gid in games_by_id:  # same title installed twice
                gid = f"{gid}-{inst.app_id}"
                draft["id"] = gid
            games_by_id[gid] = draft
            entries.append({
                "id": gid, "title": inst.title, "game": draft, "origin": "未收录",
                "installed": inst, "label": self._list_label(inst.title, "未收录", inst),
            })
        self.games = games_by_id
        self.entries = entries
        self.listbox.delete(0, "end")
        for e in entries:
            self.listbox.insert("end", "  " + e["label"])
        n_rule = sum(1 for e in entries if e["origin"] in ("规则库", "本地规则"))
        self.list_note.configure(text=f"规则库 {n_rule} 款 · 已装游戏 {len(self.installed)} 款\n未收录游戏点下方按钮，选窗口后框选区域即可使用")
        for w in warns:
            self._log(f"规则文件读取告警：{w}", "warn")
        if entries:
            keep = self.selected_id
            idx = next((i for i, e in enumerate(entries) if e["id"] == keep), 0)
            self.listbox.selection_set(idx)
            self._on_list_select()
        else:
            self._show_placeholder()

    def _list_label(self, title: str, origin: str, inst: InstalledGame | None) -> str:
        mark = {"规则库": "●", "示例": "○", "本地规则": "◆", "未收录": "＋"}.get(origin, "○")
        tail = "已安装" if inst else "未安装/自定义窗口"
        return f"{mark} {title[:22]:<22} {tail}"

    def _select_by_id(self, gid: str) -> None:
        for i, e in enumerate(self.entries):
            if e["id"] == gid:
                self.listbox.selection_clear(0, "end")
                self.listbox.selection_set(i)
                self.listbox.see(i)
                self._on_list_select()
                return

    def _show_placeholder(self) -> None:
        self.selected_id = None
        self.title_lbl.configure(text="选择左侧的游戏")
        self.sub_lbl.configure(text="")
        self.card_region.configure(text="—")
        self.card_voice.configure(text="—")
        self.card_status.configure(text="待机")

    def _entry(self, gid: str | None) -> dict | None:
        if not gid:
            return None
        return next((e for e in self.entries if e["id"] == gid), None)

    def _on_list_select(self, _ev=None) -> None:
        sel = self.listbox.curselection()
        if not sel:
            return
        e = self.entries[sel[0]]
        self.selected_id = e["id"]
        self.manual_target = None if not self.args.target_title else self.manual_target
        g = e["game"]
        self.title_lbl.configure(text=e["title"])
        sub = [g.get("id", "")]
        sub.append(e["origin"])
        if g.get("engine"):
            sub.append(f"引擎 {g['engine']}")
        if e["installed"]:
            sub.append(str(e["installed"].install_dir))
        self.sub_lbl.configure(text="  ·  ".join(sub))
        self._refresh_cards()
        self.launch_btn.configure(state="normal" if (e["installed"] and e["installed"].exe) else "disabled")

    def _refresh_cards(self) -> None:
        e = self._entry(self.selected_id)
        if not e:
            return
        g = e["game"]
        regions = g.get("capture", {}).get("regions", [])
        d = next((r for r in regions if r.get("kind", "dialogue") == "dialogue"), None)
        if d:
            r = d["rect"]
            self.card_region.configure(text=f"x {r['x']:.2f}  y {r['y']:.2f}  w {r['w']:.2f}  h {r['h']:.2f}")
        voices = g.get("voices") or []
        speakers = g.get("speakers") or {}
        if voices:
            named = [v for v in voices if v.get("speaker") != "*"]
            wildcard = next((v for v in voices if v.get("speaker") == "*"), None)
            txt = f"{len(named)} 个角色音色" if named else "默认音色"
            if wildcard:
                txt += f" · 兜底 {wildcard.get('voice', '')}"
            if speakers.get("detect") == "name_line":
                txt += " · 说话人识别"
            self.card_voice.configure(text=txt)
        else:
            self.card_voice.configure(text="未配置")

    # ------------------------------------------------------------------ target
    def _selected_game(self) -> dict | None:
        e = self._entry(self.selected_id)
        return e["game"] if e else None

    def _resolve_window(self) -> WindowInfo | None:
        if self.manual_target is not None:
            try:
                client_rect(self.manual_target.hwnd)
                return self.manual_target
            except RuntimeError:
                self.manual_target = None
        g = self._selected_game()
        if not g:
            return None
        exes = [x["name"] for x in g.get("executables", []) if x.get("name")]
        titles = [g.get("title", "")] + list(g.get("aliases", []))
        own = self._own_hwnds()
        w = find_game_window(executables=exes, titles=titles, exclude_hwnds=own, exclude_titles=["JaL10n"])
        if w is not None and not self._looks_like_overlay(w.hwnd):
            return w
        return None

    def _own_hwnds(self) -> set[int]:
        out = {self.winfo_id()}
        try:
            out.add(int(self.wm_frame(), 16))
        except Exception:
            pass
        if self.overlay is not None:
            try:
                out.add(self.overlay._hwnd())
            except Exception:
                pass
        return out

    def _looks_like_overlay(self, hwnd: int) -> bool:
        return hwnd in self._own_hwnds()

    def _require_window(self) -> WindowInfo | None:
        w = self._resolve_window()
        if w is None:
            g = self._selected_game()
            title = g.get("title", "游戏") if g else "游戏"
            messagebox.showinfo(
                "未找到游戏窗口",
                f"没有找到「{title}」的可见窗口。\n\n请先启动游戏（建议无边框窗口模式），"
                "或者使用左侧「选择任意窗口（未收录游戏）」手动指定窗口。",
                parent=self,
            )
            return None
        return w

    def _on_window_pick(self) -> None:
        if self.running:
            messagebox.showinfo("正在运行", "请先停止当前会话再切换目标窗口。", parent=self)
            return
        own = self._own_hwnds() | {self.winfo_id()}
        wins = [w for w in list_windows_detailed() if w.hwnd not in own and w.title not in ("Program Manager",)]
        wins.sort(key=lambda w: w.title.lower())
        top = tk.Toplevel(self)
        top.title("选择目标窗口")
        top.geometry("640x480+200+160")
        top.configure(bg=BG)
        top.attributes("-topmost", True)
        tk.Label(top, text="选择要翻译的游戏窗口", font=(FONT, 12, "bold"), fg=FG, bg=BG).pack(anchor="w", padx=16, pady=(14, 8))
        lb = tk.Listbox(top, bg=PANEL, fg=FG, selectbackground=ACCENT_DARK, highlightthickness=0, bd=0, font=(FONT, 10))
        lb.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        for w in wins:
            lb.insert("end", f"{w.title[:58]}    [{w.exe}]")

        def choose(_ev=None):
            sel = lb.curselection()
            if not sel:
                return
            w = wins[sel[0]]
            self.manual_target = w
            self._log(f"目标窗口：{w.title}  [{w.exe}]  hwnd={w.hwnd}", "accent")
            # unlisted game: adopt this exe in its draft rule
            e = self._entry(self.selected_id)
            if e and e["origin"] == "未收录" and w.exe:
                ex = [{"name": w.exe}]
                if not any(x.get("name", "").lower() == w.exe.lower() for x in e["game"].get("executables", [])):
                    e["game"]["executables"] = ex
                    e["game"]["capture"]["regions"][0]["rect"] = e["game"]["capture"]["regions"][0]["rect"]
            top.destroy()

        lb.bind("<Double-Button-1>", choose)
        btns = tk.Frame(top, bg=BG)
        btns.pack(fill="x", padx=14, pady=(0, 12))
        self._button(btns, "确定", choose, bg=ACCENT, fg="#04101e").pack(side="right")
        self._button(btns, "取消", top.destroy, bg=CARD, fg=FG).pack(side="right", padx=8)
        lb.bind("<Return>", choose)
        top.focus_force()

    # ------------------------------------------------------------------ rule editing
    def _save_local(self, game: dict) -> Path:
        path = save_local_game(game)
        self.games[game["id"]] = game
        for e in self.entries:
            if e["id"] == game["id"]:
                e["game"] = game
                e["origin"] = "本地规则"
                if e["installed"]:
                    e["label"] = self._list_label(e["title"], "本地规则", e["installed"])
        # refresh listbox labels without losing selection
        for i, e in enumerate(self.entries):
            self.listbox.delete(i)
            self.listbox.insert(i, "  " + e["label"])
            if e["id"] == self.selected_id:
                self.listbox.selection_set(i)
        self._refresh_cards()
        return path

    def _pick(self, kind: str) -> None:
        if self.running:
            messagebox.showinfo("正在运行", "请先停止会话再调整区域。", parent=self)
            return
        e = self._entry(self.selected_id)
        if not e:
            return
        w = self._require_window()
        if w is None:
            return
        try:
            rect = pick_region(self, w.hwnd, title=("框选对话文本区域" if kind == "dialogue" else "框选说话人/名字一行"))
        except Exception as exc:
            messagebox.showerror("框选失败", str(exc), parent=self)
            return
        if rect is None:
            return
        game = set_region(e["game"], kind, rect)
        errors, warns = validate_game_doc(wrap_doc([game]))
        if errors:
            messagebox.showerror("规则校验失败", "\n".join(errors), parent=self)
            self._log("规则校验失败：" + "；".join(errors), "warn")
            return
        path = self._save_local(game)
        label = "对话区" if kind == "dialogue" else "说话人"
        self._log(f"已更新{label}：x={rect['x']:.3f} y={rect['y']:.3f} w={rect['w']:.3f} h={rect['h']:.3f}", "good")
        self._log(f"本地规则已保存：{path}", "muted")
        for wmsg in warns:
            self._log("提示：" + wmsg, "warn")
        if self.args.auto_start and not self.running:
            pass

    def _export_rule(self) -> None:
        e = self._entry(self.selected_id)
        if not e:
            return
        game = e["game"]
        errors, warns = validate_game_doc(wrap_doc([game]))
        if errors:
            messagebox.showerror("无法导出", "规则校验未通过：\n" + "\n".join(errors), parent=self)
            return
        path = export_submission(game)
        self._log(f"规则草稿已导出：{path}", "good")
        for wm in warns:
            self._log("提示：" + wm, "warn")
        try:
            self.clipboard_clear()
            self.clipboard_append(path.read_text(encoding="utf-8"))
        except Exception:
            pass
        messagebox.showinfo(
            "规则草稿已导出",
            f"已写入：\n{path}\n\n内容已复制到剪贴板。把这个 JSON 文件作为 rules/games/<游戏>.json 提交 PR 即可（见 CONTRIBUTING.md）。",
            parent=self,
        )

    # ------------------------------------------------------------------ launch game
    def _launch_game(self) -> None:
        e = self._entry(self.selected_id)
        if not e or not e["installed"] or not e["installed"].exe:
            messagebox.showinfo("没有可执行文件", "该规则没有关联到已安装的游戏。请手动启动游戏，或用「选择任意窗口」。", parent=self)
            return
        inst: InstalledGame = e["installed"]
        try:
            subprocess.Popen([str(inst.exe)], cwd=str(inst.install_dir))
            self._log(f"已启动：{inst.exe.name}", "accent")
            self._set_status(f"正在等待「{e['title']}」窗口出现…")
            self._wait_for_window(0)
        except Exception as exc:
            messagebox.showerror("启动失败", str(exc), parent=self)

    def _wait_for_window(self, tries: int) -> None:
        if self.running:
            return
        w = self._resolve_window()
        if w is not None:
            self._set_status(f"已找到窗口：{w.title}", GOOD)
            self._log(f"窗口已就绪：{w.title}  [{w.exe}]", "good")
            return
        if tries < 60:
            self.after(500, lambda: self._wait_for_window(tries + 1))
        else:
            self._set_status("等待窗口超时，请手动点「一键开启」", WARN)

    # ------------------------------------------------------------------ start / stop
    def _start(self) -> None:
        if self.running or self.busy:
            return
        e = self._entry(self.selected_id)
        if not e:
            return
        w = self._require_window()
        if w is None:
            return
        self.manual_target = w
        game = e["game"]
        if not game.get("capture", {}).get("regions"):
            messagebox.showerror("规则不完整", "该游戏还没有对话区域，请先点「框选对话区」。", parent=self)
            return
        gpu = bool(self.gpu_var.get())
        tts_on = bool(self.tts_var.get())
        audio_on = bool(self.audio_var.get())
        self.busy = True
        self.start_btn.configure(state="disabled", text="正在加载引擎…")
        self.stop_btn.configure(state="disabled")
        self._set_status("正在加载离线引擎（首次约 10–20 秒）…", ACCENT)
        self._log(f"开始会话：{game.get('title', e['title'])}  ·  窗口 {w.title} [{w.exe}]", "accent")
        threading.Thread(
            target=self._engine_then_start,
            args=(game, w, gpu, tts_on, audio_on),
            daemon=True, name="engine-init",
        ).start()

    def _engine_then_start(self, game: dict, target: WindowInfo, gpu: bool, tts_on: bool, audio_on: bool) -> None:
        try:
            from PIL import Image

            t0 = time.perf_counter()
            if gpu not in self._ocr:
                self._ui_queue.put(("log", "加载 OCR（RapidOCR / CUDA）…"))
                try:
                    self._ocr[gpu] = OcrEngine(gpu=gpu)
                except Exception as exc:
                    self._ui_queue.put(("log", f"GPU OCR 初始化失败，回退 CPU：{exc}"))
                    self._ocr[gpu] = OcrEngine(gpu=False)
                # warm the CUDA kernels so the first real line is not slower
                try:
                    self._ocr[gpu].read(Image.new("RGB", (96, 48), (20, 20, 20)))
                except Exception:
                    pass
            ocr = self._ocr[gpu]
            if self._mt is None:
                self._ui_queue.put(("log", "加载离线翻译（Argos en→zh）…"))
                self._mt = Pipeline(
                    ArgosTranslator("en", "zh"),
                    cache_path=home_dir() / "mt_cache.json",
                )
                try:
                    self._mt.base.translate("Warm up the model.")  # loads CTranslate2 weights
                except Exception:
                    pass
            mt = self._mt
            glossary = Glossary.from_manifest(game)
            mt.glossary = glossary
            tts = None
            player = None
            if tts_on and not self._tts_failed:
                if self._tts is None:
                    self._ui_queue.put(("log", "加载中文配音（Kokoro-82M）…"))
                    from .tts import KokoroTTS

                    self._tts = KokoroTTS(prefer_gpu=gpu)
                    try:
                        self._tts._synth_one("你好", "zf_xiaoxiao", 1.0)  # warm CUDA + G2P
                    except Exception:
                        pass
                tts = self._tts
            if tts_on:
                player = AudioPlayer(enabled=audio_on)
            info = {
                "ocr": ocr.device,
                "mt": mt.name,
                "tts": getattr(tts, "device", None) if tts else None,
                "audio": player.enabled if player else False,
                "audio_error": getattr(player, "backend_error", None) if player else None,
                "load_s": round(time.perf_counter() - t0, 2),
            }
            self._ui_queue.put(("ready", (game, target, ocr, mt, tts, player, info)))
        except Exception as exc:  # surface on the UI thread
            import traceback

            self._ui_queue.put(("error", "".join(traceback.format_exception_only(type(exc), exc)).strip()))

    def _engine_ready(self, payload) -> None:
        game, target, ocr, mt, tts, player, info = payload
        self.busy = False
        if not self._entry(self.selected_id) or self._entry(self.selected_id)["game"] is not game:
            # selection changed while loading: keep going with the selected snapshot
            pass
        self._player = player
        try:
            restore_window(target.hwnd)
            self.update()
            time.sleep(0.15)
            crect = client_rect(target.hwnd)
        except RuntimeError as exc:
            self._fail_start(f"目标窗口不可见或已最小化：{exc}")
            return
        try:
            if self.overlay is not None:
                try:
                    self.overlay.destroy()
                except Exception:
                    pass
            self.overlay = Overlay(self, crect)
            self._history_utts = []
            if self._history is not None:
                self._history.clear()
            ui_q = self._ui_queue
            self.session = LiveSession(
                game=game,
                mt=mt,
                ocr=ocr,
                ui_queue=ui_q,
                tts=tts,
                player=player,
                overlay_style=merged_overlay_style(game.get("overlay"), self.cfg),
            )
            self._seen_utt = 0
            self.session.start(target.hwnd)
        except Exception as exc:
            self._fail_start(f"会话启动失败：{exc}")
            return
        self.running = True
        self._seen_utt = 0
        tts_txt = f"配音 {info['tts']}" if info.get("tts") else "配音 关"
        audio_txt = "声卡" if info.get("audio") else ("静音" if tts is not None else "无声")
        self.engine_chip.configure(
            text=f"OCR {info['ocr'].upper()}  ·  {info['mt']}  ·  {tts_txt}  ·  {audio_txt}"
        )
        self.start_btn.configure(state="disabled", text="●  运行中")
        self.stop_btn.configure(state="normal")
        for b in (self.pick_d_btn, self.pick_s_btn, self.launch_btn, self.sync_btn):
            b.configure(state="disabled")
        self._set_status(
            f"运行中 · 说话人台词一出现就原位覆盖并朗读（{time.strftime('%H:%M:%S')}）", GOOD
        )
        self._log(
            f"引擎就绪（{info['load_s']} s）：OCR={info['ocr']}  翻译={info['mt']}  "
            f"配音={info['tts'] or '关'}  音频={audio_txt}",
            "good",
        )
        if info.get("audio_error"):
            self._log(f"声卡不可用，已降级静音：{info['audio_error']}", "warn")
        self.card_status.configure(text="运行中", fg=GOOD)
        self._schedule_tick()
        proofs = list(getattr(self.args, "proof", None) or [])
        if proofs:
            times = list(getattr(self.args, "proof_at", None) or [5.0])
            if len(times) == 1 and len(proofs) > 1:
                times = times * len(proofs)
            for path, at in zip(proofs, times):
                self.after(int(float(at) * 1000), self._take_proof, target, path)
        if not getattr(self.args, "no_minimize", False):
            # one-click means the launcher gets out of the way: send it behind
            # the game window (never withdraw/iconify the master — Tk hides its
            # owned overlay Toplevel together with the root window).
            self.after(300, self._get_out_of_the_way, target)

    def _get_out_of_the_way(self, target: WindowInfo) -> None:
        try:
            self.attributes("-topmost", False)
            self.lower()
            restore_window(target.hwnd)
        except Exception:
            pass

    def _take_proof(self, target: WindowInfo, path=None) -> None:
        """Proof screenshot: the overlay normally hides itself from every screen
        capture (so the live loop never OCRs its own Chinese); briefly lift that
        for the screenshot, exactly as app.demo does."""
        if not self.running or self.overlay is None:
            return
        try:
            from .platform_win import grab

            if path is None:
                proofs = getattr(self.args, "proof", None) or []
                path = proofs[0] if proofs else "proof.png"
            if not getattr(self.args, "no_restore_proof", False):
                restore_window(target.hwnd)
                self.update()
                time.sleep(0.15)
            crect = client_rect(target.hwnd)
            self.overlay.capture_visible(True)
            self.update()
            time.sleep(0.12)
            img = grab(crect)
            self.overlay.capture_visible(False)
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            img.save(path)
            self._log(f"验证截图已保存：{path}", "accent")
        except Exception as exc:
            self._log(f"验证截图失败：{exc}", "warn")

    def _fail_start(self, message: str) -> None:
        self.busy = False
        if self._player is not None:
            try:
                self._player.close()
            except Exception:
                pass
            self._player = None
        self.start_btn.configure(state="normal", text="▶  一键开启汉化 + 配音")
        self.stop_btn.configure(state="disabled")
        for b in (self.pick_d_btn, self.pick_s_btn, self.launch_btn, self.sync_btn):
            b.configure(state="normal")
        self._reset_sync_btn()
        self._set_status(message, DANGER)
        self._log(message, "warn")
        messagebox.showerror("无法开启", message, parent=self)

    def _stop(self) -> None:
        if not self.running and not self.busy:
            return
        sess = self.session
        self.session = None
        if sess is not None:
            try:
                sess.stop()
            except Exception as exc:
                self._log(f"停止会话时出错：{exc}", "warn")
            if getattr(self.args, "session_json", None):
                try:
                    snap = sess.snapshot()
                    path = Path(self.args.session_json)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
                    self._log(f"会话数据已保存：{path}", "muted")
                except Exception as exc:
                    self._log(f"保存会话数据失败：{exc}", "warn")
        if self._player is not None:
            try:
                self._player.close()
            except Exception:
                pass
            self._player = None
        if self.overlay is not None:
            try:
                self.overlay.clear()
                self.overlay.destroy()
            except Exception:
                pass
            self.overlay = None
        self.running = False
        self.busy = False
        if self._tick_job is not None:
            try:
                self.after_cancel(self._tick_job)
            except Exception:
                pass
            self._tick_job = None
        self.start_btn.configure(state="normal", text="▶  一键开启汉化 + 配音")
        self.stop_btn.configure(state="disabled")
        for b in (self.pick_d_btn, self.pick_s_btn, self.launch_btn, self.sync_btn):
            b.configure(state="normal")
        self._reset_sync_btn()
        self.card_status.configure(text="待机", fg=FG)
        self._set_status("已停止，已还原（游戏文件未被修改）", MUTED)
        self._log("会话已停止，覆盖层已清除，游戏原文件未被修改。", "muted")

    # ------------------------------------------------------------------ event pump
    def _drain_events(self) -> None:
        try:
            while True:
                kind, payload = self._ui_queue.get_nowait()
                if kind == "render":
                    if self.overlay is not None:
                        self.overlay.render(payload)
                elif kind == "clear":
                    if self.overlay is not None:
                        self.overlay.clear()
                elif kind == "log":
                    self._log(str(payload))
                elif kind == "ready":
                    self._schedule_tick()
                    self._engine_ready(payload)
                elif kind == "error":
                    self._fail_start(f"引擎加载失败：{payload}")
                elif kind == "hotkey":
                    self._on_hotkey(str(payload))
                elif kind == "geometry":
                    if self.overlay is not None:
                        self.overlay.set_rect(payload)
                elif kind == "geometry_min":
                    if self.overlay is not None:
                        self.overlay.set_minimized(bool(payload))
                        if payload:
                            self._log("游戏窗口已最小化，覆盖层已自动隐藏。", "muted")
                        else:
                            self._log("游戏窗口已恢复，覆盖层重新贴合窗口。", "muted")
                elif kind == "rules_sync_done":
                    self._on_rules_synced(payload)
                elif kind == "rules_sync_fail":
                    self._reset_sync_btn()
                    self._log(f"规则同步失败（已保留现有规则，离线也可正常使用）：{payload}", "warn")
                    self._set_status("规则同步失败：无法连接 GitHub", WARN)
                elif kind == "models_check":
                    status, err = payload
                    self._on_models_checked(status, err)
                elif kind == "models_recheck":
                    self._check_models_async()
        except queue.Empty:
            pass
        except Exception as exc:
            self._log(f"界面事件错误：{exc}", "warn")
        self.after(30, self._drain_events)

    def _schedule_tick(self) -> None:
        if self._tick_job is None and self.running:
            self._tick_job = self.after(200, self._tick)

    def _tick(self) -> None:
        self._tick_job = None
        if not self.running or self.session is None:
            return
        sess = self.session
        # live-loop died unexpectedly?
        t = getattr(sess, "_thread", None)
        if t is not None and not t.is_alive():
            self._log("实时循环线程已退出，自动停止。", "warn")
            self._stop()
            return
        snap = sess.snapshot()
        utts = snap.get("utterances", [])
        for u in utts[self._seen_utt:]:
            timings = u.get("timings_ms") or u.get("timings") or {}
            if not timings:
                timings = {}
            lat = timings.get("overlay_submitted")
            lat_txt = f"  上屏 {lat:.0f} ms" if isinstance(lat, (int, float)) else ""
            spk = u.get("speaker") or ""
            voice = (u.get("voice") or {}).get("kokoro_voice", "")
            head = f"{spk + '：' if spk else ''}"
            self._log(f"{head}{u['source']}  →  {u['zh']}{lat_txt}" + (f"  ♪{voice}" if voice else ""), "good")
            self._history_utts.append(u)
            if self._history is not None:
                try:
                    self._history.add(u)
                except tk.TclError:
                    self._history = None
        self._seen_utt = len(utts)
        stats = snap.get("stats", {})
        self.stats_lbl.configure(
            text=f"已译 {len(utts)} 句 · OCR {stats.get('ocr_runs', 0)} 次 · 轮询 {stats.get('polls', 0)}"
        )
        self.card_status.configure(text=f"运行中 · 已译 {len(utts)} 句", fg=GOOD)
        self._tick_job = self.after(250, self._tick)

    # ------------------------------------------------------------------ close
    def _on_close(self) -> None:
        try:
            if self._keys is not None:
                try:
                    self._keys.stop()
                except Exception:
                    pass
                self._keys = None
            if self.running or self.session is not None:
                self._stop()
        finally:
            try:
                self.destroy()
            except Exception:
                pass
        if getattr(self.args, "quit_after", None):
            self.quit()


def rule_origin(game_id: str) -> str | None:
    from .rules import find_rule_path

    found = find_rule_path(game_id)
    if not found:
        return None
    _, origin = found
    return {"rule": "规则库", "example": "示例", "local": "本地规则"}.get(origin, origin)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="JaL10n launcher")
    ap.add_argument("--no-gpu", action="store_true")
    ap.add_argument("--no-tts", action="store_true")
    ap.add_argument("--no-audio", action="store_true")
    ap.add_argument("--select", default=None, help="preselect a game id")
    ap.add_argument("--target-title", default=None, help="force a window title substring")
    ap.add_argument("--auto-start", action="store_true", help="demo/smoke: click start automatically")
    ap.add_argument("--topmost", action="store_true", help="keep the launcher above other windows")
    ap.add_argument("--no-minimize", action="store_true", help="keep the launcher visible after starting")
    ap.add_argument(
        "--proof", action="append", default=None,
        help="smoke/demo: save a game-window screenshot with the overlay visible (repeatable with --proof-at)",
    )
    ap.add_argument(
        "--proof-at", action="append", type=float, default=None,
        help="seconds after session start to take each --proof (one value applies to all; default 5.0)",
    )
    ap.add_argument("--no-restore-proof", action="store_true", help="verification: do not restore/un-minimize the game for --proof")
    ap.add_argument("--session-json", default=None, help="write the session snapshot JSON on stop (smoke/measurement)")
    ap.add_argument("--quit-after", type=float, default=None, help="close after N seconds (smoke)")
    ap.add_argument("--no-hotkeys", action="store_true", help="disable global hotkeys (tests / automation)")
    ap.add_argument("--open-history", action="store_true", help="open the dialogue history window at startup")
    ap.add_argument("--open-settings", action="store_true", help="open the hotkey settings window at startup")
    ap.add_argument("--sync-rules", action="store_true", help="sync the community rule library from GitHub on startup")
    args = ap.parse_args(argv)
    app = Launcher(args)
    app.protocol("WM_DELETE_WINDOW", app._on_close)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
