"""Fast unit tests that do not need the OCR/TTS models loaded."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.tts import VOICE_CATALOGUS, resolve_voice, split_sentences  # noqa: E402
from app.translate import Glossary, GlossaryEntry, Pipeline, Translator  # noqa: E402
from manifest.validate import semantic_checks  # noqa: E402

EXAMPLE = ROOT / "manifest/examples/manifest.example.json"


class FakeMT(Translator):
    """Echoes the protected source so glossary substitution is observable."""

    name = "fake"

    def translate(self, text: str) -> str:
        return f"<{text}>"


class GlossaryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.glossary = Glossary.from_manifest(self.doc["games"][0])

    def test_multiword_term_is_protected_mid_sentence(self) -> None:
        protected, mapping = self.glossary.protect("The Wild Hunt is coming for Ciri.")
        self.assertNotIn("Wild Hunt", protected)
        self.assertNotIn("Ciri", protected)
        self.assertEqual(sorted(mapping.values()), ["希里", "狂猎"])

    def test_restore_substitutes_targets(self) -> None:
        protected, mapping = self.glossary.protect("The Wild Hunt is coming for Ciri.")
        out = self.glossary.restore(f"<{protected}>", mapping)
        self.assertIn("狂猎", out)
        self.assertIn("希里", out)

    def test_pipeline_applies_glossary_and_caches(self) -> None:
        calls = {"n": 0}

        class Counting(FakeMT):
            def translate(self, text: str) -> str:
                calls["n"] += 1
                return super().translate(text)

        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "cache.json"
            pipe = Pipeline(Counting(), self.glossary, cache_path=cache)
            first = pipe.translate("Nilfgaard holds the pass.")
            second = pipe.translate("Nilfgaard holds the pass.")
            pipe.save()
            self.assertIn("尼弗迦德", first)
            self.assertEqual(first, second)
            self.assertEqual(calls["n"], 1)
            self.assertTrue(cache.exists())
            reloaded = Pipeline(FakeMT(), self.glossary, cache_path=cache)
            self.assertIn("尼弗迦德", reloaded.translate("Nilfgaard holds the pass."))

    def test_word_boundary_does_not_match_inside_word(self) -> None:
        g = Glossary([GlossaryEntry("Ciri", "希里", match="word")])
        protected, mapping = g.protect("Cirin arrives.")
        self.assertEqual(mapping, {})
        self.assertEqual(protected, "Cirin arrives.")


class ManifestSemanticsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def test_example_has_no_errors(self) -> None:
        errors, _warnings = semantic_checks(self.doc)
        self.assertEqual(errors, [])

    def test_kernel_anti_cheat_is_rejected(self) -> None:
        doc = copy.deepcopy(self.doc)
        doc["games"][0]["compatibility"]["anti_cheat"] = "kernel_level"
        errors, _ = semantic_checks(doc)
        self.assertTrue(any("kernel_level" in e for e in errors))

    def test_hook_only_without_profile_is_rejected(self) -> None:
        doc = copy.deepcopy(self.doc)
        g = doc["games"][0]
        g["capture"]["hook_priority"] = "hook_only"
        g.pop("hook", None)
        errors, _ = semantic_checks(doc)
        self.assertTrue(any("hook_only" in e for e in errors))

    def test_unknown_speaker_region_is_rejected(self) -> None:
        doc = copy.deepcopy(self.doc)
        doc["games"][0]["speakers"]["region"] = "nope"
        errors, _ = semantic_checks(doc)
        self.assertTrue(any("speakers.region" in e for e in errors))

    def test_duplicate_game_id_is_rejected(self) -> None:
        doc = copy.deepcopy(self.doc)
        doc["games"].append(copy.deepcopy(doc["games"][0]))
        errors, _ = semantic_checks(doc)
        self.assertTrue(any("duplicate game entry" in e for e in errors))


class VoiceRoutingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.doc = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def test_known_speaker_uses_its_voice(self) -> None:
        g = self.doc["games"][0]
        choice = resolve_voice(g, "Geralt")
        self.assertEqual(choice.voice_id, "zh_male_deep_01")
        self.assertEqual(choice.matched, "speaker")

    def test_unknown_speaker_falls_back_to_wildcard(self) -> None:
        g = self.doc["games"][0]
        choice = resolve_voice(g, "Random Guard")
        self.assertEqual(choice.voice_id, "zh_male_calm_01")
        self.assertEqual(choice.matched, "*")

    def test_voice_id_without_catalog_entry_falls_back(self) -> None:
        g = {"voices": [{"speaker": "*", "voice": "xx_unknown_99"}]}
        choice = resolve_voice(g, "Anyone")
        self.assertEqual(choice.matched, "catalog-default")
        self.assertIn(choice.voice_id, VOICE_CATALOGUS)

    def test_every_example_voice_exists_in_catalog(self) -> None:
        for game in self.doc["games"]:
            for v in game.get("voices", []):
                self.assertIn(v["voice"], VOICE_CATALOGUS, f"{game['id']} -> {v['voice']}")


class SentenceSplitTests(unittest.TestCase):
    def test_splits_on_chinese_and_ascii_punctuation(self) -> None:
        parts = split_sentences("第一句。第二句！Third sentence? Fourth.")
        self.assertEqual([p[:2] for p in parts], ["第一", "第二", "Th", "Fo"])

    def test_long_sentence_is_cut_at_spaces(self) -> None:
        text = "反应堆已经不稳定了 如果我们现在切断冷却剂线路 整个区天亮前就变黑了"
        parts = split_sentences(text, max_clause=14)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p) <= 16 for p in parts))
        self.assertEqual("".join(parts).replace(" ", ""), text.replace(" ", ""))

    def test_empty_text_yields_no_chunks(self) -> None:
        self.assertEqual(split_sentences("   "), [])


if __name__ == "__main__":
    unittest.main()
