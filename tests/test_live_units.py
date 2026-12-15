"""Unit tests for change detection and the audio sink (no models, no device)."""
from __future__ import annotations

import sys
import time
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.audio import AudioPlayer, resample_linear  # noqa: E402
from app.live import changed_fraction, filter_excluded, frame_signature  # noqa: E402
from app.ocr_engine import Line  # noqa: E402


def _font():
    try:
        return ImageFont.truetype("segoeui.ttf", 23)
    except OSError:
        return ImageFont.load_default()


def panel(lines: list[str] | None = None) -> Image.Image:
    img = Image.new("RGB", (1280, 223), (28, 28, 34))
    d = ImageDraw.Draw(img)
    font = _font()
    y = 84
    for line in lines or []:
        d.text((34, y), line, font=font, fill=(232, 236, 244))
        y += 44
    return img


LINE_A = ["The reactor is already unstable. If we cut the coolant",
          "lines now, the whole district goes dark before dawn."]
LINE_B = ["The override key is in the east tower. Take the service",
          "lift and do not let the sentries see you on the stairs."]


class ChangeDetectionTests(unittest.TestCase):
    def test_identical_frames_have_zero_change(self) -> None:
        a = frame_signature(panel(LINE_A))
        b = frame_signature(panel(LINE_A))
        self.assertEqual(changed_fraction(a, b), 0.0)

    def test_new_dialogue_line_crosses_threshold(self) -> None:
        a = frame_signature(panel(LINE_A))
        b = frame_signature(panel(LINE_B))
        self.assertGreater(changed_fraction(a, b), 0.01)

    def test_blank_to_text_crosses_threshold(self) -> None:
        a = frame_signature(panel([]))
        b = frame_signature(panel(LINE_B))
        self.assertGreater(changed_fraction(a, b), 0.01)

    def test_subtle_noise_does_not_trigger(self) -> None:
        img = panel(LINE_A)
        arr = np.asarray(img, dtype=np.int16).copy()
        arr[::7, ::5, :] = np.clip(arr[::7, ::5, :] + 3, 0, 255)
        noisy = Image.fromarray(arr.astype(np.uint8))
        a = frame_signature(img)
        b = frame_signature(noisy)
        self.assertLess(changed_fraction(a, b), 0.01)


class ExcludeZoneTests(unittest.TestCase):
    """Region `exclude` dead zones (e.g. a HUD button drawn inside the dialogue box)."""

    def setUp(self) -> None:
        # client 816x624; crop starts at client (6, 452) like the YTTD rule
        self.cw, self.ch = 816, 624
        self.ox, self.oy = 6, 452
        self.lines = [
            Line(text="Whoa,", box=(15, 15, 96, 43), score=0.97),      # client y 467..495 -> body
            Line(text="Data", box=(140, 144, 185, 162), score=0.97),   # client (146..191, 596..614) -> button
            Line(text="L", box=(68, 87, 103, 112), score=0.65),        # client (74..109, 539..564) -> button icon
        ]
        self.data_button = {"x": 0.010, "y": 0.836, "w": 0.240, "h": 0.160}

    def test_lines_inside_dead_zone_are_dropped(self) -> None:
        kept = filter_excluded(self.lines, [self.data_button], self.ox, self.oy, self.cw, self.ch)
        self.assertEqual([l.text for l in kept], ["Whoa,"])

    def test_no_exclude_keeps_everything(self) -> None:
        kept = filter_excluded(self.lines, [], self.ox, self.oy, self.cw, self.ch)
        self.assertEqual(len(kept), 3)

    def test_second_dialogue_line_just_above_button_is_kept(self) -> None:
        line2 = Line(text="gone completely dark...", box=(245, 49, 495, 81), score=0.97)  # client y 501..533
        kept = filter_excluded([line2, *self.lines], [self.data_button], self.ox, self.oy, self.cw, self.ch)
        self.assertEqual([l.text for l in kept], ["gone completely dark...", "Whoa,"])


class ResampleTests(unittest.TestCase):
    def test_same_rate_is_identity(self) -> None:
        x = np.arange(10, dtype=np.float32)
        self.assertIs(resample_linear(x, 24000, 24000), x)

    def test_upsample_preserves_duration(self) -> None:
        x = np.sin(np.linspace(0, 10, 2400)).astype(np.float32)
        y = resample_linear(x, 24000, 48000)
        self.assertEqual(len(y), 4800)
        self.assertAlmostEqual(float(np.abs(y).max()), 1.0, places=2)


class NullPlayerTests(unittest.TestCase):
    def test_null_sink_counts_chunks_and_first_latency(self) -> None:
        player = AudioPlayer(initial_rate=24000, enabled=False)
        audio = np.zeros(2400, dtype=np.float32)
        player.submit(audio, 24000, label="a")
        player.submit(audio, 24000, label="b")
        player.close(wait=True)
        self.assertEqual(player.stats.submitted, 2)
        self.assertEqual(player.stats.played, 2)
        self.assertIsNotNone(player.stats.first_chunk_latency_ms)
        self.assertAlmostEqual(player.stats.audio_seconds, 0.2, places=3)
        self.assertEqual([c["label"] for c in player.stats.chunks], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
