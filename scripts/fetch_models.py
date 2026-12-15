#!/usr/bin/env python3
"""Download the two offline model packs JaL10n needs (no API keys, no account):

  * Kokoro-82M v1.0 Chinese TTS weights (~338 MB) -> ~/.jal10n/models/kokoro/
  * Argos Translate en->zh package (~100 MB)       -> current Python environment

Usage:
    python scripts/fetch_models.py --check     # just report what is installed
    python scripts/fetch_models.py             # download missing pieces
    python scripts/fetch_models.py --tts-only  # skip Argos
    python scripts/fetch_models.py --dest D:\\models\\kokoro
"""
from __future__ import annotations

import argparse
import shutil
import sys
import urllib.request
from pathlib import Path

KOKORO_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_FILES = {
    "kokoro-v1.0.onnx": 300_000_000,
    "voices-v1.0.bin": 20_000_000,
}
DEFAULT_DEST = Path.home() / ".jal10n" / "models" / "kokoro"


def _download(url: str, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    print(f"-> {url}\n   {dst}")
    req = urllib.request.Request(url, headers={"User-Agent": "JaL10n-setup"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        last = -1
        while True:
            chunk = r.read(1024 * 1024)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            pct = int(done * 100 / total) if total else 0
            if pct >= last + 5:
                last = pct
                print(f"   {done / 1e6:.0f} MB" + (f" / {total / 1e6:.0f} MB ({pct}%)" if total else ""), flush=True)
    tmp.replace(dst)


def kokoro_status(dest: Path) -> tuple[bool, list[str]]:
    missing = []
    for name, min_size in KOKORO_FILES.items():
        p = dest / name
        if not p.exists() or p.stat().st_size < min_size:
            missing.append(name)
    return (not missing), missing


def argos_status() -> tuple[bool, str]:
    try:
        import argostranslate.translate as at

        langs = at.get_installed_languages()
        src = next((l for l in langs if l.code == "en"), None)
        dst = next((l for l in langs if l.code == "zh"), None)
        if src and dst and src.get_translation(dst) is not None:
            return True, "en->zh installed"
        return False, "en->zh package missing"
    except Exception as exc:
        return False, f"argostranslate not importable: {exc}"


def install_argos() -> bool:
    from argostranslate import package

    package.update_package_index()
    available = package.get_available_packages()
    match = next((p for p in available if p.from_code == "en" and p.to_code == "zh"), None)
    if match is None:
        print("no en->zh Argos package found in the index", file=sys.stderr)
        return False
    print(f"downloading Argos package {match.from_code}->{match.to_code} …")
    path = match.download()
    package.install_from_path(path)
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", type=Path, default=DEFAULT_DEST, help="Kokoro model directory")
    ap.add_argument("--check", action="store_true", help="only report status")
    ap.add_argument("--tts-only", action="store_true", help="do not install the Argos package")
    args = ap.parse_args()

    ok_tts, missing = kokoro_status(args.dest)
    ok_argos, argos_msg = argos_status()
    print(f"Kokoro TTS : {'OK' if ok_tts else 'missing ' + ', '.join(missing)}  ({args.dest})")
    print(f"Argos en->zh: {'OK' if ok_argos else argos_msg}")
    if args.check:
        return 0 if (ok_tts and ok_argos) else 1

    changed = False
    if not ok_tts:
        args.dest.mkdir(parents=True, exist_ok=True)
        for name in missing:
            _download(KOKORO_BASE + name, args.dest / name)
        changed = True
    if not ok_argos and not args.tts_only:
        if not install_argos():
            return 1
        changed = True
    ok_tts, missing = kokoro_status(args.dest)
    ok_argos, argos_msg = argos_status()
    print(f"Kokoro TTS : {'OK' if ok_tts else 'missing ' + ', '.join(missing)}")
    print(f"Argos en->zh: {'OK' if ok_argos else argos_msg}")
    print("Models are ready." if (ok_tts and (ok_argos or args.tts_only)) else "Something is still missing.")
    return 0 if (ok_tts and (ok_argos or args.tts_only)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
