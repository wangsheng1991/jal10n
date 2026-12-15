"""Game library scanner: Steam / Epic / GOG / standalone folders, matched against
the manifest rules. Read-only: never writes into a game directory, so "one-click
restore" is a no-op for the game itself."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None

EXE_BLACKLIST = re.compile(
    r"^(unins|setup|install|redist|vcredist|dxsetup|crash|report|launcher_helper|"
    r"ue4prereq|ueprereq|dotnet|oalinst|physx|easyanticheat|battleye)",
    re.IGNORECASE,
)


@dataclass
class InstalledGame:
    source: str                      # steam / epic / gog / standalone
    app_id: str                      # store appid or slug
    title: str
    install_dir: Path
    exe: Path | None = None
    size_bytes: int = 0
    manifest_id: str | None = None   # matched games_manifest entry id
    match_reason: str = ""

    @property
    def key(self) -> str:
        return f"{self.source}:{self.app_id}"


# ---------------------------------------------------------------- VDF parsing
def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def parse_vdf(text: str) -> dict:
    """Minimal KeyValues parser (nested quoted strings and braces) — enough for
    libraryfolders.vdf and appmanifest_*.acf, without a third-party dependency."""
    tokens = re.findall(r'"((?:[^"\\]|\\.)*)"|([{}])', text)
    pos = 0

    def parse_block() -> dict:
        nonlocal pos
        out: dict = {}
        while pos < len(tokens):
            quoted, brace = tokens[pos]
            pos += 1
            if brace == "}":
                break
            if brace == "{":
                continue
            key = quoted.replace('\\"', '"')
            if pos >= len(tokens):
                break
            q2, b2 = tokens[pos]
            if b2 == "{":
                pos += 1
                out[key] = parse_block()
            else:
                pos += 1
                out[key] = q2.replace('\\"', '"')
        return out

    return parse_block()


# ---------------------------------------------------------------- exe heuristics
def find_main_exe(install_dir: Path, prefer: list[str] | None = None) -> Path | None:
    """Pick the game's real executable: manifest-declared names first, then the
    largest non-redist .exe within two directory levels."""
    if not install_dir.is_dir():
        return None
    if prefer:
        lowered = {n.lower() for n in prefer}
        hits = [p for p in install_dir.rglob("*.exe") if p.name.lower() in lowered]
        if hits:
            # Prefer the shallowest match (bin/x64/foo.exe beats tools/foo.exe)
            return min(hits, key=lambda p: (len(p.parts), p.stat().st_size * -1))

    best: tuple[int, Path] | None = None
    for p in install_dir.glob("*.exe"):
        if EXE_BLACKLIST.match(p.name) or p.name.lower() in ("launcher.exe", "start.exe"):
            continue
        size = p.stat().st_size
        if best is None or size > best[0]:
            best = (size, p)
    if best:
        return best[1]
    for sub in list(install_dir.iterdir())[:200]:
        if not sub.is_dir():
            continue
        for p in sub.glob("*.exe"):
            if EXE_BLACKLIST.match(p.name):
                continue
            size = p.stat().st_size
            if best is None or size > best[0]:
                best = (size, p)
    return best[1] if best else None


# ---------------------------------------------------------------- platform scanners
def steam_roots(custom: list[Path] | None = None) -> list[Path]:
    roots: list[Path] = list(custom or [])
    if winreg is not None:
        for hive, key in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
        ):
            try:
                with winreg.OpenKey(hive, key) as k:
                    val, _ = winreg.QueryValueEx(k, "SteamPath" if hive == winreg.HKEY_CURRENT_USER else "InstallPath")
                    roots.append(Path(val))
            except OSError:
                pass
    for default in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam", r"D:\Steam", r"E:\Steam"):
        p = Path(default)
        if p.is_dir():
            roots.append(p)
    seen, out = set(), []
    for r in roots:
        rp = r.resolve() if r.exists() else r
        if str(rp).lower() not in seen:
            seen.add(str(rp).lower())
            out.append(rp)
    return out


def scan_steam(roots: list[Path]) -> list[InstalledGame]:
    games: list[InstalledGame] = []
    for root in roots:
        steamapps = root if root.name.lower() == "steamapps" else root / "steamapps"
        vdf = steamapps / "libraryfolders.vdf"
        libs = [steamapps]
        if vdf.is_file():
            data = parse_vdf(_read_text(vdf))
            folders = data.get("libraryfolders", data)
            for key, val in folders.items():
                if key.isdigit() and isinstance(val, dict) and val.get("path"):
                    p = Path(val["path"]) / "steamapps"
                    if p.is_dir() and p not in libs:
                        libs.append(p)
        for sa in libs:
            for acf in sa.glob("appmanifest_*.acf"):
                data = parse_vdf(_read_text(acf))
                state = data.get("AppState", {})
                appid = str(state.get("appid", "")).strip()
                name = str(state.get("name", "")).strip()
                installdir = state.get("installdir", "")
                if not appid or not name or not installdir:
                    continue
                install = sa / "common" / installdir
                if not install.is_dir():
                    continue
                games.append(
                    InstalledGame(
                        source="steam",
                        app_id=appid,
                        title=name,
                        install_dir=install,
                        size_bytes=int(state.get("SizeOnDisk", 0) or 0),
                        exe=find_main_exe(install),
                    )
                )
    return games


def scan_epic(manifest_dir: Path | None = None) -> list[InstalledGame]:
    mdir = manifest_dir or Path(r"C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests")
    games: list[InstalledGame] = []
    if not mdir.is_dir():
        return games
    for item in mdir.glob("*.item"):
        try:
            data = json.loads(_read_text(item))
        except (json.JSONDecodeError, OSError):
            continue
        install = data.get("InstallLocation")
        if not install or not Path(install).is_dir():
            continue
        title = data.get("DisplayName") or data.get("AppName") or item.stem
        rel = data.get("LaunchExecutable") or ""
        exe = Path(install) / rel if rel else None
        if exe is not None and not exe.is_file():
            exe = None
        if exe is None:
            exe = find_main_exe(Path(install))
        games.append(
            InstalledGame(
                source="epic",
                app_id=str(data.get("AppName") or item.stem),
                title=title,
                install_dir=Path(install),
                size_bytes=int(data.get("InstallSize", 0) or 0),
                exe=exe,
            )
        )
    return games


def scan_gog(roots: list[Path] | None = None) -> list[InstalledGame]:
    """GOG installs carry a `goggame-<id>.info` JSON next to the exe. Walk the
    usual game roots; bounded depth so it stays fast."""
    games: list[InstalledGame] = []
    roots = roots or [Path(r"C:\Program Files (x86)\GOG Galaxy\Games"), Path(r"C:\GOG Games"), Path(r"D:\GOG Games")]
    for root in roots:
        if not root.is_dir():
            continue
        for info in root.glob("**/goggame-*.info"):
            if len(info.relative_to(root).parts) > 3:
                continue
            try:
                data = json.loads(_read_text(info))
            except (json.JSONDecodeError, OSError):
                continue
            install = info.parent
            exe = install / data.get("rootGameId", "") if data.get("rootGameId") else None
            if exe and not exe.is_file():
                exe = None
            games.append(
                InstalledGame(
                    source="gog",
                    app_id=info.stem.split("-", 1)[1],
                    title=data.get("gameName") or install.name,
                    install_dir=install,
                    exe=exe or find_main_exe(install),
                )
            )
    return games


def scan_standalone(roots: list[Path]) -> list[InstalledGame]:
    """Unpacked / portable games: a folder with exactly one obvious main exe."""
    games: list[InstalledGame] = []
    for root in roots:
        if not root.is_dir():
            continue
        for child in sorted(root.iterdir()):
            if not child.is_dir():
                continue
            exe = find_main_exe(child)
            if exe is not None and exe.parent == child:
                games.append(
                    InstalledGame(source="custom", app_id=child.name.lower().replace(" ", "_"),
                                  title=child.name, install_dir=child, exe=exe)
                )
    return games


# ---------------------------------------------------------------- manifest match
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", s.lower())


def match_manifest(games: list[InstalledGame], manifest: dict) -> list[InstalledGame]:
    by_id = {g["id"]: g for g in manifest.get("games", [])}
    for game in games:
        entry = by_id.get(f"{game.source}:{game.app_id}")
        reason = f"store id {game.source}:{game.app_id}"
        if entry is None:
            exe_name = game.exe.name.lower() if game.exe else ""
            for mid, g in by_id.items():
                names = {e["name"].lower() for e in g.get("executables", [])}
                if exe_name and exe_name in names:
                    entry, reason = g, f"exe {exe_name}"
                    break
        if entry is None:
            title_key = _norm(game.title)
            for mid, g in by_id.items():
                aliases = {_norm(g["title"])} | {_norm(a) for a in g.get("aliases", [])}
                if title_key and title_key in aliases:
                    entry, reason = g, "title"
                    break
        if entry is not None:
            game.manifest_id = entry["id"]
            game.match_reason = reason
    return games


def scan_all(
    manifest: dict | None = None,
    steam_roots_custom: list[Path] | None = None,
    epic_dir: Path | None = None,
    gog_roots: list[Path] | None = None,
    standalone_roots: list[Path] | None = None,
) -> list[InstalledGame]:
    games: list[InstalledGame] = []
    games += scan_steam(steam_roots(steam_roots_custom))
    games += scan_epic(epic_dir)
    games += scan_gog(gog_roots)
    if standalone_roots:
        games += scan_standalone(standalone_roots)
    if manifest:
        match_manifest(games, manifest)
    return games


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Scan installed game libraries and match them against games_manifest")
    ap.add_argument("--manifest", type=Path)
    ap.add_argument("--steam-root", type=Path, action="append", default=[])
    ap.add_argument("--epic-dir", type=Path)
    ap.add_argument("--gog-root", type=Path, action="append", default=[])
    ap.add_argument("--standalone-root", type=Path, action="append", default=[])
    args = ap.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8")) if args.manifest else None
    games = scan_all(manifest, args.steam_root or None, args.epic_dir, args.gog_root or None, args.standalone_root or None)
    for g in games:
        flag = f"-> {g.manifest_id} ({g.match_reason})" if g.manifest_id else "-"
        print(f"{g.key:22} {g.title[:34]:34} {g.install_dir}  {flag}")
    print(f"{len(games)} installed, {sum(1 for g in games if g.manifest_id)} matched")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
