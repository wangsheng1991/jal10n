#!/usr/bin/env python3
"""Validate a games_manifest file against schema/v1.json plus the semantic rules
that stop a bad-but-schematic PR from shipping to clients.

Usage:
    python manifest/validate.py manifest/examples/manifest.example.json
    python manifest/validate.py <file> --json      # machine readable report
Exit code 0 = no errors (warnings allowed), 1 = errors, 2 = file/schema problem.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

try:
    import jsonschema
except ImportError:  # pragma: no cover
    print("jsonschema is required: pip install jsonschema", file=sys.stderr)
    raise SystemExit(2)

HERE = Path(__file__).resolve().parent
SCHEMA = HERE / "schema" / "v1.json"


def rect_contains(outer: dict, inner: dict) -> bool:
    return (
        inner["x"] >= outer["x"] - 1e-6
        and inner["y"] >= outer["y"] - 1e-6
        and inner["x"] + inner["w"] <= outer["x"] + outer["w"] + 1e-6
        and inner["y"] + inner["h"] <= outer["y"] + outer["h"] + 1e-6
    )


def semantic_checks(doc: dict) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    games = doc.get("games", [])

    for gid, count in Counter(g["id"] for g in games).items():
        if count > 1:
            errors.append(f"{gid}: duplicate game entry ({count}x)")

    for g in games:
        gid = g["id"]
        regions = g["capture"]["regions"]
        region_ids = [r["id"] for r in regions]

        for rid, count in Counter(region_ids).items():
            if count > 1:
                errors.append(f"{gid}: duplicate region id '{rid}'")

        hooks = g.get("hook", {}).get("profiles", [])
        priority = g["capture"].get("hook_priority", "hook_first")
        if priority in ("hook_first", "hook_only") and not hooks:
            warnings.append(
                f"{gid}: hook_priority='{priority}' but no hook profile — client will silently fall back to OCR"
            )
        if priority == "hook_only" and not hooks:
            errors.append(f"{gid}: hook_only without a hook profile makes the game untranslatable")

        speakers = g.get("speakers")
        if speakers and speakers.get("region") and speakers["region"] not in region_ids:
            errors.append(f"{gid}: speakers.region '{speakers['region']}' is not a declared region")
        if speakers and speakers.get("detect") == "name_line" and not speakers.get("patterns"):
            warnings.append(f"{gid}: name_line detection without patterns; every line falls back to the default voice")

        for region in regions:
            for idx, zone in enumerate(region.get("exclude", [])):
                if not rect_contains(region["rect"], zone):
                    warnings.append(
                        f"{gid}: region '{region['id']}' exclude[{idx}] is outside the region rect; "
                        "its coordinates are normalised to the client rect, not to the region"
                    )
            for idx, pattern in enumerate(region.get("ignore", [])):
                try:
                    re.compile(pattern)
                except re.error as exc:
                    warnings.append(
                        f"{gid}: region '{region['id']}' ignore[{idx}] is not a valid regex ({exc}); "
                        "the client skips invalid patterns"
                    )

        names = [r for r in regions if r.get("kind") == "speaker_name"]
        for name_region in names:
            if not any(rect_contains(d["rect"], name_region["rect"]) for d in regions if d.get("kind") == "dialogue"):
                warnings.append(
                    f"{gid}: speaker region '{name_region['id']}' is not inside any dialogue region; "
                    "the name may be erased by the dialogue plate"
                )

        glossary = g.get("glossary", [])
        seen = Counter(e["source"].lower() for e in glossary)
        for src, count in seen.items():
            if count > 1:
                warnings.append(f"{gid}: glossary term '{src}' defined {count}x — last one wins, keep exactly one")

        voice_speakers = Counter(v.get("speaker", "*") for v in g.get("voices", []))
        for spk, count in voice_speakers.items():
            if count > 1:
                warnings.append(f"{gid}: voice mapping for '{spk}' defined {count}x — first match wins")

        ac = g.get("compatibility", {}).get("anti_cheat", "none")
        if ac == "kernel_level":
            errors.append(f"{gid}: kernel_level anti-cheat — overlay and hook support are policy-blocked")

        if "exclusive_fullscreen" in g["capture"].get("display_mode", []):
            warnings.append(
                f"{gid}: exclusive_fullscreen listed — verify DXGI flip-model capture on that build or drop it"
            )

        if not g.get("glossary"):
            warnings.append(f"{gid}: no glossary — names will drift between sessions, which is the #1 complaint about MT")

        prov = g.get("provenance", {})
        if prov.get("verified_by") in (None, "", "schema-draft"):
            warnings.append(f"{gid}: region geometry not yet verified on a live build")

    return errors, warnings


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest", type=Path)
    ap.add_argument("--json", action="store_true", help="emit a machine readable report")
    args = ap.parse_args()

    try:
        doc = json.loads(args.manifest.read_text(encoding="utf-8"))
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read input: {exc}", file=sys.stderr)
        return 2

    validator = jsonschema.Draft202012Validator(schema)
    schema_errors = [f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message}" for e in validator.iter_errors(doc)]
    errors, warnings = semantic_checks(doc) if not schema_errors else ([], [])
    errors = schema_errors + errors

    report = {
        "file": str(args.manifest),
        "games": len(doc.get("games", [])),
        "errors": errors,
        "warnings": warnings,
        "ok": not errors,
    }
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"{args.manifest}  games={report['games']}  errors={len(errors)}  warnings={len(warnings)}")
        for msg in errors:
            print(f"  ERROR   {msg}")
        for msg in warnings:
            print(f"  warning {msg}")
        print("PASS" if report["ok"] else "FAIL")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
