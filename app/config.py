"""Per-user configuration stored in ``<GAMEL10N_HOME>/config.json``.

What lives here
---------------
- ``hotkeys``: global hotkey bindings for the four actions (Ctrl+Alt+G/O/H/R by
  default). Every spec is validated with :func:`app.hotkeys.parse_hotkey` and
  stored in canonical form; an invalid or duplicated binding falls back to the
  default and is reported as a warning instead of breaking the launcher.
- ``overlay``: optional per-user overrides for the rule's overlay style
  (``max_font_px`` 10..72, ``padding_px`` 0..40). Only keys actually present in
  the file are kept, so an untouched config never overrides a game rule.

The file is optional: missing or corrupt files load the defaults. A broken config
must never prevent the launcher from starting.
"""
from __future__ import annotations

import json
from pathlib import Path

from .hotkeys import DEFAULT_HOTKEYS, format_hotkey, parse_hotkey

CONFIG_NAME = "config.json"
OVERLAY_BOUNDS = {"max_font_px": (10, 72), "padding_px": (0, 40)}


def config_path(home: Path | None = None) -> Path:
    if home is None:
        from .rules import home_dir

        home = home_dir()
    return Path(home) / CONFIG_NAME


def default_config() -> dict:
    return {"version": 1, "hotkeys": dict(DEFAULT_HOTKEYS), "overlay": {}}


def _unique_hotkeys(raw_hotkeys, warnings: list[str]) -> dict[str, str]:
    """Validate each binding and keep the four actions on distinct keys."""
    chosen: dict[str, str] = {}
    seen: dict[str, str] = {}
    for action, default_spec in DEFAULT_HOTKEYS.items():
        preferred = default_spec
        if isinstance(raw_hotkeys, dict) and raw_hotkeys.get(action) is not None:
            value = str(raw_hotkeys.get(action))
            try:
                mods, vk = parse_hotkey(value)
                preferred = format_hotkey(mods, vk)
            except ValueError as exc:
                warnings.append(f"快捷键 {action}={value!r} 无效，已改用默认 {default_spec}（{exc}）")
        candidate = preferred
        key = candidate.lower()
        if key in seen:
            warnings.append(f"快捷键 {action}={candidate} 与 {seen[key]} 重复，已改用默认 {default_spec}")
            candidate = default_spec
            key = candidate.lower()
            if key in seen:
                # Extremely unlikely (custom bindings stole every fallback); keep
                # the preferred value and let RegisterHotKey report the conflict.
                warnings.append(f"快捷键 {action}={preferred} 仍与 {seen[key]} 重复")
                candidate = preferred
                key = candidate.lower()
        chosen[action] = candidate
        seen.setdefault(key, action)
    return chosen


def sanitize_config(raw: object) -> tuple[dict, list[str]]:
    """Turn arbitrary JSON into a valid config plus human-readable warnings."""
    warnings: list[str] = []
    cfg = default_config()
    if not isinstance(raw, dict):
        if raw is not None:
            warnings.append("config.json 根节点不是对象，已使用默认配置")
        return cfg, warnings
    cfg["hotkeys"] = _unique_hotkeys(raw.get("hotkeys"), warnings)
    ov = raw.get("overlay")
    if isinstance(ov, dict):
        for key, (lo, hi) in OVERLAY_BOUNDS.items():
            val = ov.get(key)
            if val is None or isinstance(val, bool):
                continue
            if isinstance(val, (int, float)):
                cfg["overlay"][key] = max(lo, min(hi, int(val)))
            else:
                warnings.append(f"overlay.{key}={val!r} 不是数字，已忽略")
    return cfg, warnings


def load_config(home: Path | None = None) -> tuple[dict, list[str]]:
    path = config_path(home)
    if not path.exists():
        return default_config(), []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # corrupt user file must not crash the launcher
        return default_config(), [f"{path.name} 无法解析（{exc}），已使用默认配置"]
    return sanitize_config(raw)


def save_config(cfg: dict, home: Path | None = None) -> Path:
    path = config_path(home)
    clean, _ = sanitize_config(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_bytes((json.dumps(clean, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    tmp.replace(path)
    return path


def merged_overlay_style(game_style: dict | None, user_cfg: dict | None) -> dict:
    """Rule style first, then only the overlay keys the user explicitly set."""
    style = dict(game_style or {})
    overrides = (user_cfg or {}).get("overlay") or {}
    for key in OVERLAY_BOUNDS:
        if key in overrides:
            style[key] = overrides[key]
    return style
