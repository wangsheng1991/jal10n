"""Manifest rule documents: bundled rules, per-user local rules, and drafts that
can be turned into a community pull request.

Layout
------
- ``rules/games/*.json``       rules verified on a real build (shipped with the repo)
- ``manifest/examples/*.json``  schema examples (draft geometry, not verified)
- ``<GAMEL10N_HOME>/rules/*.json``  rules a user created / adjusted locally
- ``<GAMEL10N_HOME>/submissions/*.json``  exported draft ready to attach to a PR

Every file is a complete ``games_manifest`` document (schema v1) with one game,
so ``manifest/validate.py`` can check it unchanged.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import re
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CLIENT_VERSION = "0.2.0"
DEFAULT_VOICE = "zh_male_calm_01"
DEFAULT_SPEAKER_PATTERNS = [r"^(?P<speaker>[A-Z][\w' .-]{1,24})$"]


def home_dir() -> Path:
    import os

    base = os.environ.get("GAMEL10N_HOME")
    return Path(base) if base else Path.home() / ".jal10n"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "game"


def new_game_entry(
    title: str,
    exe_names: list[str] | None = None,
    game_id: str | None = None,
    dialogue_rect: dict | None = None,
    speaker_rect: dict | None = None,
    platform: str = "standalone",
    aliases: list[str] | None = None,
    engine: str | None = None,
) -> dict:
    """A valid manifest game entry for a game the rule repository has never seen.
    Default dialogue box is the classic bottom 28 % strip with a speaker strip on
    top; the user refines it with the region picker in the launcher."""
    exes = [e for e in (exe_names or []) if e]
    if not game_id:
        game_id = f"custom:{_slug(title)}"
    dialogue = dialogue_rect or {"x": 0.06, "y": 0.68, "w": 0.88, "h": 0.26}
    regions = [
        {
            "id": "dialogue",
            "label": "Dialogue box (picked in launcher)",
            "kind": "dialogue",
            "rect": dialogue,
            "text_language": "en",
            "input": "ocr",
            "ocr_profile": "game_ui_default",
        }
    ]
    speakers: dict = {"detect": "none"}
    if speaker_rect:
        # keep the speaker strip inside the dialogue box, otherwise the plate can
        # erase the name (validate.py warns about this)
        sx0 = max(dialogue["x"], speaker_rect["x"])
        sy0 = max(dialogue["y"], speaker_rect["y"])
        sx1 = min(dialogue["x"] + dialogue["w"], speaker_rect["x"] + speaker_rect["w"])
        sy1 = min(dialogue["y"] + dialogue["h"], speaker_rect["y"] + speaker_rect["h"])
        if sx1 - sx0 > 0.02 and sy1 - sy0 > 0.02:
            regions.append(
                {
                    "id": "speaker",
                    "label": "Speaker name strip",
                    "kind": "speaker_name",
                    "rect": {
                        "x": round(sx0, 4),
                        "y": round(sy0, 4),
                        "w": round(sx1 - sx0, 4),
                        "h": round(sy1 - sy0, 4),
                    },
                    "text_language": "en",
                    "input": "ocr",
                }
            )
            speakers = {
                "detect": "name_line",
                "region": "speaker",
                "patterns": list(DEFAULT_SPEAKER_PATTERNS),
                "fallback_voice": DEFAULT_VOICE,
            }
    entry = {
        "id": game_id,
        "title": title,
        "aliases": aliases or [title],
        "platforms": [platform],
        "executables": [{"name": e} for e in exes] or [{"name": f"{_slug(title)}.exe"}],
        "engine": engine or "unknown",
        "capture": {
            "display_mode": ["windowed", "borderless"],
            "hook_priority": "ocr_first",
            "regions": regions,
        },
        "speakers": speakers,
        "glossary": [],
        "voices": [{"speaker": "*", "voice": DEFAULT_VOICE}],
        "overlay": {
            "plate_mode": "sample_bg",
            "font_family": "Microsoft YaHei UI",
            "max_font_px": 26,
            "line_height": 1.35,
            "padding_px": 8,
        },
        "compatibility": {"anti_cheat": "none", "known_issues": []},
        "provenance": {
            "verified_by": "local-user",
            "verified_at": now_iso(),
            "client_version": CLIENT_VERSION,
            "notes": "Created or adjusted in the launcher; verify on this build before submitting.",
        },
    }
    return entry


def set_region(game: dict, kind: str, rect: dict) -> dict:
    """Return a copy with the region of ``kind`` replaced (or added)."""
    g = copy.deepcopy(game)
    regions = g["capture"]["regions"]
    rect = {k: round(float(rect[k]), 4) for k in ("x", "y", "w", "h")}
    if kind == "dialogue":
        target = next((r for r in regions if r.get("kind", "dialogue") == "dialogue"), None)
        if target is None:
            regions.insert(0, {"id": "dialogue", "kind": "dialogue", "text_language": "en", "input": "ocr", "rect": rect})
        else:
            target["rect"] = rect
        # drop a speaker region that no longer fits the new dialogue box
        for r in list(regions):
            if r.get("kind") == "speaker_name":
                d = rect
                sr = r["rect"]
                if not (
                    sr["x"] >= d["x"] - 1e-6
                    and sr["y"] >= d["y"] - 1e-6
                    and sr["x"] + sr["w"] <= d["x"] + d["w"] + 1e-6
                    and sr["y"] + sr["h"] <= d["y"] + d["h"] + 1e-6
                ):
                    regions.remove(r)
                    if (g.get("speakers") or {}).get("region") == r["id"]:
                        g["speakers"] = {"detect": "none"}
    else:
        rid = "speaker" if kind == "speaker_name" else kind
        target = next((r for r in regions if r["id"] == rid), None)
        if kind == "speaker_name":
            # keep the speaker strip inside the dialogue box: clip to it so the
            # validator never warns that the plate may erase the name
            d = next((r for r in regions if r.get("kind", "dialogue") == "dialogue"), None)
            if d is not None:
                dr = d["rect"]
                x0 = max(rect["x"], dr["x"])
                y0 = max(rect["y"], dr["y"])
                x1 = min(rect["x"] + rect["w"], dr["x"] + dr["w"])
                y1 = min(rect["y"] + rect["h"], dr["y"] + dr["h"])
                if x1 - x0 > 0.02 and y1 - y0 > 0.01:
                    rect = {
                        "x": round(x0, 4), "y": round(y0, 4),
                        "w": round(x1 - x0, 4), "h": round(y1 - y0, 4),
                    }
        if target is None:
            target = {"id": rid, "kind": kind, "text_language": "en", "input": "ocr", "rect": rect}
            regions.append(target)
        else:
            target["rect"] = rect
        if kind == "speaker_name":
            g["speakers"] = {
                "detect": "name_line",
                "region": rid,
                "patterns": list(DEFAULT_SPEAKER_PATTERNS),
                "fallback_voice": DEFAULT_VOICE,
            }
    g.setdefault("provenance", {})["verified_by"] = "local-user"
    g["provenance"]["verified_at"] = now_iso()
    g["provenance"]["client_version"] = CLIENT_VERSION
    return g


def wrap_doc(games: list[dict], updated_at: str | None = None) -> dict:
    return {
        "$schema": "../schema/v1.json",
        "schema_version": 1,
        "channel": "stable",
        "updated_at": updated_at or now_iso(),
        "games": games,
    }


def rule_paths(repo_root: Path | None = None) -> list[tuple[Path, str]]:
    root = Path(repo_root) if repo_root else REPO_ROOT
    out: list[tuple[Path, str]] = []
    for p in sorted((root / "rules" / "games").glob("*.json")):
        out.append((p, "rule"))
    for p in sorted((root / "manifest" / "examples").glob("*.json")):
        out.append((p, "example"))
    for base in ([Path(rev) for rev in _local_roots(root)]):
        if base.exists():
            for p in sorted(base.glob("*.json")):
                out.append((p, "local"))
    return out


def _local_roots(repo_root: Path) -> list[Path]:
    import os

    roots = [home_dir() / "rules"]
    extra = os.environ.get("GAMEL10N_RULES_DIR")
    if extra:
        roots.insert(0, Path(extra))
    return roots


def load_games(repo_root: Path | None = None) -> tuple[list[dict], list[str]]:
    """Load every rule document. Local rules win over repo rules with the same id.
    Returns (games, warnings)."""
    games_by_id: dict[str, dict] = {}
    order: list[str] = []
    warnings: list[str] = []
    for path, origin in rule_paths(repo_root):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # a broken user file must not take the launcher down
            warnings.append(f"{path.name}: {exc}")
            continue
        for g in doc.get("games", []):
            gid = g.get("id")
            if not gid:
                warnings.append(f"{path.name}: game without id skipped")
                continue
            if gid not in games_by_id:
                order.append(gid)
            games_by_id[gid] = g
    docs_meta = []
    for gid in order:
        docs_meta.append(games_by_id[gid])
    return docs_meta, warnings


def save_local_game(game: dict, home: Path | None = None) -> Path:
    base = (Path(home) if home else home_dir()) / "rules"
    base.mkdir(parents=True, exist_ok=True)
    slug = game["id"].split(":", 1)[-1]
    path = base / f"{_slug(slug)}.json"
    path.write_text(json.dumps(wrap_doc([game]), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def export_submission(game: dict, home: Path | None = None) -> Path:
    base = (Path(home) if home else home_dir()) / "submissions"
    base.mkdir(parents=True, exist_ok=True)
    slug = game["id"].split(":", 1)[-1]
    path = base / f"{_slug(slug)}.json"
    path.write_text(json.dumps(wrap_doc([game]), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


_VALIDATE_CACHE = {}


def _validator_module(repo_root: Path):
    key = str(repo_root)
    if key not in _VALIDATE_CACHE:
        path = Path(repo_root) / "manifest" / "validate.py"
        spec = importlib.util.spec_from_file_location("games_manifest_validate", path)
        mod = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(mod)
        _VALIDATE_CACHE[key] = mod
    return _VALIDATE_CACHE[key]


def validate_game_doc(doc: dict, repo_root: Path | None = None) -> tuple[list[str], list[str]]:
    """Schema + semantic validation using the repo's own validator."""
    import jsonschema

    root = Path(repo_root) if repo_root else REPO_ROOT
    mod = _validator_module(root)
    schema = json.loads((root / "manifest" / "schema" / "v1.json").read_text(encoding="utf-8"))
    schema_errors = [
        f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message}"
        for e in jsonschema.Draft202012Validator(schema).iter_errors(doc)
    ]
    if schema_errors:
        return schema_errors, []
    return mod.semantic_checks(doc)


def find_rule_path(game_id: str, repo_root: Path | None = None) -> tuple[Path, str] | None:
    for path, origin in rule_paths(repo_root):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if any(g.get("id") == game_id for g in doc.get("games", [])):
            return path, origin
    return None
