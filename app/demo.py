"""End-to-end demo: a fake game window, translated live by the real pipeline.

    python -m app.demo --gpu --out out

Writes out/before.png, out/after.png, out/timings.json and exits non-zero unless
the composited overlay can be read back as Chinese by OCR.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
import time
import tkinter as tk
from pathlib import Path

from .ocr_engine import OcrEngine
from .overlay import Overlay
from .pipeline import Frame, RealtimeTranslator
from .platform_win import Rect, client_rect, find_window, grab
from .translate import ArgosTranslator, Glossary, Pipeline

ROOT = Path(__file__).resolve().parent.parent
CJK = re.compile(r"[\u4e00-\u9fff]")
RUNS = 3

SPEAKER = "Commander Vex"
BODY = [
    "The reactor is already unstable. If we cut the coolant",
    "lines now, the whole district goes dark before dawn.",
    "Find the override key and bring it to the bridge.",
]


def build_fake_game(root: tk.Tk, w: int = 1280, h: int = 720) -> tk.Canvas:
    root.title("SECTOR 7 - DEMO BUILD")
    root.geometry(f"{w}x{h}+40+40")
    root.attributes("-topmost", True)  # the demo window must stay on top; the desktop is shared
    root.configure(bg="#12161e")
    c = tk.Canvas(root, width=w, height=h, bg="#12161e", highlightthickness=0)
    c.pack(fill="both", expand=True)
    for i in range(0, w, 80):
        c.create_line(i, 0, i - 160, h - 250, fill="#1b2230", width=3)
    px0, py0 = 60, h - 258
    c.create_rectangle(px0, py0, w - 60, h - 46, fill="#1c1c22", outline="#46505f", width=2)
    c.create_text(px0 + 34, py0 + 20, anchor="nw", text=SPEAKER,
                  fill="#f0c45c", font=("Segoe UI Semibold", 27))
    y = py0 + 84
    for line in BODY:
        c.create_text(px0 + 34, y, anchor="nw", text=line,
                      fill="#e8ecf4", font=("Segoe UI", 23))
        y += 44
    c.create_text(40, 34, anchor="nw", text="SECTOR 7  //  O2 61%  //  03:12",
                  fill="#78c8ff", font=("Consolas", 15))
    c.create_text(w - 320, 34, anchor="nw", text="[E] Interact   [Q] Journal",
                  fill="#78c8ff", font=("Consolas", 15))
    return c


def load_game(path: Path, game_id: str) -> dict:
    doc = json.loads(path.read_text(encoding="utf-8"))
    for g in doc["games"]:
        if g["id"] == game_id:
            return g
    raise SystemExit(f"{game_id} not in {path}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default="steam:292030")
    ap.add_argument("--manifest", default=str(ROOT / "manifest/examples/manifest.example.json"))
    ap.add_argument("--out", default=str(ROOT / "out"))
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--reuse-cache", action="store_true",
                    help="load out/mt_cache.json so the run measures the cached path")
    ap.add_argument("--speak", action="store_true",
                    help="after the frame, run speaker->voice routing + Kokoro TTS and save out/tts.wav")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    game = load_game(Path(args.manifest), args.game)

    root = tk.Tk()
    build_fake_game(root)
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
    rt = RealtimeTranslator(game, mt, gpu=args.gpu, overlay_style=game.get("overlay"))
    print(f"ocr: {rt.ocr.device}  mt: {mt.name}  window: {crect}")

    grab(crect).save(out / "before.png")
    # Warm the engines (argos model load, cudnn autotune) with something that is
    # not the demo text, so iteration 0 still measures a cold translation.
    mt.translate("Warm up the model.")
    rt.ocr.read(grab(crect).crop((0, 0, 64, 64)))
    frames: list[Frame] = []
    state = {"i": 0}

    def iteration() -> None:
        if state["i"] >= RUNS:
            root.after(120, finish)
            return
        frame = rt.step(hwnd)
        frames.append(frame)
        overlay.render(frame.items)
        state["i"] += 1
        root.after(140, iteration)

    def finish() -> None:
        overlay.capture_visible(True)  # only for the proof screenshot
        root.update()
        after = grab(Rect(crect.x, crect.y, crect.w, crect.h))
        after.save(out / "after.png")
        overlay.capture_visible(False)
        back = [ln.text for ln in OcrEngine(gpu=args.gpu).read(after)]
        zh = [t for t in back if CJK.search(t)]
        warm = {
            stage: statistics.median(f.timings[stage] for f in frames)
            for stage in frames[-1].timings
        }
        report = {
            "game": game["id"],
            "ocr_device": rt.ocr.device,
            "ocr_providers": rt.ocr.providers,
            "mt": mt.name,
            "runs": RUNS,
            "warm_median_ms": {k: round(v, 1) for k, v in warm.items()},
            "first_run_ms": {k: round(v, 1) for k, v in frames[0].timings.items()},
            "uncached_translate_ms": round(frames[0].timings["translate"], 1),
            "frame": frames[-1].as_dict(),
            "readback": back,
            "readback_chinese": zh,
        }
        if args.speak:
            from .tts import KokoroTTS, resolve_voice, save_wav

            tts = KokoroTTS(prefer_gpu=args.gpu)
            choice = resolve_voice(game, frames[-1].speaker)
            text = " ".join(z for _, z in frames[-1].translations)
            tts.synthesize("你好", choice)  # warm kernels; first call on CUDA is ~3x slower
            res = tts.synthesize(text, choice)
            save_wav(out / "tts.wav", res["audio"], res["sample_rate"])
            report["tts"] = {k: (round(v, 1) if isinstance(v, float) else v)
                             for k, v in res.items() if k != "audio"}
            report["tts"]["text"] = text
            report["tts"]["wav"] = str(out / "tts.wav")
        (out / "timings.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"speaker": frames[-1].speaker,
                          "zh": [z for _, z in frames[-1].translations],
                          "warm_median_ms": report["warm_median_ms"]},
                         ensure_ascii=False, indent=2))
        print("readback:", zh)
        root.after(150, root.destroy)

    root.after(500, iteration)
    root.mainloop()
    mt.save()

    if errors:
        print("FAIL: demo aborted with an exception\n" + "\n".join(errors), file=sys.stderr)
        return 1
    if not frames:
        print("FAIL: no frame produced", file=sys.stderr)
        return 1
    if not report_readback_chinese(out):
        print("FAIL: overlay text was not readable as Chinese", file=sys.stderr)
        return 1
    print("PASS: overlay rendered in place and read back as Chinese")
    return 0


def report_readback_chinese(out: Path) -> bool:
    doc = json.loads((out / "timings.json").read_text(encoding="utf-8"))
    return bool(doc.get("readback_chinese"))


if __name__ == "__main__":
    raise SystemExit(main())
