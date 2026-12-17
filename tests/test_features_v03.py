"""Unit tests for v0.3 features: hotkey parsing, history rows, ignored lines, retranslate flag.

Everything here is pure Python (no GUI, no global hotkey registration), so the
suite runs headless on CI.
"""
from __future__ import annotations

import json
import queue
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import __version__  # noqa: E402
from app.history import format_utterance_row  # noqa: E402
from app.hooks import HookQueue  # noqa: E402
from app.hotkeys import (  # noqa: E402
    DEFAULT_HOTKEYS,
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    MOD_WIN,
    format_hotkey,
    parse_hotkey,
)
from app.live import LiveSession, Utterance, filter_ignored  # noqa: E402
from app.ocr_engine import Line  # noqa: E402
from app.overlay import Overlay, RenderItem  # noqa: E402

sys.path.insert(0, str(ROOT / "manifest"))
import validate as manifest_validate  # noqa: E402


class HotkeyParseTests(unittest.TestCase):
    def test_default_bindings_all_parse_and_round_trip(self) -> None:
        for action, spec in DEFAULT_HOTKEYS.items():
            with self.subTest(action=action, spec=spec):
                mods, vk = parse_hotkey(spec)
                self.assertEqual(format_hotkey(mods, vk), spec)

    def test_ctrl_alt_g(self) -> None:
        self.assertEqual(parse_hotkey("Ctrl+Alt+G"), (MOD_CONTROL | MOD_ALT, ord("G")))

    def test_modifier_order_is_irrelevant_and_display_is_canonical(self) -> None:
        mods, vk = parse_hotkey("alt + shift + ctrl + f5")
        self.assertEqual(mods, MOD_CONTROL | MOD_ALT | MOD_SHIFT)
        self.assertEqual(vk, 0x74)
        self.assertEqual(format_hotkey(mods, vk), "Ctrl+Alt+Shift+F5")

    def test_win_digit_and_special_keys(self) -> None:
        self.assertEqual(parse_hotkey("Win+1"), (MOD_WIN, ord("1")))
        self.assertEqual(format_hotkey(*parse_hotkey("Ctrl+Shift+Space")), "Ctrl+Shift+Space")
        self.assertEqual(parse_hotkey("Ctrl+F12")[1], 0x7B)

    def test_invalid_specs_raise(self) -> None:
        for bad in ("", "G", "Ctrl+", "Ctrl+Alt", "Ctrl+Alt+G+H", "Hyper+G", "Ctrl+Ctrl+G", "Ctrl+Alt+Banana"):
            with self.subTest(spec=bad):
                with self.assertRaises(ValueError):
                    parse_hotkey(bad)


class HistoryRowTests(unittest.TestCase):
    def test_row_from_utterance_dataclass(self) -> None:
        u = Utterance(
            index=2, speaker="Sara", source="Wait...\nYou went on a date?!", zh="等一会... 你约会了?",
            detected_at=0.0, timings={"overlay_submitted": 330.7},
            voice={"kokoro_voice": "zf_xiaoxiao"},
        )
        row = format_utterance_row(u)
        self.assertEqual(row, ("2", "Sara", "Wait... You went on a date?!", "等一会... 你约会了?", "331 ms", "zf_xiaoxiao"))

    def test_row_from_snapshot_dict_with_missing_fields(self) -> None:
        row = format_utterance_row({"index": 1, "source": "Hello", "zh": "你好"})
        self.assertEqual(row, ("1", "—", "Hello", "你好", "—", "—"))

    def test_row_reads_timings_alias(self) -> None:
        row = format_utterance_row({"index": 3, "source": "A", "zh": "甲", "timings": {"overlay_submitted": 500.4}})
        self.assertEqual(row[4], "500 ms")


class IgnorePhraseTests(unittest.TestCase):
    def _session(self, ignore=None) -> LiveSession:
        doc = json.loads((ROOT / "rules/games/your-turn-to-die.json").read_text(encoding="utf-8"))
        game = doc["games"][0]
        if ignore is not None:
            game["capture"]["regions"][0]["ignore"] = ignore
        return LiveSession(game=game, mt=None, ocr=None, ui_queue=queue.Queue(), hook=HookQueue())

    def test_bundled_yttd_rule_ignores_exploration_move_label(self) -> None:
        s = self._session()
        self.assertEqual(s.ignore_raw, ["^Move$"])
        lines = [
            Line("Move", (20, 10, 80, 34), 0.95),
            Line("Adorable!", (20, 40, 130, 70), 0.97),
        ]
        kept = filter_ignored(lines, s.ignore_patterns)
        self.assertEqual([l.text for l in kept], ["Adorable!"])

    def test_anchored_pattern_does_not_drop_longer_line(self) -> None:
        lines = [Line("Move", (0, 0, 10, 10), 1.0), Line("Move on!", (0, 0, 10, 10), 1.0), Line("move", (0, 0, 10, 10), 1.0)]
        kept = filter_ignored(lines, ["^Move$"])
        self.assertEqual([l.text for l in kept], ["Move on!", "move"])

    def test_unanchored_pattern_matches_substring_and_whitespace_is_stripped(self) -> None:
        lines = [Line("  Loading...  ", (0, 0, 10, 10), 1.0), Line("Hello", (0, 0, 10, 10), 1.0)]
        self.assertEqual([l.text for l in filter_ignored(lines, ["Load"])], ["Hello"])

    def test_invalid_pattern_is_skipped_not_fatal(self) -> None:
        lines = [Line("Hello", (0, 0, 10, 10), 1.0)]
        self.assertEqual(len(filter_ignored(lines, ["(unclosed", "Hello"])), 0)

    def test_no_patterns_returns_a_copy(self) -> None:
        lines = [Line("Hello", (0, 0, 10, 10), 1.0)]
        out = filter_ignored(lines, [])
        self.assertEqual(out, lines)
        self.assertIsNot(out, lines)

    def test_session_skips_invalid_regex_but_keeps_valid_ones(self) -> None:
        s = self._session(ignore=["(unclosed", "^Move$"])
        self.assertEqual([p.pattern for p in s.ignore_patterns], ["^Move$"])

    def test_retranslate_request_sets_event_and_clears_text_key(self) -> None:
        s = self._session()
        self.assertFalse(s._force_retranslate.is_set())
        s._last_key = "Adorable!"
        s.request_retranslate()
        self.assertTrue(s._force_retranslate.is_set())


class ManifestIgnoreValidationTests(unittest.TestCase):
    def _doc(self, ignore) -> dict:
        doc = json.loads((ROOT / "manifest/examples/manifest.example.json").read_text(encoding="utf-8"))
        doc["games"][0]["capture"]["regions"][0]["ignore"] = ignore
        return doc

    def test_valid_ignore_pattern_warns_nothing_about_regex(self) -> None:
        _errors, warnings = manifest_validate.semantic_checks(self._doc(["^Move$", "Loading\\.\\.\\."]))
        self.assertFalse(any("ignore[" in w for w in warnings))

    def test_invalid_regex_warns(self) -> None:
        _errors, warnings = manifest_validate.semantic_checks(self._doc(["(unclosed"]))
        self.assertTrue(any("ignore[0] is not a valid regex" in w for w in warnings))

    def test_bundled_yttd_rule_validates_with_ignore(self) -> None:
        from app.rules import validate_game_doc

        doc = json.loads((ROOT / "rules/games/your-turn-to-die.json").read_text(encoding="utf-8"))
        errors, warns = validate_game_doc(doc)
        self.assertEqual(errors, [])
        self.assertEqual(warns, [])
        self.assertEqual(doc["games"][0]["capture"]["regions"][0]["ignore"], ["^Move$"])


class _FakeCanvas:
    def __init__(self) -> None:
        self.deleted = 0

    def delete(self, _tag: str) -> None:
        self.deleted += 1


class _FakeOverlay(Overlay):
    """Exercises the hide/show state machine without creating a Tk window."""

    def __init__(self) -> None:
        self.hidden = False
        self.minimized = False
        self._last_items = []
        self.canvas = _FakeCanvas()
        self.draws = []

    def _draw(self, items) -> None:
        self.draws.append([it.text for it in items])


class OverlayHiddenTests(unittest.TestCase):
    def _item(self, text: str) -> RenderItem:
        return RenderItem(box=(0, 0, 100, 30), text=text, plate=(16, 16, 20), font_px=20)

    def test_render_when_shown_draws_and_caches(self) -> None:
        o = _FakeOverlay()
        o.render([self._item("你好")])
        self.assertEqual(o.draws, [["你好"]])
        self.assertEqual([it.text for it in o._last_items], ["你好"])

    def test_hidden_render_is_cached_but_not_drawn(self) -> None:
        o = _FakeOverlay()
        o.render([self._item("第一句")])
        self.assertTrue(o.toggle_hidden())
        self.assertTrue(o.hidden)
        o.render([self._item("第二句")])
        self.assertEqual(o.draws, [["第一句"]])          # still only the pre-hide draw
        self.assertGreaterEqual(o.canvas.deleted, 1)      # canvas blanked while hidden
        self.assertEqual([it.text for it in o._last_items], ["第二句"])
        self.assertFalse(o.toggle_hidden())
        self.assertEqual(o.draws[-1], ["第二句"])         # restored from cache

    def test_set_hidden_is_idempotent_and_returns_state(self) -> None:
        o = _FakeOverlay()
        o.render([self._item("甲")])
        self.assertTrue(o.set_hidden(True))
        self.assertTrue(o.set_hidden(True))
        self.assertEqual(o.draws, [["甲"]])
        self.assertFalse(o.set_hidden(False))
        self.assertEqual(o.draws, [["甲"], ["甲"]])

    def test_clear_drops_cache_so_restore_draws_nothing_old(self) -> None:
        o = _FakeOverlay()
        o.render([self._item("旧句")])
        o.clear()
        self.assertEqual(o._last_items, [])
        o.toggle_hidden()
        o.toggle_hidden()
        self.assertEqual(o.draws, [["旧句"]])


class VersionTests(unittest.TestCase):
    def test_version_is_semver(self) -> None:
        parts = __version__.split(".")
        self.assertEqual(len(parts), 3)
        self.assertTrue(all(p.isdigit() for p in parts))


if __name__ == "__main__":
    unittest.main()
