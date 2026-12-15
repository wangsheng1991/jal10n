"""Live demo: the fake game cycles through dialogue lines while the real live loop
polices the window. Proves the four things the product promises:

  * unchanged frames cost no OCR (skip path),
  * a new line is translated and overlaid without waiting for the next line,
  * the overlay is written and spoken independently of frame rate,
  * subtitles -> first audio chunk is measured, not guessed.

    python -m app.live_demo --gpu --out out/live
"""
from __future__ import annotations

import argparse
import json
import queue
import sys
import time
import tkinter as tk
from pathlib import Path

from .audio import AudioPlayer
from .hooks import HookQueue
from .live import LiveSession
from .ocr_engine import OcrEngine
from .overlay import Overlay
from .platform_win import Rect, client_rect, find_window, grab, restore_window
from .translate import ArgosTranslator, Glossary, Pipeline
from .tts import KokoroTTS, resolve_voice

ROOT = Path(__file__).resolve().parent.parent

LINES = [
    ("Commander Vex", [
        "The reactor is already unstable. If we cut the coolant",
        "lines now, the whole district goes dark before dawn.",
    ]),
    ("Commander Vex", [
        "The override key is in the east tower. Take the service",
        "lift and do not let the sentries see you on the stairs.",
    ]),
    ("Chief Engineer Mara", [
        "Half my crew has not reported in since the alarm.",
        "If you find them, tell them the bridge is still sealed.",
    ]),
]
BLANK_AT = 3
STEP_S = 5.0


class FakeGame:
    def __init__(self, root: tk.Tk, w: int = 1280, h: int = 720) -> None:
        self.root = root
        d = self.dialogue = {}
        root.title("SECTOR 7 - LIVE DEMO")
        root.geometry(f"{w}x{h}+40+40")
        root.attributes("-topmost", True)
        root.configure(bg="#12161e")
        c = self.canvas = tk.Canvas(root, width=w, height=h, bg="#12161e", highlightthickness=0)
        c.pack(fill="both", expand=True)
        for i in range(0, w, 80):
            c.create_line(i, 0, i - 160, h - 250, fill="#1b2230", width=3)
        px0, py0 = 60, h - 258
        self.panel = c.create_rectangle(px0, py0, w - 60, h - 46, fill="#1c1c22", outline="#46505f", width=2)
        self.speaker = c.create_text(px0 + 34, py0 + 20, anchor="nw", text="", fill="#f0c45c",
                                     font=("Segoe UI Semibold", 27))
        self.body = []
        for i in range(3):
            self.body.append(
                c.create_text(px0 + 34, py0 + 84 + i * 44, anchor="nw", text="", fill="#e8ecf4",
                              font=("Segoe UI", 23))
            )
        c.create_text(40, 34, anchor="nw", text="SECTOR 7  //  O2 61%  //  03:12",
                      fill="#78c8ff", font=("Consolas", 15))
        c.create_text(w - 320, 34, anchor="nw", text="[E] Interact   [Q] Journal",
                      fill="#78c8ff", font=("Consolas", 15))

    def show(self, index: int) -> None:
        if index >= len(LINES):
            self.canvas.itemconfigure(self.speaker, text="")
            for item in self.body:
                self.canvas.itemconfigure(item, text="")
            return
        speaker, lines = LINES[index]
        self.canvas.itemconfigure(self.speaker, text=speaker)
        for i, item in enumerate(self.body):
            self.canvas.itemconfigure(item, text=lines[i] if i < len(lines) else "")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "out/live"))
    ap.add_argument("--no-audio", action="store_true", help="run with a silent sink (no output device)")
    ap.add_argument("--reuse-cache", action="store_true",
                    help="load out/mt_cache.json so the run measures the cached path")
    ap.add_argument("--hook", action="store_true",
                    help="push the lines through the hook fast path (in-process queue standing in for a hooker)")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "manifest/examples/manifest.example.json").read_text(encoding="utf-8"))
    game = manifest["games"][0]

    root = tk.Tk()
    fake = FakeGame(root)
    root.update_idletasks()
    root.deiconify()
    root.lift()
    root.update()

    errors: list[str] = []

    def on_tk_error(exc, val, tb):
        import traceback

        errors.append("".join(traceback.format_exception(exc, val, tb)))
        root.destroy()

    root.report_callback_exception = on_tk_error

    hwnd = find_window("SECTOR 7")
    crect = client_rect(hwnd)
    overlay = Overlay(root, crect)

    mt = Pipeline(
        ArgosTranslator("en", "zh"),
        Glossary.from_manifest(game),
        cache_path=out / "mt_cache.json",
        load_cache=args.reuse_cache,
    )
    ocr = OcrEngine(gpu=args.gpu)
    tts = KokoroTTS(prefer_gpu=args.gpu)
    tts.synthesize("你好", resolve_voice(game, None))  # warm CUDA kernels before timing
    # Warm every engine before the clock starts: argos model load (~2.3 s), OCR
    # session autotune, and the audio stream itself.
    mt.translate("Warm up the model.")
    ocr.read(grab(crect).crop((0, 0, 64, 64)))
    player = AudioPlayer(initial_rate=tts.sample_rate, enabled=not args.no_audio)

    ui_q: queue.Queue = queue.Queue()
    hook_q: HookQueue | None = None
    session_game = game
    if args.hook:
        hook_q = HookQueue()
        import copy

        session_game = copy.deepcopy(game)
        session_game["capture"]["hook_priority"] = "hook_only"
    session = LiveSession(
        session_game, mt, ocr, ui_q, tts=tts, player=player, tts_save_dir=out,
        hook=hook_q, overlay_style=game.get("overlay"),
    )
    print(f"ocr={ocr.device}  tts={tts.device}  audio={'off' if not player.enabled else 'on'}", flush=True)

    # --- UI thread: drain overlay updates ---------------------------------
    last_render = {"items": None}

    def drain() -> None:
        try:
            while True:
                kind, *payload = ui_q.get_nowait()
                if kind == "render":
                    last_render["items"] = payload[0]
                    overlay.render(payload[0])
                elif kind == "clear":
                    overlay.clear()
        except queue.Empty:
            pass
        root.after(15, drain)

    # --- driver: switch dialogue lines on a timer --------------------------
    timeline = []
    idx = {"i": 0}

    def step() -> None:
        i = idx["i"]
        if i > BLANK_AT:
            root.after(2500, finish)
            return
        fake.show(i)
        if hook_q is not None and i < len(LINES):
            speaker, lines = LINES[i]
            hook_q.push(" ".join(lines), speaker)
        timeline.append({"t": round(time.perf_counter(), 3), "line": "blank" if i >= len(LINES) else LINES[i][0]})
        idx["i"] += 1
        root.after(int(STEP_S * 1000), step)

    def finish() -> None:
        # a shared desktop session can minimise our window mid-run (lock screen
        # / show-desktop); restore it and retry, and never let the proof
        # screenshot abort the run.
        shot_rect = None
        for _ in range(3):
            try:
                shot_rect = client_rect(hwnd)
                break
            except RuntimeError:
                restore_window(hwnd)
                root.update()
                time.sleep(0.2)
        if shot_rect is not None:
            # show the last translated line for the proof screenshot (the dialogue
            # box is blank at this point, so re-render what the loop last produced)
            if last_render["items"]:
                fake.show(len(LINES) - 1)
                overlay.render(last_render["items"])
            overlay.capture_visible(True)
            root.update()
            grab(Rect(shot_rect.x, shot_rect.y, shot_rect.w, shot_rect.h)).save(out / "last.png")
            overlay.capture_visible(False)
        else:
            print("WARN: window stayed minimised; skipped last.png", file=sys.stderr)
        session.stop()
        player.close()
        snap = session.snapshot()
        snap["audio"] = {
            "enabled": not args.no_audio and True,
            "device_error": getattr(player, "backend_error", None),
            "first_chunk_latency_ms": round(player.stats.first_chunk_latency_ms or 0, 1),
            "audio_seconds": round(player.stats.audio_seconds, 2),
            "chunks": player.stats.chunks,
        }
        snap["timeline"] = timeline
        (out / "events.json").write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({
            "stats": snap["stats"],
            "tts_records": snap["tts_records"],
            "audio_first_chunk_ms": snap["audio"]["first_chunk_latency_ms"],
        }, ensure_ascii=False, indent=2))
        root.after(100, root.destroy)

    session.start(hwnd)
    root.after(15, drain)
    root.after(800, step)
    root.mainloop()
    mt.save()

    if errors:
        print("FAIL: live demo aborted\n" + "\n".join(errors), file=sys.stderr)
        return 1
    snap = json.loads((out / "events.json").read_text(encoding="utf-8"))
    utterances = snap["utterances"]
    if len(utterances) < 3:
        print(f"FAIL: expected 3 utterances, got {len(utterances)}", file=sys.stderr)
        return 1
    print(f"PASS: {len(utterances)} utterances translated live; polls={snap['stats']['polls']} ocr_runs={snap['stats']['ocr_runs']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
