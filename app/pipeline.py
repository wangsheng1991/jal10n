"""The realtime loop: capture -> OCR -> group -> translate -> render."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from .layout import Block, fit_font_px, group_lines, plate_color
from .ocr_engine import Line, OcrEngine
from .overlay import RenderItem
from .platform_win import Rect, client_rect, grab
from .translate import Translator


@dataclass
class Frame:
    blocks: list[Block]
    translations: list[tuple[Block, str]]
    items: list[RenderItem]
    timings: dict[str, float]
    speaker: str | None = None

    @property
    def total_ms(self) -> float:
        return self.timings.get("total", 0.0)

    def as_dict(self) -> dict:
        return {
            "speaker": self.speaker,
            "source": [b.text for b, _ in self.translations],
            "zh": [z for _, z in self.translations],
            "timings_ms": {k: round(v, 1) for k, v in self.timings.items()},
        }


class RealtimeTranslator:
    def __init__(
        self,
        game: dict,
        mt: Translator,
        gpu: bool = True,
        overlay_style: dict | None = None,
    ) -> None:
        self.game = game
        self.mt = mt
        self.ocr = OcrEngine(gpu=gpu)
        self.style = {
            "max_font_px": 26,
            "padding_px": 8,
            "text_color": "#f4f6fb",
            **(overlay_style or {}),
        }
        regions = {r["id"]: r for r in game["capture"]["regions"]}
        self.dialogue_region = next(r for r in regions.values() if r.get("kind", "dialogue") == "dialogue")
        speakers = game.get("speakers") or {}
        self.speaker_region = regions.get(speakers.get("region", ""))
        self.speaker_patterns = [re.compile(p) for p in speakers.get("patterns", [])]

    # -- speaker attribution -------------------------------------------------
    def _speaker_of(self, block: Block) -> str | None:
        text = block.text.strip()
        if len(text) > 40:
            return None
        for pat in self.speaker_patterns:
            m = pat.match(text)
            if m and m.groupdict().get("speaker"):
                return m.group("speaker")
        return None

    def step(self, hwnd: int) -> Frame:
        t_start = time.perf_counter()
        t = time.perf_counter()
        crect = client_rect(hwnd)
        frame_img = grab(crect)
        t_capture = (time.perf_counter() - t) * 1000

        d = self.dialogue_region["rect"]
        crop_rect = crect.sub(d["x"], d["y"], d["w"], d["h"])
        crop = frame_img.crop(
            (crop_rect.x - crect.x, crop_rect.y - crect.y,
             crop_rect.x - crect.x + crop_rect.w, crop_rect.y - crect.y + crop_rect.h)
        )

        t = time.perf_counter()
        lines: list[Line] = self.ocr.read(crop)
        t_ocr = (time.perf_counter() - t) * 1000

        blocks = group_lines(lines)
        speaker = None
        body: list[Block] = []
        for b in blocks:
            spk = self._speaker_of(b)
            if spk and speaker is None and not body:
                speaker = spk
                continue
            body.append(b)

        t = time.perf_counter()
        pairs: list[tuple[Block, str]] = []
        for b in body:
            zh, _ = self.mt.timed(b.text)
            pairs.append((b, zh))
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
        t_render_prep = (time.perf_counter() - t) * 1000

        total = (time.perf_counter() - t_start) * 1000
        return Frame(
            blocks=blocks,
            translations=pairs,
            items=items,
            speaker=speaker,
            timings={
                "capture": t_capture,
                "ocr": t_ocr,
                "translate": t_mt,
                "layout": t_render_prep,
                "total": total,
            },
        )
