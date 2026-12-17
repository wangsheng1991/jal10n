#!/usr/bin/env python3
"""Build the single-file Windows installer ``dist/JaL10n-v<version>-Setup.exe``.

The installer is a small C# WinForms bootstrapper (``scripts/installer/Setup.cs``)
compiled with the C# compiler bundled with .NET Framework 4.x (present on every
Windows 10/11 machine and on GitHub's windows runners). The source archive from
``build_release.py`` is embedded as a managed resource; the installer extracts
it, creates shortcuts + an uninstall entry, and optionally starts
``setup_windows.cmd`` for the first-time environment/model setup.

    python scripts/build_release.py
    python scripts/build_installer.py          # needs dist/JaL10n-v<ver>.zip
    python scripts/build_installer.py --rebuild-zip

The installer expects Python 3.10+ x64 on the target machine for the first-time
setup; it does not bundle a Python runtime.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import __version__  # noqa: E402

CSC_CANDIDATES = [
    Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe",
    Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET" / "Framework" / "v4.0.30319" / "csc.exe",
]
REFS = [
    "System.dll",
    "System.Core.dll",
    "System.Drawing.dll",
    "System.Windows.Forms.dll",
    "System.IO.Compression.dll",
    "System.IO.Compression.FileSystem.dll",
]


def find_csc() -> Path:
    for cand in CSC_CANDIDATES:
        if cand.exists():
            return cand
    found = shutil.which("csc")
    if found:
        return Path(found)
    raise SystemExit("csc.exe (.NET Framework 4.x C# compiler) not found")


def build_installer(out_dir: Path, version: str, rebuild_zip: bool = False) -> Path:
    import build_release  # scripts/ is on sys.path when run as a script

    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"JaL10n-v{version}.zip"
    if rebuild_zip or not zip_path.exists():
        build_release.build(out_dir, version)
    csc = find_csc()
    src = (ROOT / "scripts" / "installer" / "Setup.cs").read_text(encoding="utf-8")
    src = src.replace("@@VERSION@@", version)
    exe_path = out_dir / f"JaL10n-v{version}-Setup.exe"
    with tempfile.TemporaryDirectory() as td:
        tmp_src = Path(td) / "Setup.cs"
        tmp_src.write_text(src, encoding="utf-8")
        cmd = [
            str(csc), "/nologo", "/noconfig", "/target:winexe", "/optimize+", "/codepage:65001",
            f"/out:{exe_path}", f"/resource:{zip_path},JaL10nPayload.zip",
            *[f"/r:{r}" for r in REFS], str(tmp_src),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode != 0:
            print(res.stdout)
            print(res.stderr, file=sys.stderr)
            raise SystemExit(f"csc failed with code {res.returncode}")
        if res.stdout.strip():
            print(res.stdout.strip())
    # append the installer hash to SHA256SUMS.txt (keeps the zip line)
    digest = hashlib.sha256(exe_path.read_bytes()).hexdigest()
    sums = out_dir / "SHA256SUMS.txt"
    lines = []
    if sums.exists():
        lines = [
            ln for ln in sums.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.endswith(exe_path.name) and not ln.endswith(zip_path.name)
        ]
    zip_digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    lines.append(f"{zip_digest}  {zip_path.name}")
    lines.append(f"{digest}  {exe_path.name}")
    sums.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{exe_path}  bytes={exe_path.stat().st_size}")
    print(f"sha256 {digest}")
    return exe_path


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the JaL10n Windows installer (single exe)")
    ap.add_argument("--out", type=Path, default=ROOT / "dist")
    ap.add_argument("--version", default=__version__)
    ap.add_argument("--rebuild-zip", action="store_true", help="also rebuild the source zip first")
    args = ap.parse_args()
    if not (ROOT / "scripts" / "installer" / "Setup.cs").exists():
        print("scripts/installer/Setup.cs not found", file=sys.stderr)
        return 2
    build_installer(args.out, args.version, rebuild_zip=args.rebuild_zip)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
