"""Unit tests for v0.4 features: config, hotkey settings validation, rule sync,
overlay window-follow state machine, model preflight and transcript export.

Pure Python / fake Tk objects, so the suite runs headless on CI.
"""
from __future__ import annotations

import copy
import json
import queue
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import (  # noqa: E402
    default_config,
    load_config,
    merged_overlay_style,
    sanitize_config,
    save_config,
)
from app.history import format_transcript  # noqa: E402
from app.hooks import HookQueue  # noqa: E402
from app.hotkeys import DEFAULT_HOTKEYS  # noqa: E402
from app.live import LiveSession  # noqa: E402
from app.overlay import Overlay, RenderItem  # noqa: E402
from app.platform_win import Rect  # noqa: E402
from app.preflight import ModelStatus, check_models, kokoro_missing  # noqa: E402
from app.rules_sync import API_URL, RAW_BASE, SyncError, sync_rules  # noqa: E402
from app.settings import validate_entries  # noqa: E402


class TempHomeCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()


class ConfigTests(TempHomeCase):
    def test_missing_config_returns_defaults_without_warnings(self) -> None:
        cfg, warns = load_config(self.home)
        self.assertEqual(cfg, default_config())
        self.assertEqual(warns, [])
        self.assertEqual(cfg["hotkeys"], DEFAULT_HOTKEYS)
        self.assertEqual(cfg["overlay"], {})

    def test_save_and_load_roundtrip(self) -> None:
        cfg = default_config()
        cfg["hotkeys"]["toggle"] = "ctrl + shift + f9"  # normalised on save
        cfg["overlay"] = {"max_font_px": 30, "padding_px": 4}
        path = save_config(cfg, self.home)
        self.assertTrue(path.exists())
        loaded, warns = load_config(self.home)
        self.assertEqual(warns, [])
        self.assertEqual(loaded["hotkeys"]["toggle"], "Ctrl+Shift+F9")
        self.assertEqual(loaded["hotkeys"]["history"], "Ctrl+Alt+H")
        self.assertEqual(loaded["overlay"], {"max_font_px": 30, "padding_px": 4})

    def test_invalid_hotkey_falls_back_to_default_with_warning(self) -> None:
        cfg, warns = sanitize_config({"hotkeys": {"toggle": "G", "overlay": "Ctrl+Alt+O"}})
        self.assertEqual(cfg["hotkeys"]["toggle"], "Ctrl+Alt+G")
        self.assertEqual(cfg["hotkeys"]["overlay"], "Ctrl+Alt+O")
        self.assertTrue(any("toggle" in w for w in warns))

    def test_duplicate_binding_keeps_first_and_restores_default_for_second(self) -> None:
        cfg, warns = sanitize_config({"hotkeys": {"toggle": "Ctrl+Alt+X", "overlay": "Ctrl+Alt+X"}})
        self.assertEqual(cfg["hotkeys"]["toggle"], "Ctrl+Alt+X")
        self.assertEqual(cfg["hotkeys"]["overlay"], DEFAULT_HOTKEYS["overlay"])
        self.assertTrue(any("重复" in w for w in warns))
        # every action stays distinct
        self.assertEqual(len({v.lower() for v in cfg["hotkeys"].values()}), 4)

    def test_overlay_values_are_clamped_and_bad_types_ignored(self) -> None:
        cfg, warns = sanitize_config({"overlay": {"max_font_px": 999, "padding_px": -5, "text_color": "#fff"}})
        self.assertEqual(cfg["overlay"], {"max_font_px": 72, "padding_px": 0})
        self.assertEqual(cfg["overlay"].get("text_color"), None)
        self.assertEqual(warns, [])

        cfg2, warns2 = sanitize_config({"overlay": {"max_font_px": "big"}})
        self.assertEqual(cfg2["overlay"], {})
        self.assertTrue(any("max_font_px" in w for w in warns2))

    def test_corrupt_json_falls_back_to_defaults(self) -> None:
        (self.home / "config.json").write_text("{not json", encoding="utf-8")
        cfg, warns = load_config(self.home)
        self.assertEqual(cfg, default_config())
        self.assertTrue(warns)

    def test_non_object_root_is_reported(self) -> None:
        cfg, warns = sanitize_config([1, 2, 3])
        self.assertEqual(cfg, default_config())
        self.assertTrue(warns)

    def test_merged_overlay_style_only_overrides_explicit_user_keys(self) -> None:
        game = {"max_font_px": 24, "padding_px": 6, "text_color": "#f4f6fb"}
        self.assertEqual(merged_overlay_style(game, {"overlay": {}}), game)
        merged = merged_overlay_style(game, {"overlay": {"max_font_px": 30}})
        self.assertEqual(merged["max_font_px"], 30)
        self.assertEqual(merged["padding_px"], 6)
        self.assertEqual(merged["text_color"], "#f4f6fb")


class SettingsValidationTests(unittest.TestCase):
    def test_valid_entries_are_normalised(self) -> None:
        clean, errors = validate_entries(
            {"toggle": "alt + ctrl + t", "overlay": "Ctrl+Alt+O", "history": "Ctrl+Alt+H", "retranslate": " ctrl+alt+r "}
        )
        self.assertEqual(errors, [])
        self.assertEqual(clean["toggle"], "Ctrl+Alt+T")
        self.assertEqual(clean["retranslate"], "Ctrl+Alt+R")

    def test_all_errors_are_reported_at_once(self) -> None:
        clean, errors = validate_entries(
            {"toggle": "G", "overlay": "Ctrl+Alt+O", "history": "Ctrl+Alt+O", "retranslate": "Ctrl+Alt+Shift+Shift"}
        )
        self.assertIsNone(clean)
        self.assertEqual(len(errors), 3)

    def test_empty_entry_is_invalid(self) -> None:
        values = dict(DEFAULT_HOTKEYS)
        values["history"] = ""
        clean, errors = validate_entries(values)
        self.assertIsNone(clean)
        self.assertEqual(len(errors), 1)


class FakeFetch:
    """URL -> bytes table with call counting."""

    def __init__(self, table: dict[str, bytes]) -> None:
        self.table = table
        self.calls: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.calls.append(url)
        if url not in self.table:
            raise OSError(f"404 {url}")
        return self.table[url]


class RulesSyncTests(TempHomeCase):
    def _doc(self) -> dict:
        doc = json.loads((ROOT / "rules/games/learn-to-code-rpg.json").read_text(encoding="utf-8"))
        return doc["games"][0]

    def _table(self) -> tuple[dict[str, bytes], dict]:
        g = self._doc()
        api = API_URL
        raw = RAW_BASE
        listing = [
            {"name": "learn-to-code-rpg.json", "type": "file", "download_url": raw + "learn-to-code-rpg.json"},
            {"name": "README.md", "type": "file", "download_url": raw + "README.md"},
        ]
        doc = {"$schema": "../schema/v1.json", "schema_version": 1, "games": [g]}
        return {api: json.dumps(listing).encode(), raw + "learn-to-code-rpg.json": json.dumps(doc).encode()}, g

    def test_sync_writes_valid_rule_and_is_idempotent(self) -> None:
        table, _g = self._table()
        fetch = FakeFetch(table)
        res1 = sync_rules(home=self.home, fetch=fetch)
        self.assertEqual(res1.added, ["custom:learn-to-code-rpg"])
        self.assertEqual(res1.skipped, [])
        self.assertEqual(len(res1.saved), 1)
        target = self.home / "rules" / "learn-to-code-rpg.json"
        self.assertTrue(target.exists())
        saved = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(saved["games"][0]["id"], "custom:learn-to-code-rpg")

        second_fetch = FakeFetch(table)
        res2 = sync_rules(home=self.home, fetch=second_fetch)
        self.assertEqual(res2.unchanged, ["custom:learn-to-code-rpg"])
        self.assertEqual(res2.added, [])
        self.assertEqual(res2.updated, [])
        self.assertEqual(len(second_fetch.calls), 2)

    def test_sync_detects_updates(self) -> None:
        table, g = self._table()
        sync_rules(home=self.home, fetch=FakeFetch(table))
        g2 = copy.deepcopy(g)
        g2["title"] = g["title"] + " (updated)"
        raw = next(u for u in table if u.endswith(".json") and "raw.githubusercontent" in u)
        table[raw] = json.dumps({"$schema": "../schema/v1.json", "schema_version": 1, "games": [g2]}).encode()
        res = sync_rules(home=self.home, fetch=FakeFetch(table))
        self.assertEqual(res.updated, ["custom:learn-to-code-rpg"])
        self.assertEqual(res.added, [])

    def test_dry_run_reports_but_writes_nothing(self) -> None:
        table, _g = self._table()
        res = sync_rules(home=self.home, fetch=FakeFetch(table), dry_run=True)
        self.assertEqual(res.added, ["custom:learn-to-code-rpg"])
        self.assertEqual(res.saved, [])
        self.assertFalse((self.home / "rules").exists())

    def test_invalid_payloads_are_skipped(self) -> None:
        api = API_URL
        raw = RAW_BASE
        listing = [
            {"name": "bad-json.json", "type": "file", "download_url": raw + "bad-json.json"},
            {"name": "two-games.json", "type": "file", "download_url": raw + "two-games.json"},
            {"name": "bad-id.json", "type": "file", "download_url": raw + "bad-id.json"},
            {"name": "schema.json", "type": "file", "download_url": raw + "schema.json"},
            {"name": "missing.json", "type": "file", "download_url": raw + "missing.json"},
        ]
        g = self._doc()
        g_bad_id = copy.deepcopy(g)
        g_bad_id["id"] = "Not A Valid Id"
        g_schema = copy.deepcopy(g)
        del g_schema["capture"]["regions"]
        table = {
            api: json.dumps(listing).encode(),
            raw + "bad-json.json": b"{oops",
            raw + "two-games.json": json.dumps({"games": [g, g]}).encode(),
            raw + "bad-id.json": json.dumps({"games": [g_bad_id]}).encode(),
            raw + "schema.json": json.dumps({"games": [g_schema]}).encode(),
        }
        res = sync_rules(home=self.home, fetch=FakeFetch(table))
        self.assertEqual(res.added, [])
        self.assertEqual(len(res.skipped), 5)
        names = {n for n, _ in res.skipped}
        self.assertEqual(names, {"bad-json.json", "two-games.json", "bad-id.json", "schema.json", "missing.json"})

    def test_listing_failure_raises_sync_error(self) -> None:
        with self.assertRaises(SyncError):
            sync_rules(home=self.home, fetch=FakeFetch({}))

    def test_empty_or_non_list_listing_raises(self) -> None:
        api = API_URL
        for body in (b"[]", b'{"message":"rate limit"}', b"not json"):
            with self.subTest(body=body[:20]):
                with self.assertRaises(SyncError):
                    sync_rules(home=self.home, fetch=FakeFetch({api: body}))


class PreflightTests(TempHomeCase):
    def test_kokoro_missing_lists_small_or_absent_files(self) -> None:
        dest = self.home / "kokoro"
        dest.mkdir()
        (dest / "kokoro-v1.0.onnx").write_bytes(b"tiny")
        self.assertEqual(sorted(kokoro_missing(dest)), ["kokoro-v1.0.onnx", "voices-v1.0.bin"])

    def test_check_models_ready_with_injected_argos(self) -> None:
        dest = self.home / "kokoro"
        dest.mkdir()
        (dest / "kokoro-v1.0.onnx").write_bytes(b"x" * 10)
        (dest / "voices-v1.0.bin").write_bytes(b"x" * 10)
        with mock.patch("app.preflight.KOKORO_FILES", {"kokoro-v1.0.onnx": 5, "voices-v1.0.bin": 5}):
            st = check_models(kokoro_dir=dest, argos_check=lambda: (True, "en->zh 已安装"))
        self.assertTrue(st.ready)
        self.assertEqual(st.missing_lines(), [])
        self.assertTrue(st.as_dict()["ready"])

    def test_check_models_missing_reports_both(self) -> None:
        st = check_models(
            kokoro_dir=self.home / "nope",
            argos_check=lambda: (False, "en->zh 语言包未安装"),
        )
        self.assertFalse(st.ready)
        self.assertEqual(len(st.missing_lines()), 2)
        self.assertFalse(st.kokoro_ok)
        self.assertFalse(st.argos_ok)

    def test_argos_check_exception_is_surfaced_not_raised(self) -> None:
        def boom():
            raise RuntimeError("broken env")

        st = check_models(kokoro_dir=self.home / "nope", argos_check=boom)
        self.assertFalse(st.argos_ok)
        self.assertIn("broken env", st.argos_detail)

    def test_model_status_ready_property(self) -> None:
        self.assertTrue(ModelStatus(kokoro_ok=True, kokoro_dir="d", argos_ok=True, argos_detail="ok").ready)
        self.assertFalse(ModelStatus(kokoro_ok=True, kokoro_dir="d", argos_ok=False, argos_detail="missing").ready)


class _FakeCanvas:
    def __init__(self) -> None:
        self.deleted = 0
        self.size = None

    def delete(self, _tag: str) -> None:
        self.deleted += 1

    def configure(self, **kw) -> None:
        self.size = (kw.get("width"), kw.get("height"))


class _FakeTop:
    def __init__(self) -> None:
        self.geometries: list[str] = []
        self.withdrawn = 0
        self.deiconified = 0
        self.topmost = []
        self.override = []

    def geometry(self, g: str) -> None:
        self.geometries.append(g)

    def withdraw(self) -> None:
        self.withdrawn += 1

    def deiconify(self) -> None:
        self.deiconified += 1

    def overrideredirect(self, value) -> None:
        self.override.append(value)

    def attributes(self, *args) -> None:
        self.topmost.append(args)

    def update_idletasks(self) -> None:
        pass


class _FakeOverlayGeometry(Overlay):
    """Exercises follow-the-window bookkeeping without a real Tk window."""

    def __init__(self, rect: Rect) -> None:
        self.rect = rect
        self.origin = (rect.x, rect.y)
        self.hidden = False
        self.minimized = False
        self._last_items = [RenderItem(box=(0, 0, 50, 20), text="中文", plate=(1, 1, 1), font_px=16)]
        self.canvas = _FakeCanvas()
        self.top = _FakeTop()
        self.draws: list[list[str]] = []
        self.click_through_calls = 0

    def _draw(self, items) -> None:
        self.draws.append([it.text for it in items])

    def _click_through(self) -> None:
        self.click_through_calls += 1


class OverlayGeometryTests(unittest.TestCase):
    def test_same_rect_is_a_noop(self) -> None:
        rect = Rect(100, 100, 800, 600)
        o = _FakeOverlayGeometry(rect)
        o.set_rect(rect)
        self.assertEqual(o.top.geometries, [])
        self.assertEqual(o.draws, [])

    def test_move_repositions_and_redraws_cached_items(self) -> None:
        o = _FakeOverlayGeometry(Rect(100, 100, 800, 600))
        o.set_rect(Rect(160, 180, 800, 600))
        self.assertEqual(o.top.geometries[-1], "800x600+160+180")
        self.assertEqual(o.origin, (160, 180))
        self.assertEqual(o.draws, [["中文"]])
        self.assertEqual(o.canvas.deleted, 0)

    def test_resize_updates_canvas_and_clears_stale_boxes(self) -> None:
        o = _FakeOverlayGeometry(Rect(100, 100, 800, 600))
        o.set_rect(Rect(100, 100, 1280, 720))
        self.assertEqual(o.top.geometries[-1], "1280x720+100+100")
        self.assertEqual(o.canvas.size, (1280, 720))
        self.assertEqual(o.draws, [])
        self.assertGreaterEqual(o.canvas.deleted, 1)

    def test_minimize_withdraws_remembers_rect_and_restore_reapplies(self) -> None:
        o = _FakeOverlayGeometry(Rect(100, 100, 800, 600))
        o.set_minimized(True)
        self.assertEqual(o.top.withdrawn, 1)
        self.assertTrue(o.minimized)
        # geometry changes while minimized are recorded but not applied
        o.set_rect(Rect(300, 250, 800, 600))
        self.assertEqual(o.top.geometries, [])
        o.set_minimized(False)
        self.assertEqual(o.top.deiconified, 1)
        self.assertEqual(o.top.geometries[-1], "800x600+300+250")
        self.assertEqual(o.draws, [["中文"]])
        self.assertGreaterEqual(o.click_through_calls, 1)
        self.assertFalse(o.minimized)

    def test_restore_when_user_hid_overlay_stays_blank(self) -> None:
        o = _FakeOverlayGeometry(Rect(100, 100, 800, 600))
        o.set_hidden(True)
        o.set_minimized(True)
        o.set_minimized(False)
        self.assertEqual(o.draws, [])
        o.set_hidden(False)
        self.assertEqual(o.draws, [["中文"]])

    def test_render_is_cached_while_minimized(self) -> None:
        o = _FakeOverlayGeometry(Rect(100, 100, 800, 600))
        o.set_minimized(True)
        new_item = RenderItem(box=(0, 0, 50, 20), text="新句", plate=(1, 1, 1), font_px=16)
        o.render([new_item])
        self.assertEqual(o.draws, [])
        self.assertEqual(o._last_items[0].text, "新句")
        o.set_minimized(False)
        self.assertEqual(o.draws[-1], ["新句"])


class LiveGeometryTrackingTests(unittest.TestCase):
    def _session(self) -> LiveSession:
        doc = json.loads((ROOT / "rules/games/your-turn-to-die.json").read_text(encoding="utf-8"))
        return LiveSession(game=doc["games"][0], mt=None, ocr=None, ui_queue=queue.Queue(), hook=HookQueue())

    def test_first_rect_is_baseline_and_move_posts_geometry_only(self) -> None:
        s = self._session()
        self.assertFalse(s._track_geometry(Rect(10, 20, 816, 624)))
        self.assertTrue(s.ui_queue.empty())
        self.assertFalse(s._track_geometry(Rect(50, 60, 816, 624)))
        kind, rect = s.ui_queue.get_nowait()
        self.assertEqual(kind, "geometry")
        self.assertEqual(rect, Rect(50, 60, 816, 624))
        self.assertEqual(s.stats["geometry_events"], 1)

    def test_resize_returns_true_and_posts_geometry(self) -> None:
        s = self._session()
        s._track_geometry(Rect(0, 0, 800, 600))
        self.assertTrue(s._track_geometry(Rect(0, 0, 1024, 768)))
        kind, rect = s.ui_queue.get_nowait()
        self.assertEqual(kind, "geometry")
        self.assertEqual(rect.w, 1024)
        self.assertTrue(s.ui_queue.empty())

    def test_unchanged_rect_does_nothing(self) -> None:
        s = self._session()
        s._track_geometry(Rect(0, 0, 800, 600))
        self.assertFalse(s._track_geometry(Rect(0, 0, 800, 600)))
        self.assertTrue(s.ui_queue.empty())
        self.assertEqual(s.stats["geometry_events"], 0)


class TranscriptTests(unittest.TestCase):
    def test_transcript_formats_speaker_and_translation(self) -> None:
        utts = [
            {"index": 1, "speaker": "Interviewer", "source": "Hello there!", "zh": "你好！"},
            {"index": 2, "source": "General Kenobi.", "zh": "肯诺比将军。"},
        ]
        text = format_transcript(utts)
        self.assertEqual(text, "[1] Interviewer: Hello there!\n    → 你好！\n\n[2] General Kenobi.\n    → 肯诺比将军。\n")

    def test_transcript_whitespace_is_normalised(self) -> None:
        text = format_transcript([{"index": 5, "speaker": "Sara", "source": "Line\nbreak", "zh": " 换\n行 "}])
        self.assertIn("[5] Sara: Line break", text)
        self.assertIn("→ 换 行", text)

    def test_empty_transcript(self) -> None:
        self.assertEqual(format_transcript([]), "")


class CleanOldDataTests(TempHomeCase):
    def test_config_json_is_lf_and_valid_json(self) -> None:
        save_config(default_config(), self.home)
        raw = (self.home / "config.json").read_bytes()
        self.assertNotIn(b"\r\n", raw)
        self.assertIn("hotkeys", json.loads(raw.decode("utf-8")))

    def test_save_config_does_not_write_partial_file_on_bad_input(self) -> None:
        save_config({"hotkeys": {"toggle": "bogus"}, "overlay": {"padding_px": 999}}, self.home)
        loaded, warns = load_config(self.home)
        self.assertEqual(loaded["hotkeys"]["toggle"], DEFAULT_HOTKEYS["toggle"])
        self.assertEqual(loaded["overlay"]["padding_px"], 40)
        self.assertEqual(warns, [])  # save sanitises before writing
        self.assertFalse(any(p.name.endswith(".tmp") for p in self.home.iterdir()))


if __name__ == "__main__":
    unittest.main()
