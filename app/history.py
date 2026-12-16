"""Dialogue history window ("ChatBox" in RSTGameTranslation) + a pure row formatter.

Every utterance the live loop produces is also appended here: index, speaker,
OCR source, Chinese translation, time-to-overlay and the voice that read it.
Double-click a row (or press the button) to copy the translation. The window is
read-only: it never feeds anything back into the pipeline.
"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

BG = "#0e1219"
PANEL = "#151b25"
CARD = "#1b2331"
CARD_HI = "#243044"
BORDER = "#2a3649"
FG = "#e9eef7"
MUTED = "#8b99ae"
DIM = "#5f6c80"
ACCENT_DARK = "#1f4f86"
FONT = "Microsoft YaHei UI"

#: (column key, heading, width px, anchor)
COLUMNS: tuple[tuple[str, str, int, str], ...] = (
    ("index", "#", 44, "center"),
    ("speaker", "说话人", 96, "w"),
    ("source", "原文（OCR）", 320, "w"),
    ("zh", "中文译文", 320, "w"),
    ("latency", "上屏", 72, "e"),
    ("voice", "音色", 104, "w"),
)


def _as_dict(utt) -> dict:
    return utt.as_dict() if hasattr(utt, "as_dict") else dict(utt)


def format_utterance_row(utt) -> tuple[str, str, str, str, str, str]:
    """Turn an Utterance (dataclass or snapshot dict) into one display row."""
    d = _as_dict(utt)
    idx = str(d.get("index", ""))
    speaker = str(d.get("speaker") or "").strip() or "—"
    source = " ".join(str(d.get("source") or "").split())
    zh = " ".join(str(d.get("zh") or "").split())
    timings = d.get("timings_ms") or d.get("timings") or {}
    lat = timings.get("overlay_submitted")
    latency = f"{lat:.0f} ms" if isinstance(lat, (int, float)) else "—"
    voice = str((d.get("voice") or {}).get("kokoro_voice") or "").strip() or "—"
    return idx, speaker, source, zh, latency, voice


class HistoryWindow(tk.Toplevel):
    """Top-level history list owned by the launcher."""

    def __init__(self, master: tk.Misc, on_close=None) -> None:
        super().__init__(master)
        self.title("JaL10n · 对话历史")
        self.geometry("1000x430+120+150")
        self.minsize(720, 260)
        self.configure(bg=BG)
        self.attributes("-topmost", True)
        self._on_close = on_close
        self._count = 0

        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Jal.Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG,
            rowheight=27, borderwidth=0, font=(FONT, 9),
        )
        style.configure(
            "Jal.Treeview.Heading", background=CARD, foreground=MUTED, relief="flat",
            borderwidth=0, font=(FONT, 9, "bold"), padding=(6, 5),
        )
        style.map(
            "Jal.Treeview",
            background=[("selected", ACCENT_DARK)],
            foreground=[("selected", "#ffffff")],
        )

        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=14, pady=(12, 6))
        tk.Label(head, text="对话历史", font=(FONT, 12, "bold"), fg=FG, bg=BG).pack(side="left")
        self.count_lbl = tk.Label(head, text="0 句", font=(FONT, 9), fg=MUTED, bg=BG)
        self.count_lbl.pack(side="left", padx=(10, 0), pady=(4, 0))
        self.hint_lbl = tk.Label(
            head, text="双击一行复制译文 · Ctrl+Alt+H 显示/隐藏本窗口", font=(FONT, 8), fg=DIM, bg=BG
        )
        self.hint_lbl.pack(side="right", pady=(4, 0))

        body = tk.Frame(self, bg=PANEL, highlightbackground=BORDER, highlightthickness=1)
        body.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        self.tree = ttk.Treeview(
            body, columns=[c[0] for c in COLUMNS], show="headings", style="Jal.Treeview", selectmode="browse"
        )
        for key, title, width, anchor in COLUMNS:
            self.tree.heading(key, text=title, anchor=anchor)
            self.tree.column(key, width=width, minwidth=40, anchor=anchor, stretch=(key in ("source", "zh")))
        ysb = ttk.Scrollbar(body, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=ysb.set)
        ysb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Double-Button-1>", self._copy_selected)

        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=14, pady=(0, 12))
        tk.Button(
            bar, text="复制译文", command=self._copy_selected, font=(FONT, 9), fg=FG, bg=CARD,
            activebackground=CARD_HI, activeforeground=FG, relief="flat", bd=0, padx=12, pady=6, cursor="hand2",
        ).pack(side="left")
        tk.Button(
            bar, text="清空", command=self.clear, font=(FONT, 9), fg=FG, bg=CARD,
            activebackground=CARD_HI, activeforeground=FG, relief="flat", bd=0, padx=12, pady=6, cursor="hand2",
        ).pack(side="left", padx=(8, 0))
        tk.Button(
            bar, text="关闭", command=self.close, font=(FONT, 9), fg=FG, bg=CARD,
            activebackground=CARD_HI, activeforeground=FG, relief="flat", bd=0, padx=12, pady=6, cursor="hand2",
        ).pack(side="right")
        self.protocol("WM_DELETE_WINDOW", self.close)

    # -- data ---------------------------------------------------------------
    def add(self, utt) -> str:
        row = format_utterance_row(utt)
        iid = self.tree.insert("", "end", values=row)
        self.tree.see(iid)
        self._count += 1
        self._update_count()
        return iid

    def set_rows(self, utts) -> None:
        self.clear()
        for u in utts:
            row = format_utterance_row(u)
            self.tree.insert("", "end", values=row)
        self._count = len(self.tree.get_children())
        self._update_count()
        kids = self.tree.get_children()
        if kids:
            iid = kids[-1]
            self.tree.see(iid)
            self.tree.selection_set(iid)

    def clear(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self._count = 0
        self._update_count()

    def rows(self) -> list[tuple[str, ...]]:
        return [tuple(str(v) for v in self.tree.item(iid, "values")) for iid in self.tree.get_children()]

    def _update_count(self) -> None:
        self.count_lbl.configure(text=f"{self._count} 句")

    # -- actions ------------------------------------------------------------
    def _copy_selected(self, _ev=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        vals = self.tree.item(sel[0], "values")
        if len(vals) < 4:
            return
        zh = str(vals[3])
        try:
            self.clipboard_clear()
            self.clipboard_append(zh)
        except tk.TclError:
            return
        self.hint_lbl.configure(text="已复制译文到剪贴板", fg="#57d68a")
        self.after(1600, lambda: self._safe_reset_hint())

    def _safe_reset_hint(self) -> None:
        try:
            self.hint_lbl.configure(text="双击一行复制译文 · Ctrl+Alt+H 显示/隐藏本窗口", fg=DIM)
        except tk.TclError:
            pass

    def close(self) -> None:
        cb = self._on_close
        if cb is not None:
            cb()
        else:
            self.destroy()
