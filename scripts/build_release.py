#!/usr/bin/env python3
"""Build the JaL10n source release archive (there is no installer yet).

    python scripts/build_release.py                 # version from app.__version__
    python scripts/build_release.py --out dist --version 0.3.0

Writes dist/JaL10n-v<version>.zip (repository tree minus VCS data, caches,
local outputs and build artifacts) plus dist/SHA256SUMS.txt. The release
workflow attaches both files to the GitHub Release for the pushed tag.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import __version__  # noqa: E402

EXCLUDE_DIRS = {
    ".git", ".venv", "venv", "out", "out_cpu", "dist", "build", "__pycache__",
    ".ruff_cache", ".pytest_cache", ".idea", ".vscode", "node_modules",
}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".log", ".zip", ".spec"}
EXCLUDE_NAMES = {".DS_Store", "Thumbs.db"}


def iter_files(root: Path):
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in EXCLUDE_DIRS for part in rel.parts[:-1]):
            continue
        if path.name in EXCLUDE_NAMES or path.suffix.lower() in EXCLUDE_SUFFIXES:
            continue
        yield rel


def build(out_dir: Path, version: str) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"JaL10n-v{version}.zip"
    prefix = f"JaL10n-v{version}"
    count = 0
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in iter_files(ROOT):
            zf.write(ROOT / rel, (Path(prefix) / rel).as_posix())
            count += 1
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    sums = out_dir / "SHA256SUMS.txt"
    sums.write_text(f"{digest}  {zip_path.name}\n", encoding="utf-8", newline="\n")
    print(f"{zip_path}  files={count}  bytes={zip_path.stat().st_size}")
    print(f"sha256 {digest}")
    return zip_path, sums


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the JaL10n source release zip")
    ap.add_argument("--out", type=Path, default=ROOT / "dist")
    ap.add_argument("--version", default=__version__)
    args = ap.parse_args()
    if not (ROOT / "README.md").exists() or not (ROOT / "app").is_dir():
        print("run from the repository root (README.md + app/ not found)", file=sys.stderr)
        return 2
    build(args.out, args.version)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
