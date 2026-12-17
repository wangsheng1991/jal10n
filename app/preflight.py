"""First-run / startup model check.

Checks the two offline model packs the launcher needs (Kokoro-82M Chinese TTS
weights and the Argos en->zh package) without loading any heavy engine, so the
UI can tell a new user what is missing and offer the download script.

    python -m app.preflight         # human-readable status (exit 0 if ready)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

KOKORO_FILES = {
    "kokoro-v1.0.onnx": 300_000_000,
    "voices-v1.0.bin": 20_000_000,
}
DOWNLOAD_SIZE = "约 440 MB"


@dataclass
class ModelStatus:
    kokoro_ok: bool
    kokoro_dir: str
    argos_ok: bool
    argos_detail: str = ""
    kokoro_missing: list[str] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return self.kokoro_ok and self.argos_ok

    def missing_lines(self) -> list[str]:
        out: list[str] = []
        if not self.kokoro_ok:
            out.append(f"Kokoro 中文配音模型缺失：{', '.join(self.kokoro_missing) or '文件不完整'}（{self.kokoro_dir}）")
        if not self.argos_ok:
            out.append(f"Argos 离线翻译（en→zh）不可用：{self.argos_detail}")
        return out

    def as_dict(self) -> dict:
        return {
            "ready": self.ready,
            "kokoro_ok": self.kokoro_ok,
            "kokoro_dir": self.kokoro_dir,
            "kokoro_missing": list(self.kokoro_missing),
            "argos_ok": self.argos_ok,
            "argos_detail": self.argos_detail,
        }


def kokoro_missing(dest: Path) -> list[str]:
    missing = []
    for name, min_size in KOKORO_FILES.items():
        p = Path(dest) / name
        if not p.exists() or p.stat().st_size < min_size:
            missing.append(name)
    return missing


def argos_available() -> tuple[bool, str]:
    try:
        import argostranslate.translate as at
    except Exception as exc:
        return False, f"argostranslate 未安装或无法导入：{exc}"
    try:
        langs = at.get_installed_languages()
        src = next((lang for lang in langs if lang.code == "en"), None)
        dst = next((lang for lang in langs if lang.code == "zh"), None)
        if src and dst and src.get_translation(dst) is not None:
            return True, "en->zh 已安装"
        return False, "en->zh 语言包未安装"
    except Exception as exc:
        return False, f"检查失败：{exc}"


def check_models(kokoro_dir: Path | None = None, argos_check=argos_available) -> ModelStatus:
    """``argos_check`` is injectable so tests never import argostranslate."""
    if kokoro_dir is None:
        from .tts import default_kokoro_dir

        kokoro_dir = default_kokoro_dir()
    dest = Path(kokoro_dir)
    missing = kokoro_missing(dest)
    try:
        ok, detail = argos_check()
    except Exception as exc:
        ok, detail = False, str(exc)
    return ModelStatus(
        kokoro_ok=not missing,
        kokoro_dir=str(dest),
        kokoro_missing=missing,
        argos_ok=bool(ok),
        argos_detail=str(detail),
    )


def main() -> int:
    st = check_models()
    print(f"Kokoro 中文配音：{'就绪' if st.kokoro_ok else '缺失 ' + ', '.join(st.kokoro_missing)}  ({st.kokoro_dir})")
    print(f"Argos 翻译 en→zh：{'就绪' if st.argos_ok else st.argos_detail}")
    if st.ready:
        print(f"离线模型自检通过（缺模型时运行 python scripts/fetch_models.py 下载，{DOWNLOAD_SIZE}）")
        return 0
    print("模型不完整，请运行：python scripts/fetch_models.py")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
