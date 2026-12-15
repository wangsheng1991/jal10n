"""Tests for the library scanner against a synthetic Steam layout."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.library import find_main_exe, match_manifest, parse_vdf, scan_steam  # noqa: E402

ACF = """"AppState"
{
\t"appid"\t\t"292030"
\t"name"\t\t"The Witcher 3: Wild Hunt"
\t"StateFlags"\t\t"4"
\t"installdir"\t\t"The Witcher 3"
\t"SizeOnDisk"\t\t"50000000000"
}
"""

ACF2 = """"AppState"
{
\t"appid"\t\t"412830"
\t"name"\t\t"Steins;Gate"
\t"StateFlags"\t\t"4"
\t"installdir"\t\t"SteinsGate"
\t"SizeOnDisk"\t\t"5000000000"
}
"""


def vdf_for(paths: list[Path]) -> str:
    lines = ['"libraryfolders"', "{"]
    for i, p in enumerate(paths):
        lines += [f'\t"{i}"', "\t{", f'\t\t"path"\t\t"{str(p).replace(chr(92), chr(92) * 2)}"', "\t}"]
    lines.append("}")
    return "\n".join(lines)


class LibraryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        main = self.root / "Steam"
        sa = main / "steamapps"
        (sa / "common" / "The Witcher 3" / "bin" / "x64").mkdir(parents=True)
        (sa / "common" / "The Witcher 3" / "bin" / "x64" / "witcher3.exe").write_bytes(b"MZ" + b"\0" * 100)
        (sa / "common" / "The Witcher 3" / "unins000.exe").write_bytes(b"MZ" + b"\0" * 900)
        (sa / "common" / "The Witcher 3" / "witcher3.exe").write_bytes(b"MZ" + b"\0" * 50)
        (sa / "appmanifest_292030.acf").write_text(ACF, encoding="utf-8")

        second = self.root / "Library2"
        sa2 = second / "steamapps"
        (sa2 / "common" / "SteinsGate").mkdir(parents=True)
        (sa2 / "common" / "SteinsGate" / "SteinsGate.exe").write_bytes(b"MZ" + b"\0" * 80)
        (sa2 / "appmanifest_412830.acf").write_text(ACF2, encoding="utf-8")

        (sa / "libraryfolders.vdf").write_text(
            vdf_for([main, second]), encoding="utf-8-sig"
        )
        self.manifest = json.loads((ROOT / "manifest/examples/manifest.example.json").read_text(encoding="utf-8"))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_parse_vdf_handles_nested_blocks(self) -> None:
        data = parse_vdf(ACF)
        self.assertEqual(data["AppState"]["appid"], "292030")
        self.assertEqual(data["AppState"]["installdir"], "The Witcher 3")

    def test_scans_both_libraries(self) -> None:
        games = scan_steam([self.root / "Steam"])
        ids = sorted(g.app_id for g in games)
        self.assertEqual(ids, ["292030", "412830"])

    def test_main_exe_prefers_game_over_uninstaller(self) -> None:
        games = {g.app_id: g for g in scan_steam([self.root / "Steam"])}
        self.assertEqual(games["292030"].exe.name, "witcher3.exe")
        self.assertEqual(games["412830"].exe.name, "SteinsGate.exe")

    def test_matches_manifest_by_store_id(self) -> None:
        games = match_manifest(scan_steam([self.root / "Steam"]), self.manifest)
        by_id = {g.app_id: g for g in games}
        self.assertEqual(by_id["292030"].manifest_id, "steam:292030")
        self.assertEqual(by_id["412830"].manifest_id, "steam:412830")

    def test_matches_by_exe_when_appid_is_unknown(self) -> None:
        games = scan_steam([self.root / "Steam"])
        w3 = next(g for g in games if g.app_id == "292030")
        w3.app_id = "999999"  # unknown build (e.g. GOG copy dropped into a local folder)
        match_manifest([w3], self.manifest)
        self.assertEqual(w3.manifest_id, "steam:292030")
        self.assertIn("exe", w3.match_reason)

    def test_find_main_exe_skips_redistributables(self) -> None:
        d = self.root / "Portable"
        d.mkdir()
        (d / "unins000.exe").write_bytes(b"MZ" + b"\0" * 500)
        (d / "vcredist_x64.exe").write_bytes(b"MZ" + b"\0" * 400)
        (d / "game.exe").write_bytes(b"MZ" + b"\0" * 10)
        self.assertEqual(find_main_exe(d).name, "game.exe")


if __name__ == "__main__":
    unittest.main()
