"""Tests for the hook sources and the ROI-aware change gate."""
from __future__ import annotations

import json
import queue
import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.hooks import ClipboardHook, HookQueue  # noqa: E402
from app.live import LiveSession, frame_signature  # noqa: E402
from app.layout import Block  # noqa: E402
from app.ocr_engine import Line  # noqa: E402

GAME = json.loads((ROOT / "manifest/examples/manifest.example.json").read_text(encoding="utf-8"))["games"][0]


class ClipboardHookTests(unittest.TestCase):
    def test_new_text_emits_once_and_duplicates_are_ignored(self) -> None:
        values = iter(["Hello there", "Hello there", None, "Second line", "Second line"])
        hook = ClipboardHook(reader=lambda: next(values))
        self.assertEqual([h.text for h in hook.poll()], ["Hello there"])
        self.assertEqual(hook.poll(), [])
        self.assertEqual(hook.poll(), [])
        self.assertEqual([h.text for h in hook.poll()], ["Second line"])
        self.assertEqual(hook.poll(), [])

    def test_blank_clipboard_is_ignored(self) -> None:
        hook = ClipboardHook(reader=lambda: "   ")
        self.assertEqual(hook.poll(), [])


class HookQueueTests(unittest.TestCase):
    def test_push_then_poll_drains_in_order(self) -> None:
        q = HookQueue()
        q.push("one", "Alice")
        q.push("two")
        got = q.poll()
        self.assertEqual([(g.text, g.speaker) for g in got], [("one", "Alice"), ("two", None)])
        self.assertEqual(q.poll(), [])


def _crop(text_at: tuple[int, int] | None = None, marquee_at: tuple[int, int] | None = None) -> Image.Image:
    img = Image.new("RGB", (1280, 223), (28, 28, 34))
    d = ImageDraw.Draw(img)
    if text_at:
        d.rectangle([text_at[0], text_at[1], text_at[0] + 400, text_at[1] + 60], fill=(235, 238, 245))
    if marquee_at:
        d.rectangle([marquee_at[0], marquee_at[1], marquee_at[0] + 30, marquee_at[1] + 30], fill=(255, 200, 0))
    return img


class RoiGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.session = LiveSession(GAME, mt=None, ocr=None, ui_queue=queue.Queue())

    def _set_roi_from_blocks(self, crop: Image.Image, box: tuple[int, int, int, int]) -> None:
        line = Line(text="hello", box=box, score=0.99)
        self.session._remember_text_roi([Block(text="hello", box=box, lines=[line])], crop)

    def test_change_inside_text_box_triggers(self) -> None:
        a = _crop(text_at=(100, 80))
        b = _crop(text_at=(100, 80), marquee_at=(500, 80))  # more text appears nearby
        self._set_roi_from_blocks(a, (100, 80, 500, 140))
        self.assertTrue(self.session._roi_changed(frame_signature(b), frame_signature(a)))

    def test_small_blink_far_outside_text_box_is_ignored(self) -> None:
        a = _crop(text_at=(100, 20))
        b = _crop(text_at=(100, 20), marquee_at=(1240, 190))  # HUD icon blinking in the corner
        self._set_roi_from_blocks(a, (100, 20, 500, 80))
        self.assertFalse(self.session._roi_changed(frame_signature(b), frame_signature(a)))

    def test_large_change_outside_text_box_triggers(self) -> None:
        a = _crop(text_at=(100, 20))
        b = _crop(text_at=(100, 20), marquee_at=(600, 120))
        # make the outside change large enough (>3x threshold)
        d = ImageDraw.Draw(b)
        d.rectangle([600, 120, 1200, 210], fill=(240, 240, 240))
        self._set_roi_from_blocks(a, (100, 20, 500, 80))
        self.assertTrue(self.session._roi_changed(frame_signature(b), frame_signature(a)))

    def test_without_known_roi_small_corner_blink_is_below_threshold(self) -> None:
        a = _crop(text_at=(100, 20))
        b = _crop(text_at=(100, 20), marquee_at=(1240, 190))  # 30x30 px = 0.3 % of the crop
        self.session._text_roi = None
        self.assertFalse(self.session._roi_changed(frame_signature(b), frame_signature(a)))

    def test_without_known_roi_large_change_triggers(self) -> None:
        a = _crop(text_at=(100, 20))
        b = _crop(text_at=(100, 20))
        ImageDraw.Draw(b).rectangle([700, 100, 1200, 210], fill=(240, 240, 240))
        self.session._text_roi = None
        self.assertTrue(self.session._roi_changed(frame_signature(b), frame_signature(a)))


if __name__ == "__main__":
    unittest.main()
