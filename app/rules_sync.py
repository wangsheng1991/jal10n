"""Sync the community rule library from GitHub into ``<GAMEL10N_HOME>/rules``.

The repository is the single source of truth (``rules/games/*.json``). On demand
the launcher lists that folder through the GitHub contents API, downloads each
rule file from its raw URL, validates it with the same schema + semantic checks
used by CI, and writes accepted rules as one-file documents under
``<GAMEL10N_HOME>/rules`` (which take precedence over the bundled copies).

Network access is optional: when offline the sync fails cleanly and the
launcher keeps using the rules already on disk. The pure functions accept an
injected ``fetch(url) -> bytes`` callable so the whole flow is unit-tested
without touching the network::

    python -m app.rules_sync              # sync now
    python -m app.rules_sync --dry-run    # report what would change
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

REPO = "wangsheng1991/jal10n"
BRANCH = "main"
API_URL = f"https://api.github.com/repos/{REPO}/contents/rules/games?ref={BRANCH}"
RAW_BASE = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/rules/games/"
USER_AGENT = "JaL10n-rules-sync"
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}:[a-z0-9][a-z0-9._-]{0,63}$")


class SyncError(RuntimeError):
    """Raised when the remote rule list cannot be fetched."""


def default_fetch(url: str, timeout: float = 10.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


@dataclass
class SyncResult:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)
    saved: list[str] = field(default_factory=list)

    def summary(self) -> str:
        parts = [f"新增 {len(self.added)}", f"更新 {len(self.updated)}", f"未变 {len(self.unchanged)}"]
        if self.skipped:
            parts.append(f"跳过 {len(self.skipped)}")
        return " · ".join(parts)

    def as_dict(self) -> dict:
        return {
            "added": list(self.added),
            "updated": list(self.updated),
            "unchanged": list(self.unchanged),
            "skipped": [list(s) for s in self.skipped],
            "saved": list(self.saved),
        }


def _slug(gid: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", gid.split(":", 1)[-1].lower()).strip("-") or "game"


def _validate(game: dict, repo_root: Path) -> tuple[list[str], list[str]]:
    from .rules import validate_game_doc, wrap_doc

    return validate_game_doc(wrap_doc([game]), repo_root=repo_root)


def _doc_text(game: dict) -> str:
    doc = {
        "$schema": "../schema/v1.json",
        "schema_version": 1,
        "games": [game],
    }
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"


def sync_rules(
    home: Path | None = None,
    repo_root: Path | None = None,
    fetch=default_fetch,
    dry_run: bool = False,
    api_url: str = API_URL,
) -> SyncResult:
    """Download and validate every rule in the community repository.

    Raises :class:`SyncError` only when the remote listing itself cannot be
    fetched or parsed; per-file problems are recorded in ``result.skipped``.
    """
    from .rules import REPO_ROOT, home_dir

    root = Path(repo_root) if repo_root else REPO_ROOT
    base = (Path(home) if home else home_dir()) / "rules"
    result = SyncResult()

    try:
        listing = json.loads(fetch(api_url).decode("utf-8"))
    except Exception as exc:
        raise SyncError(f"无法获取远程规则列表：{exc}") from exc
    if not isinstance(listing, list):
        raise SyncError("远程规则列表格式异常（不是 JSON 数组）")

    files = [
        item for item in listing
        if isinstance(item, dict) and str(item.get("name", "")).endswith(".json")
        and item.get("type", "file") == "file"
    ]
    if not files:
        raise SyncError("远程规则列表为空")

    for item in files:
        name = str(item["name"])
        url = item.get("download_url") or (RAW_BASE + name)
        try:
            doc = json.loads(fetch(url).decode("utf-8"))
        except Exception as exc:
            result.skipped.append((name, f"下载或解析失败：{exc}"))
            continue
        games = doc.get("games") if isinstance(doc, dict) else None
        if not isinstance(games, list) or len(games) != 1:
            result.skipped.append((name, "规则文件必须恰好包含 1 个游戏（games 数组长度 1）"))
            continue
        game = games[0]
        gid = str(game.get("id", ""))
        if not _ID_RE.match(gid):
            result.skipped.append((name, f"id 不合法：{gid!r}"))
            continue
        errors, warns = _validate(game, root)
        if errors:
            result.skipped.append((name, f"未通过校验：{errors[0]}"))
            continue
        text = _doc_text(game)
        target = base / f"{_slug(gid)}.json"
        previous = None
        if target.exists():
            try:
                old_doc = json.loads(target.read_text(encoding="utf-8"))
                old_games = old_doc.get("games", [])
                if old_games:
                    previous = _doc_text(old_games[0])
            except Exception:
                previous = None
        if previous == text:
            result.unchanged.append(gid)
            continue
        if previous is None:
            result.added.append(gid)
        else:
            result.updated.append(gid)
        if not dry_run:
            base.mkdir(parents=True, exist_ok=True)
            tmp = target.with_suffix(".json.tmp")
            tmp.write_text(text, encoding="utf-8")
            tmp.replace(target)
            result.saved.append(str(target))
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Sync JaL10n community rules from GitHub")
    ap.add_argument("--home", type=Path, default=None, help="override GAMEL10N_HOME")
    ap.add_argument("--dry-run", action="store_true", help="only report what would change")
    args = ap.parse_args(argv)
    try:
        res = sync_rules(home=args.home, dry_run=args.dry_run)
    except SyncError as exc:
        print(f"规则同步失败：{exc}", file=sys.stderr)
        return 1
    print(f"规则同步完成：{res.summary()}")
    for label, items in (("新增", res.added), ("更新", res.updated), ("未变", res.unchanged)):
        if items:
            print(f"  {label}: {', '.join(items)}")
    for name, reason in res.skipped:
        print(f"  跳过: {name} — {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
