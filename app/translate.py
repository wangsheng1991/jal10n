"""Translation layer: offline-first, glossary-correct, cache-backed.

Design notes that matter for the product:

* Default backend is Argos Translate (CTranslate2, fully offline, ~100 MB per
  direction). No key, no network, which is the whole point of the product.
* Glossaries are enforced with an alphabetic placeholder pass. Argos keeps
  ALL-CAPS latin tokens intact (verified: XYZQ -> XYZQ) but mangles CJK injected
  into an English source ("尼弗迦德" -> "... ..."), so we translate the token and
  substitute afterwards.
* An optional DeepSeek backend exists for A/B quality comparison only; it is
  never the default because it breaks the zero-cloud promise.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

_LETTERS = "ABCDEFGHIJKLMNOP"


def _token(term: str) -> str:
    """Stable letter-only placeholder; digits get re-punctuated by NMT."""
    h = hashlib.md5(term.lower().encode("utf-8")).hexdigest()[:4]
    return "QZ" + "".join(_LETTERS[int(c, 16)] for c in h)


@dataclass
class GlossaryEntry:
    source: str
    target: str
    match: str = "word"
    case_sensitive: bool = False

    def compile(self) -> re.Pattern[str]:
        flags = 0 if self.case_sensitive else re.IGNORECASE
        if self.match == "regex":
            return re.compile(self.source, flags)
        if self.match == "contains":
            return re.compile(re.escape(self.source), flags)
        # "word" and "exact" both match the whole phrase on word boundaries
        # ("Wild Hunt" inside a sentence); exact simply reads better in a PR diff
        # for multi-word proper nouns.
        return re.compile(rf"(?<!\w){re.escape(self.source)}(?!\w)", flags)


@dataclass
class Glossary:
    entries: list[GlossaryEntry] = field(default_factory=list)

    @classmethod
    def from_manifest(cls, game: dict) -> "Glossary":
        return cls(
            [
                GlossaryEntry(
                    source=e["source"],
                    target=e["target"],
                    match=e.get("match", "word"),
                    case_sensitive=e.get("case_sensitive", False),
                )
                for e in game.get("glossary", [])
            ]
        )

    def protect(self, text: str) -> tuple[str, dict[str, str]]:
        found: dict[str, str] = {}
        for entry in sorted(self.entries, key=lambda e: -len(e.source)):
            pattern = entry.compile()
            if not pattern.search(text):
                continue
            token = _token(entry.source)
            found[token] = entry.target
            text = pattern.sub(token, text)
        return text, found

    def restore(self, text: str, mapping: dict[str, str]) -> str:
        for token, target in mapping.items():
            text = text.replace(token, target)
        return text


class Translator:
    name = "null"

    def translate(self, text: str) -> str:
        raise NotImplementedError

    def translate_many(self, texts: list[str]) -> list[str]:
        return [self.translate(t) for t in texts]


class ArgosTranslator(Translator):
    name = "argos"

    def __init__(self, source: str = "en", target: str = "zh") -> None:
        import argostranslate.translate as at

        self._at = at
        self.source, self.target = source, target
        installed = at.get_installed_languages()
        try:
            from_lang = next(l for l in installed if l.code == source)
            to_lang = next(l for l in installed if l.code == target)
        except StopIteration as exc:
            raise RuntimeError(f"argos language pack {source}->{target} not installed") from exc
        self._translation = from_lang.get_translation(to_lang)
        if self._translation is None:
            raise RuntimeError(f"argos language pack {source}->{target} not installed")
        self.name = f"argos:{source}->{target}"

    def translate(self, text: str) -> str:
        return self._translation.translate(text)


class DeepSeekTranslator(Translator):
    name = "deepseek"

    def __init__(self, model: str = "deepseek-chat") -> None:
        self.key = os.environ.get("DEEPSEEK_API_KEY")
        if not self.key:
            raise RuntimeError("DEEPSEEK_API_KEY not set")
        self.model = model

    def translate(self, text: str) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": "你是游戏本地化译者。把用户给出的英文台词译成自然口语化的简体中文，只输出译文，不要解释。",
                },
                {"role": "user", "content": text},
            ],
            "temperature": 0.2,
            "max_tokens": 200,
        }
        req = urllib.request.Request(
            "https://api.deepseek.com/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read())
        return body["choices"][0]["message"]["content"].strip()


class Pipeline(Translator):
    """Base translator + glossary enforcement + on-disk cache."""

    def __init__(
        self,
        base: Translator,
        glossary: Glossary | None = None,
        cache_path: Path | None = None,
        load_cache: bool = True,
    ) -> None:
        self.base = base
        self.glossary = glossary or Glossary()
        self.name = base.name
        self.cache_path = cache_path
        self._cache: dict[str, str] = {}
        if load_cache and cache_path and cache_path.exists():
            self._cache = json.loads(cache_path.read_text(encoding="utf-8"))

    def _key(self, text: str) -> str:
        gl = "|".join(sorted(e.source.lower() for e in self.glossary.entries))
        return hashlib.sha1(f"{self.name}\x00{gl}\x00{text}".encode()).hexdigest()

    def translate(self, text: str) -> str:
        key = self._key(text)
        if key in self._cache:
            return self._cache[key]
        protected, mapping = self.glossary.protect(text)
        out = self.base.translate(protected)
        out = self.glossary.restore(out, mapping)
        self._cache[key] = out
        return out

    def save(self) -> None:
        if self.cache_path:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self._cache, ensure_ascii=False, indent=0), encoding="utf-8")

    def timed(self, text: str) -> tuple[str, float]:
        t = time.perf_counter()
        out = self.translate(text)
        return out, (time.perf_counter() - t) * 1000
