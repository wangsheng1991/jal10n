"""Offline Chinese TTS on Kokoro-82M (ONNX) with speaker → voice routing.

Why Kokoro via misaki phonemes: kokoro-onnx 0.6.1's own tokenizer only reaches
espeak, which has no `zh`. Kokoro v1.0's vocab *does* cover the IPA+pinyin
phoneme set that `misaki[zh]` produces (verified: 100 % of phonemes present), so
we phonemize with misaki and call create(..., is_phonemes=True).

Manifest voice ids (`zh_male_calm_01`) are stable labels decoupled from the model,
so the TTS engine can be swapped without touching the community rule database.
"""
from __future__ import annotations

import os
import re
import time
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .ocr_engine import _preload_cuda

# manifest voice id -> Kokoro zh voice (v1.0)
VOICE_CATALOGUS: dict[str, str] = {
    "zh_female_young_01": "zf_xiaoxiao",
    "zh_female_mature_01": "zf_xiaoyi",
    "zh_female_child_01": "zf_xiaobei",
    "zh_female_calm_01": "zf_xiaoni",
    "zh_male_calm_01": "zm_yunxi",
    "zh_male_deep_01": "zm_yunjian",
    "zh_male_young_01": "zm_yunxia",
    "zh_male_mature_01": "zm_yunyang",
}
DEFAULT_VOICE_ID = "zh_female_young_01"

_SENT_SPLIT = re.compile(r"[^。！？；!?;…]+[。！？；!?;…]?")


def default_kokoro_dir() -> Path:
    env = os.environ.get("GAMEL10N_KOKORO_DIR")
    if env:
        return Path(env)
    user_dir = Path.home() / ".jal10n" / "models" / "kokoro"
    repo_dir = Path(__file__).resolve().parent.parent / "models" / "kokoro"
    for candidate in (user_dir, repo_dir):
        if (candidate / "kokoro-v1.0.onnx").exists() and (candidate / "voices-v1.0.bin").exists():
            return candidate
    return user_dir


def split_sentences(text: str, min_len: int = 4, max_clause: int = 24) -> list[str]:
    """Sentence split for streaming; long sentences are cut at spaces so the
    first chunk is short (first-audio latency is dominated by the first chunk)."""
    parts = [p.strip() for p in _SENT_SPLIT.findall(text) if p.strip()]
    out: list[str] = []
    for p in parts:
        if out and len(p) < min_len:
            out[-1] += p
        else:
            out.append(p)
    if not out and text.strip():
        out = [text.strip()]
    clauses: list[str] = []
    for p in out:
        if len(p) <= max_clause or " " not in p:
            clauses.append(p)
            continue
        buf = ""
        for word in p.split(" "):
            candidate = f"{buf} {word}".strip()
            if len(candidate) > max_clause and buf:
                clauses.append(buf)
                buf = word
            else:
                buf = candidate
        if buf:
            clauses.append(buf)
    return clauses


@dataclass
class VoiceChoice:
    voice_id: str
    kokoro_voice: str
    speed: float
    speaker: str | None
    matched: str  # which manifest rule matched ("speaker" / "*" / "catalog-default")


def resolve_voice(manifest_game: dict, speaker: str | None) -> VoiceChoice:
    voices = manifest_game.get("voices", [])
    chosen: dict | None = None
    matched = "catalog-default"
    if speaker:
        for v in voices:
            if v.get("speaker") == speaker:
                chosen, matched = v, "speaker"
                break
    if chosen is None:
        for v in voices:
            if v.get("speaker") == "*":
                chosen, matched = v, "*"
                break
    if chosen is None:
        chosen = {"voice": DEFAULT_VOICE_ID}
    voice_id = chosen.get("voice", DEFAULT_VOICE_ID)
    kokoro = VOICE_CATALOGUS.get(voice_id)
    if kokoro is None:
        voice_id, kokoro, matched = DEFAULT_VOICE_ID, VOICE_CATALOGUS[DEFAULT_VOICE_ID], "catalog-default"
    speed = float(chosen.get("rate", 1.0) or 1.0)
    return VoiceChoice(voice_id=voice_id, kokoro_voice=kokoro, speed=speed, speaker=speaker, matched=matched)


class KokoroTTS:
    def __init__(self, model_dir: Path | None = None, prefer_gpu: bool = True) -> None:
        self.model_dir = Path(model_dir) if model_dir else default_kokoro_dir()
        onnx_path = self.model_dir / "kokoro-v1.0.onnx"
        voices_path = self.model_dir / "voices-v1.0.bin"
        if not onnx_path.exists() or not voices_path.exists():
            raise FileNotFoundError(f"kokoro model not found under {self.model_dir}")
        if prefer_gpu and _preload_cuda() is not None:
            os.environ["ONNX_PROVIDER"] = "CUDAExecutionProvider"
        else:
            os.environ["ONNX_PROVIDER"] = "CPUExecutionProvider"
        from kokoro_onnx import Kokoro
        from misaki import zh as misaki_zh

        self._kokoro = Kokoro(str(onnx_path), str(voices_path))
        self.providers = list(self._kokoro.sess.get_providers())
        self.device = "cuda" if any("CUDA" in p for p in self.providers) else "cpu"
        self._g2p = misaki_zh.ZHG2P()
        self.sample_rate = 24000

    def _synth_one(self, text: str, voice: str, speed: float) -> np.ndarray:
        phonemes, _ = self._g2p(text)
        if not phonemes.strip():
            return np.zeros(0, dtype=np.float32)
        audio, sr = self._kokoro.create(
            phonemes, voice=voice, speed=speed, lang="zh", is_phonemes=True
        )
        if sr != self.sample_rate:
            raise RuntimeError(f"unexpected sample rate {sr}")
        return np.asarray(audio, dtype=np.float32)

    def synthesize(self, text: str, choice: VoiceChoice, streaming: bool = True) -> dict:
        """Returns audio plus timing: total_ms and first_ms (first sentence ready).

        first_ms is the number a player feels — it does not wait for the whole
        paragraph to finish synthesising before playback can start.
        """
        sentences = split_sentences(text) if streaming else [text]
        t0 = time.perf_counter()
        chunks: list[np.ndarray] = []
        first_ms = None
        for i, sentence in enumerate(sentences):
            audio = self._synth_one(sentence, choice.kokoro_voice, choice.speed)
            if i == 0:
                first_ms = (time.perf_counter() - t0) * 1000
            chunks.append(audio)
            if i + 1 < len(sentences):
                chunks.append(np.zeros(int(self.sample_rate * 0.12), dtype=np.float32))  # short pause
        audio = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
        return {
            "audio": audio,
            "sample_rate": self.sample_rate,
            "gen_ms": (time.perf_counter() - t0) * 1000,
            "first_ms": first_ms if first_ms is not None else 0.0,
            "duration_s": len(audio) / self.sample_rate,
            "sentences": len(sentences),
            "voice_id": choice.voice_id,
            "kokoro_voice": choice.kokoro_voice,
            "voice_rule": choice.matched,
            "device": self.device,
        }


def save_wav(path: Path | str, audio: np.ndarray, sample_rate: int) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(audio, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(pcm.tobytes())
