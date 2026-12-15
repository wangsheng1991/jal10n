"""Tests for the rule store / launcher helpers (no GUI required)."""
from __future__ import annotations

import json
import os
import queue
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.hooks import HookQueue  # noqa: E402
from app.live import LiveSession  # noqa: E402
from app.ocr_engine import Line  # noqa: E402
from app.rules import (  # noqa: E402
    load_games,
    new_game_entry,
    set_region,
    validate_game_doc,
    wrap_doc,
)


class RuleEntryTests(unittest.TestCase):
    def test_new_entry_is_schema_valid_and_uses_ocr(self) -> None:
        g = new_game_entry("My Game", ["MyGame.exe"], dialogue_rect={"x": 0.1, "y": 0.7, "w": 0.8, "h": 0.25})
        errors, _warns = validate_game_doc(wrap_doc([g]))
        self.assertEqual(errors, [])
        self.assertEqual(g["id"], "custom:my-game")
        self.assertEqual(g["capture"]["hook_priority"], "ocr_first")
        self.assertEqual(g["capture"]["regions"][0]["kind"], "dialogue")
        self.assertEqual(g["speakers"], {"detect": "none"})

    def test_speaker_rect_adds_speaker_rule(self) -> None:
        g = new_game_entry("My Game", ["MyGame.exe"])
        g = set_region(g, "speaker_name", {"x": 0.1, "y": 0.7, "w": 0.4, "h": 0.06})
        errors, _ = validate_game_doc(wrap_doc([g]))
        self.assertEqual(errors, [])
        self.assertEqual(g["speakers"]["detect"], "name_line")
        self.assertEqual(g["speakers"]["region"], "speaker")
        kinds = [r["kind"] for r in g["capture"]["regions"]]
        self.assertIn("speaker_name", kinds)

    def test_speaker_rect_is_clipped_to_dialogue_box(self) -> None:
        g = new_game_entry("My Game", ["MyGame.exe"])
        # pick a speaker strip that starts above the dialogue box
        g = set_region(g, "speaker_name", {"x": 0.1, "y": 0.60, "w": 0.4, "h": 0.20})
        speaker = next(r for r in g["capture"]["regions"] if r["kind"] == "speaker_name")
        dialogue = g["capture"]["regions"][0]
        self.assertGreaterEqual(speaker["rect"]["y"], dialogue["rect"]["y"])
        self.assertLessEqual(speaker["rect"]["y"] + speaker["rect"]["h"], dialogue["rect"]["y"] + dialogue["rect"]["h"] + 1e-6)

    def test_move_dialogue_that_drops_speaker_resets_speaker_rule(self) -> None:
        g = new_game_entry("My Game", ["MyGame.exe"])
        g = set_region(g, "speaker_name", {"x": 0.1, "y": 0.7, "w": 0.4, "h": 0.05})
        g = set_region(g, "dialogue", {"x": 0.1, "y": 0.2, "w": 0.8, "h": 0.2})
        kinds = [r["kind"] for r in g["capture"]["regions"]]
        self.assertNotIn("speaker_name", kinds)
        self.assertEqual(g["speakers"], {"detect": "none"})

    def test_bundled_real_game_rule_validates(self) -> None:
        path = ROOT / "rules" / "games" / "learn-to-code-rpg.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        errors, warns = validate_game_doc(doc)
        self.assertEqual(errors, [])
        self.assertEqual(warns, [])
        games, _ = load_games(ROOT)
        self.assertIn("custom:learn-to-code-rpg", {g["id"] for g in games})

    def test_local_rule_overrides_and_round_trips(self) -> None:
        old = os.environ.get("GAMEL10N_HOME")
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["GAMEL10N_HOME"] = tmp
            try:
                from app.rules import export_submission, save_local_game

                g = new_game_entry("Temp Game", ["temp.exe"])
                g = set_region(g, "dialogue", {"x": 0.2, "y": 0.6, "w": 0.6, "h": 0.3})
                path = save_local_game(g)
                self.assertTrue(path.exists())
                games, warns = load_games(ROOT)
                found = next(x for x in games if x["id"] == "custom:temp-game")
                self.assertEqual(found["capture"]["regions"][0]["rect"]["x"], 0.2)
                self.assertEqual(warns, [])
                sub = export_submission(g)
                self.assertTrue(sub.exists())
                doc = json.loads(sub.read_text(encoding="utf-8"))
                self.assertEqual(doc["games"][0]["id"], "custom:temp-game")
            finally:
                if old is None:
                    os.environ.pop("GAMEL10N_HOME", None)
                else:
                    os.environ["GAMEL10N_HOME"] = old


class SpeakerSplitTests(unittest.TestCase):
    def _session(self) -> LiveSession:
        doc = json.loads((ROOT / "rules/games/learn-to-code-rpg.json").read_text(encoding="utf-8"))
        game = doc["games"][0]
        return LiveSession(game=game, mt=None, ocr=None, ui_queue=queue.Queue(), hook=HookQueue())

    def test_speaker_line_is_pulled_out_before_grouping(self) -> None:
        s = self._session()
        self.assertIsNotNone(s.speaker_box)
        lines = [
            Line("Interviewer", (22, 22, 262, 59), 1.0),
            Line("So - are you feeling excited?", (14, 76, 373, 107), 0.97),
        ]
        speaker, body = s._split_speaker_lines(lines, 1339, 181)
        self.assertEqual(speaker, "Interviewer")
        self.assertEqual([l.text for l in body], ["So - are you feeling excited?"])

    def test_body_line_outside_speaker_strip_is_not_eaten(self) -> None:
        s = self._session()
        lines = [Line("So - are you feeling excited?", (14, 76, 373, 107), 0.97)]
        speaker, body = s._split_speaker_lines(lines, 1339, 181)
        self.assertIsNone(speaker)
        self.assertEqual(len(body), 1)

    def test_no_speaker_box_keeps_all_lines(self) -> None:
        doc = json.loads((ROOT / "rules/games/learn-to-code-rpg.json").read_text(encoding="utf-8"))
        game = doc["games"][0]
        game["speakers"] = {"detect": "none"}
        s = LiveSession(game=game, mt=None, ocr=None, ui_queue=queue.Queue(), hook=HookQueue())
        lines = [Line("Interviewer", (22, 22, 262, 59), 1.0), Line("Hello", (14, 76, 100, 107), 1.0)]
        speaker, body = s._split_speaker_lines(lines, 1339, 181)
        self.assertIsNone(speaker)
        self.assertEqual(len(body), 2)


if __name__ == "__main__":
    unittest.main()
