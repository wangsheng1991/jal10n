"""Live loop: poll the game window, skip frames that did not change, OCR only
stable frames, translate new utterances, push overlay items to the UI thread and
stream the translation into TTS -> audio player.

Change detection matters: OCR costs ~150 ms and a dialogue box is static most of
the time, so unchanged polls cost only the ~15 ms screen grab + ~1 ms diff.
"""
from __future__ import annotations

import queue
import re
import threading
import time
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from .audio import AudioPlayer
from .hooks import HookLine, HookSource
from .layout import Block, fit_font_px, group_lines, plate_color
from .ocr_engine import OcrEngine
from .overlay import RenderItem
from .platform_win import client_rect, grab
from .translate import Translator
from .tts import KokoroTTS, resolve_voice, save_wav, split_sentences

# 160x40 is the smallest signature where a line-to-line change still moves ~3 %
# of pixels (measured: 2.9 % line->line, 6.3 % blank->line, 0 % unchanged),
# leaving a 3x margin above the 1 % threshold. Cost: ~0.5 ms per frame.
SIG_SIZE = (160, 40)


def frame_signature(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("L").resize(SIG_SIZE, Image.BILINEAR), dtype=np.float32)


def changed_fraction(a: np.ndarray, b: np.ndarray, pixel_delta: float = 20.0) -> float:
    return float((np.abs(a - b) > pixel_delta).mean())


def filter_excluded(lines, exclude, ox: float, oy: float, cw: float, ch: float):
    """Drop OCR lines whose centre falls inside a dead zone.

    `exclude` rects are normalised to the client rect; `ox`/`oy` are the crop's
    origin in client pixels and `cw`/`ch` the client size. Used for a HUD button
    or watermark that a game keeps drawing inside the dialogue region (e.g. the
    'Data' button in Your Turn To Die); its glyphs would otherwise become an
    extra 'translated' body line on every utterance.
    """
    if not exclude:
        return list(lines)
    kept = []
    for ln in lines:
        cx = (ox + (ln.box[0] + ln.box[2]) / 2) / cw
        cy = (oy + (ln.box[1] + ln.box[3]) / 2) / ch
        if any(r["x"] <= cx <= r["x"] + r["w"] and r["y"] <= cy <= r["y"] + r["h"] for r in exclude):
            continue
        kept.append(ln)
    return kept


def filter_ignored(lines, patterns):
    """Drop OCR lines whose stripped text matches any regex in `patterns`.

    `region.ignore` is for lines a game keeps drawing inside the dialogue region
    that are not dialogue and cannot be cut out with a rectangle (e.g. the
    exploration-mode label "Move" in Your Turn To Die). Patterns are matched
    with re.search against the whole OCR line; anchor with ^...$ when only an
    exact line should be ignored. Invalid patterns are skipped at runtime
    (manifest/validate.py reports them as warnings).
    """
    if not patterns:
        return list(lines)
    compiled = []
    for p in patterns:
        if isinstance(p, str):
            try:
                compiled.append(re.compile(p))
            except re.error:
                continue
        else:
            compiled.append(p)
    if not compiled:
        return list(lines)
    kept = []
    for ln in lines:
        text = ln.text.strip()
        if any(rx.search(text) for rx in compiled):
            continue
        kept.append(ln)
    return kept


@dataclass
class Utterance:
    index: int
    speaker: str | None
    source: str
    zh: str
    detected_at: float
    timings: dict = field(default_factory=dict)
    voice: dict = field(default_factory=dict)
    audio_parts: list = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "index": self.index,
            "speaker": self.speaker,
            "source": self.source,
            "zh": self.zh,
            "timings_ms": {k: round(v, 1) for k, v in self.timings.items()},
            "voice": self.voice,
        }


class TtsWorker:
    """Synthesises sentences one by one and hands each chunk to the player as soon
    as it exists, so playback starts on sentence 1 instead of waiting for all."""

    def __init__(self, tts: KokoroTTS, player: AudioPlayer | None, save_dir=None) -> None:
        self.tts = tts
        self.player = player
        self.save_dir = save_dir
        self._q: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.records: dict[int, dict] = {}
        self._thread = threading.Thread(target=self._run, name="tts-worker", daemon=True)
        self._thread.start()

    def submit(self, utt: Utterance, text: str, choice) -> None:
        self._q.put((utt, text, choice))

    def close(self) -> None:
        self._stop.set()
        self._q.put(None)
        self._thread.join(timeout=60)

    def _run(self) -> None:
        while not self._stop.is_set():
            item = self._q.get()
            if item is None:
                break
            utt, text, choice = item
            sentences = split_sentences(text)
            t0 = time.perf_counter()
            first_submit = None
            audio_all = []
            for i, sentence in enumerate(sentences):
                a = self.tts._synth_one(sentence, choice.kokoro_voice, choice.speed)
                if i == 0:
                    first_submit = time.perf_counter()
                    utt.timings["tts_first_chunk"] = (first_submit - t0) * 1000
                    utt.timings["first_audio_submit"] = (first_submit - utt.detected_at) * 1000
                audio_all.append(a)
                audio_all.append(np.zeros(int(self.tts.sample_rate * 0.12), dtype=np.float32))
                if self.player is not None:
                    self.player.submit(a, self.tts.sample_rate, label=f"utt{utt.index}-s{i+1}")
            utt.timings["tts_total"] = (time.perf_counter() - t0) * 1000
            full = np.concatenate(audio_all) if audio_all else np.zeros(0, dtype=np.float32)
            utt.audio_parts.append(full)
            with self._lock:
                self.records[utt.index] = {
                    "tts_first_chunk_ms": round(utt.timings.get("tts_first_chunk", 0), 1),
                    "first_audio_submit_ms": round(utt.timings.get("first_audio_submit", 0), 1),
                    "tts_total_ms": round(utt.timings.get("tts_total", 0), 1),
                    "audio_s": round(len(full) / self.tts.sample_rate, 2),
                    "sentences": len(sentences),
                    "voice": choice.kokoro_voice,
                    "voice_rule": choice.matched,
                }
            if self.save_dir is not None:
                save_wav(self.save_dir / f"utt_{utt.index}.wav", full, self.tts.sample_rate)


class LiveSession:
    def __init__(
        self,
        game: dict,
        mt: Translator,
        ocr: OcrEngine,
        ui_queue: "queue.Queue[tuple]",
        tts: KokoroTTS | None = None,
        player: AudioPlayer | None = None,
        tts_save_dir=None,
        hook: HookSource | None = None,
        poll_ms: int = 80,
        pixel_delta: float = 15.0,
        change_threshold: float = 0.01,
        stable_threshold: float = 0.0005,
        stable_polls: int = 2,
        overlay_style: dict | None = None,
    ) -> None:
        self.game = game
        self.mt = mt
        self.ocr = ocr
        self.ui_queue = ui_queue
        self.hook = hook
        self.hook_priority = game.get("capture", {}).get("hook_priority", "hook_first")
        self._last_hook_key: str | None = None
        self._text_roi: tuple[float, float, float, float] | None = None
        self.poll_ms = poll_ms
        self.pixel_delta = pixel_delta
        self.change_threshold = change_threshold
        # Stability must be much stricter than the trigger threshold: a typewriter
        # reveal adds ~1-2 characters per 80 ms poll (~0.3 % of the signature),
        # which is below the 1 % trigger threshold but must not be OCR'd half-typed.
        self.stable_threshold = stable_threshold
        self.stable_polls = max(1, stable_polls)
        self.style = {
            "max_font_px": 26,
            "padding_px": 8,
            "text_color": "#f4f6fb",
            **(overlay_style or {}),
        }
        regions = {r["id"]: r for r in game["capture"]["regions"]}
        self.dialogue_region = next(r for r in regions.values() if r.get("kind", "dialogue") == "dialogue")
        self.exclude_rects = list(self.dialogue_region.get("exclude", []))
        self.ignore_raw = list(self.dialogue_region.get("ignore", []))
        self.ignore_patterns = []
        for pat in self.ignore_raw:
            try:
                self.ignore_patterns.append(re.compile(pat))
            except re.error:
                pass  # validate.py warns about bad patterns; one typo must not kill a session

        speakers = game.get("speakers") or {}
        self.speaker_patterns = [re.compile(p) for p in speakers.get("patterns", [])]
        # optional explicit speaker-name strip, expressed relative to the dialogue crop
        self.speaker_box: tuple[float, float, float, float] | None = None
        sreg = regions.get(speakers.get("region", "")) if speakers.get("detect") == "name_line" else None
        if sreg is not None:
            sr, dr = sreg["rect"], self.dialogue_region["rect"]
            x0 = max(sr["x"], dr["x"])
            y0 = max(sr["y"], dr["y"])
            x1 = min(sr["x"] + sr["w"], dr["x"] + dr["w"])
            y1 = min(sr["y"] + sr["h"], dr["y"] + dr["h"])
            if x1 > x0 and y1 > y0:
                self.speaker_box = (
                    (x0 - dr["x"]) / dr["w"],
                    (y0 - dr["y"]) / dr["h"],
                    (x1 - dr["x"]) / dr["w"],
                    (y1 - dr["y"]) / dr["h"],
                )

        self.tts = tts
        self.player = player
        self.tts_worker = TtsWorker(tts, player, tts_save_dir) if tts else None

        self.utterances: list[Utterance] = []
        self.stats = {
            "polls": 0, "changed": 0, "ocr_runs": 0, "same_text_skips": 0,
            "tts_jobs": 0, "ignored_lines": 0, "geometry_events": 0,
        }
        self._stop = threading.Event()
        self._force_retranslate = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_key: str | None = None
        self._last_crect = None
        self._minimized = False

    # -- speaker attribution (same rule as RealtimeTranslator) --------------
    def _speaker_of(self, block: Block) -> str | None:
        text = block.text.strip()
        if len(text) > 40:
            return None
        for pat in self.speaker_patterns:
            m = pat.match(text)
            if m and m.groupdict().get("speaker"):
                return m.group("speaker")
        return None

    def _split_speaker_lines(self, lines, crop_w: int, crop_h: int):
        """Pull the name line out of the raw OCR lines using the manifest's
        speaker strip (if any) before grouping, so a game whose name and body
        sit close together (e.g. glyph height gap < 0.6) does not glue the
        speaker onto the body block and lose the voice routing."""
        if self.speaker_box is None or crop_w <= 0 or crop_h <= 0:
            return None, list(lines)
        sx0, sy0, sx1, sy1 = self.speaker_box
        speaker = None
        body = []
        for idx, ln in enumerate(lines):
            if speaker is None:
                cx = (ln.box[0] + ln.box[2]) / 2 / crop_w
                cy = (ln.box[1] + ln.box[3]) / 2 / crop_h
                if sx0 <= cx <= sx1 and sy0 <= cy <= sy1:
                    text = ln.text.strip()
                    for pat in self.speaker_patterns:
                        m = pat.match(text)
                        if m and m.groupdict().get("speaker"):
                            speaker = m.group("speaker")
                            break
                    if speaker is not None:
                        continue
            body.append(ln)
        return speaker, body

    def start(self, hwnd: int) -> None:
        self._thread = threading.Thread(target=self._run, args=(hwnd,), name="live-loop", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=30)
        if self.tts_worker is not None:
            self.tts_worker.close()

    def _track_geometry(self, crect) -> bool:
        """Tell the UI whenever the game window moves or resizes.

        Returns True when the client size changed (detection state is reset by
        the caller so the resized frame is OCR'd fresh). Position-only moves do
        not need a re-OCR: the dialogue crop is in client coordinates.
        """
        if self._last_crect is None:
            self._last_crect = crect
            return False
        if crect == self._last_crect:
            return False
        old = self._last_crect
        self._last_crect = crect
        self.stats["geometry_events"] = self.stats.get("geometry_events", 0) + 1
        self.ui_queue.put(("geometry", crect))
        return (crect.w, crect.h) != (old.w, old.h)

    def request_retranslate(self) -> None:
        """Re-OCR and re-translate the line on screen right now (Ctrl+Alt+R).

        Safe to call from the UI thread: the live loop consumes the request on
        its next poll, forgets the previous text key / frame signature and
        re-runs the normal stable-frame -> OCR -> translate -> overlay path.
        """
        self._force_retranslate.set()

    def snapshot(self) -> dict:
        return {
            "stats": dict(self.stats),
            "utterances": [u.as_dict() for u in self.utterances],
            "tts_records": self.tts_worker.records if self.tts_worker else {},
        }

    # -- change detection ---------------------------------------------------
    def _roi_changed(self, sig: np.ndarray, prev: np.ndarray) -> bool:
        """Whole-frame diff, except that once we know where the text sits, changes
        confined OUTSIDE that box must be 3x bigger to count — a blinking HUD icon
        or cursor in the dialogue panel would otherwise re-OCR on every blink."""
        mask = np.abs(sig - prev) > self.pixel_delta
        if self._text_roi is None:
            return float(mask.mean()) >= self.change_threshold
        h, w = sig.shape
        x0, y0, x1, y1 = self._text_roi
        xs, xe = max(0, int(x0 * w)), min(w, int(x1 * w) + 1)
        ys, ye = max(0, int(y0 * h)), min(h, int(y1 * h) + 1)
        inside = float(mask[ys:ye, xs:xe].mean()) if mask[ys:ye, xs:xe].size else 0.0
        outside_mask = mask.copy()
        outside_mask[ys:ye, xs:xe] = False
        outside = float(outside_mask.mean())
        return inside >= self.change_threshold or outside >= self.change_threshold * 3

    def _remember_text_roi(self, blocks: list[Block], crop: Image.Image) -> None:
        if not blocks:
            self._text_roi = None
            return
        cw, ch = max(1, crop.width), max(1, crop.height)
        x0 = min(b.box[0] for b in blocks)
        y0 = min(b.box[1] for b in blocks)
        x1 = max(b.box[2] for b in blocks)
        y1 = max(b.box[3] for b in blocks)
        pad_x, pad_y = 0.15 * cw, 0.15 * ch
        self._text_roi = (
            max(0.0, (x0 - pad_x) / cw), max(0.0, (y0 - pad_y) / ch),
            min(1.0, (x1 + pad_x) / cw), min(1.0, (y1 + pad_y) / ch),
        )

    # -- hook fast path (no screen capture, no OCR) --------------------------
    def _process_hook_line(self, line: HookLine, crect) -> None:
        text = line.text.strip()
        if not text or text == self._last_hook_key:
            return
        if any(rx.search(text) for rx in self.ignore_patterns):
            self.stats["ignored_lines"] += 1
            return
        self._last_hook_key = text
        t0 = time.perf_counter()
        zh = self.mt.translate(text)
        t_mt = (time.perf_counter() - t0) * 1000
        d = self.dialogue_region["rect"]
        box = (
            round(d["x"] * crect.w), round(d["y"] * crect.h),
            round((d["x"] + d["w"]) * crect.w) - 12, round((d["y"] + d["h"]) * crect.h) - 12,
        )
        zh_text = zh
        item = RenderItem(
            box=box,
            text=zh_text,
            plate=(16, 16, 20),
            font_px=int(self.style["max_font_px"]),
            color=self.style["text_color"],
            pad=self.style["padding_px"],
        )
        self.ui_queue.put(("render", [item]))
        utt = Utterance(
            index=len(self.utterances) + 1,
            speaker=line.speaker,
            source=text,
            zh=zh_text,
            detected_at=t0,
            timings={"hook_poll": 0.0, "translate": t_mt, "layout": 0.0,
                     "overlay_submitted": (time.perf_counter() - t0) * 1000},
        )
        self.utterances.append(utt)
        if self.tts is not None and self.tts_worker is not None:
            choice = resolve_voice(self.game, line.speaker)
            utt.voice = {
                "voice_id": choice.voice_id,
                "kokoro_voice": choice.kokoro_voice,
                "voice_rule": choice.matched,
                "speed": choice.speed,
            }
            self.stats["tts_jobs"] += 1
            self.tts_worker.submit(utt, zh_text, choice)

    # -- worker -------------------------------------------------------------
    def _run(self, hwnd: int) -> None:
        prev_sig: np.ndarray | None = None
        pending_sig: np.ndarray | None = None
        pending_hits = 0
        pending_since = 0.0
        while not self._stop.is_set():
            t_poll = time.perf_counter()
            self.stats["polls"] += 1

            if self._force_retranslate.is_set():
                self._force_retranslate.clear()
                prev_sig = None
                pending_sig = None
                pending_hits = 0
                self._last_key = None
                self._last_hook_key = None

            try:
                crect = client_rect(hwnd)
            except RuntimeError:
                # game minimised / hidden: withdraw the overlay once and idle
                if not self._minimized:
                    self._minimized = True
                    self.ui_queue.put(("geometry_min", True))
                self._stop.wait(self.poll_ms / 1000)
                continue
            if self._minimized:
                self._minimized = False
                self.ui_queue.put(("geometry_min", False))
                prev_sig = None
                pending_sig = None
                pending_hits = 0
                self._last_key = None
                self._last_crect = None
            if self._track_geometry(crect):
                # client size changed: boxes/crops from before are stale
                prev_sig = None
                pending_sig = None
                pending_hits = 0
                self._last_key = None
                self._text_roi = None

            if self.hook is not None:
                hooked = self.hook.poll()
                if hooked:
                    self.stats["hook_lines"] = self.stats.get("hook_lines", 0) + len(hooked)
                    for line in hooked:
                        self._process_hook_line(line, crect)
                    self._stop.wait(self.poll_ms / 1000)
                    continue
                if self.hook_priority == "hook_only":
                    # hook-only games never fall back to OCR
                    self._stop.wait(self.poll_ms / 1000)
                    continue

            frame_img = grab(crect)
            d = self.dialogue_region["rect"]
            crop_rect = crect.sub(d["x"], d["y"], d["w"], d["h"])
            crop = frame_img.crop(
                (crop_rect.x - crect.x, crop_rect.y - crect.y,
                 crop_rect.x - crect.x + crop_rect.w, crop_rect.y - crect.y + crop_rect.h)
            )
            sig = frame_signature(crop)

            if prev_sig is None:
                # seed with "black" so the line already on screen when the user
                # opens the launcher is translated immediately (not only after
                # the next dialogue change)
                prev_sig = np.zeros_like(sig)

            if not self._roi_changed(sig, prev_sig):
                # unchanged frame: nothing to do (this is the 99 % fast path)
                self._stop.wait(self.poll_ms / 1000)
                continue

            # something changed; wait until the picture settles (fade-ins)
            self.stats["changed"] += 1
            if pending_sig is None:
                pending_sig = sig
                pending_hits = 1
                pending_since = t_poll
                self._stop.wait(self.poll_ms / 1000)
                continue
            stable = changed_fraction(sig, pending_sig, self.pixel_delta) < self.stable_threshold
            if not stable:
                pending_sig = sig
                pending_hits = 1
                pending_since = t_poll
                self._stop.wait(self.poll_ms / 1000)
                continue
            pending_hits += 1
            if pending_hits < self.stable_polls:
                self._stop.wait(self.poll_ms / 1000)
                continue

            detected_at = pending_since
            pending_sig = None
            pending_hits = 0
            prev_sig = sig
            self._process(hwnd, crect, crop_rect, crop, frame_img, detected_at)
            # leave time for the driver/UI to breathe
            self._stop.wait(self.poll_ms / 1000)

    def _process(self, hwnd, crect, crop_rect, crop, frame_img, detected_at: float) -> None:
        t = time.perf_counter()
        self.stats["ocr_runs"] += 1
        lines = self.ocr.read(crop)
        if self.exclude_rects:
            lines = filter_excluded(
                lines,
                self.exclude_rects,
                crop_rect.x - crect.x,
                crop_rect.y - crect.y,
                crect.w,
                crect.h,
            )
        if self.ignore_patterns:
            before = len(lines)
            lines = filter_ignored(lines, self.ignore_patterns)
            self.stats["ignored_lines"] += before - len(lines)
        t_ocr = (time.perf_counter() - t) * 1000

        if self.speaker_box is not None:
            speaker, body_lines = self._split_speaker_lines(lines, crop.width, crop.height)
            blocks = group_lines(body_lines)
        else:
            blocks = group_lines(lines)
            speaker = None
        body: list[Block] = []
        for b in blocks:
            if self.speaker_box is None and speaker is None and not body:
                spk = self._speaker_of(b)
                if spk:
                    speaker = spk
                    continue
            body.append(b)

        if not body:
            self._remember_text_roi([], crop)
            if self._last_key is not None:
                self._last_key = None
                self.ui_queue.put(("clear",))
            return
        self._remember_text_roi(body, crop)

        key = " ".join(b.text for b in body)
        if key == self._last_key:
            self.stats["same_text_skips"] += 1
            return
        self._last_key = key

        t = time.perf_counter()
        pairs: list[tuple[Block, str]] = [(b, self.mt.translate(b.text)) for b in body]
        t_mt = (time.perf_counter() - t) * 1000

        t = time.perf_counter()
        items: list[RenderItem] = []
        for b, zh in pairs:
            abs_box = (
                crop_rect.x - crect.x + b.box[0],
                crop_rect.y - crect.y + b.box[1],
                crop_rect.x - crect.x + b.box[2],
                crop_rect.y - crect.y + b.box[3],
            )
            px = fit_font_px(abs_box, len(zh), self.style["max_font_px"])
            items.append(
                RenderItem(
                    box=abs_box,
                    text=zh,
                    plate=plate_color(crop, b.box),
                    font_px=px,
                    color=self.style["text_color"],
                    pad=self.style["padding_px"],
                )
            )
        t_layout = (time.perf_counter() - t) * 1000
        self.ui_queue.put(("render", items))

        zh_text = " ".join(zh for _, zh in pairs)
        utt = Utterance(
            index=len(self.utterances) + 1,
            speaker=speaker,
            source=key,
            zh=zh_text,
            detected_at=detected_at,
            timings={
                "ocr": t_ocr,
                "translate": t_mt,
                "layout": t_layout,
                "overlay_submitted": (time.perf_counter() - detected_at) * 1000,
            },
        )
        self.utterances.append(utt)
        if self.tts is not None and self.tts_worker is not None:
            choice = resolve_voice(self.game, speaker)
            utt.voice = {
                "voice_id": choice.voice_id,
                "kokoro_voice": choice.kokoro_voice,
                "voice_rule": choice.matched,
                "speed": choice.speed,
            }
            self.stats["tts_jobs"] += 1
            self.tts_worker.submit(utt, zh_text, choice)
