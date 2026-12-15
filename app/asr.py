"""Offline speech recognition (faster-whisper / CTranslate2) for cutscene audio.

Two uses:
  * Phase 4 audio-to-text: transcribe game audio when there are no subtitles.
  * Verification: transcribe our own TTS output and compare with the source text,
    so "the voice sounds right" is measured instead of assumed.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import numpy as np

from .ocr_engine import _preload_cuda

_CJK = re.compile(r"[\u4e00-\u9fff]")
_PUNCT = re.compile(r"[，。！？、；：,.!?;:\s\"'“”‘’()（）\-—…]")


def _resample_to_16k(audio: np.ndarray, sr: int) -> np.ndarray:
    if sr == 16000:
        return audio.astype(np.float32)
    n_out = int(round(len(audio) * 16000 / sr))
    x_old = np.linspace(0.0, 1.0, num=len(audio), endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=n_out, endpoint=False)
    return np.interp(x_new, x_old, audio).astype(np.float32)


def edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        prev = cur
    return prev[-1]


def cer(reference: str, hypothesis: str) -> float:
    """Character error rate over CJK characters, punctuation/space ignored."""
    ref = _PUNCT.sub("", reference)
    hyp = _PUNCT.sub("", hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    return edit_distance(ref, hyp) / len(ref)


class WhisperASR:
    def __init__(
        self,
        model_size: str = "small",
        *,
        prefer_gpu: bool = True,
        download_root: Path | None = None,
        compute_type: str | None = None,
    ) -> None:
        if prefer_gpu and _preload_cuda() is not None:
            device = "cuda"
        else:
            device = "cpu"
        if compute_type is None:
            compute_type = "float16" if device == "cuda" else "int8"
        from faster_whisper import WhisperModel

        self.model = WhisperModel(
            model_size,
            device=device,
            compute_type=compute_type,
            download_root=str(download_root) if download_root else None,
        )
        self.device = device
        self.model_size = model_size

    def transcribe(self, audio: np.ndarray, sample_rate: int, language: str | None = None) -> dict:
        t0 = time.perf_counter()
        pcm = _resample_to_16k(np.asarray(audio, dtype=np.float32), sample_rate)
        segments, info = self.model.transcribe(
            pcm, language=language, vad_filter=False, beam_size=1, condition_on_previous_text=False
        )
        segs = [
            {"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()}
            for s in segments
        ]
        return {
            "text": " ".join(s["text"] for s in segs).strip(),
            "segments": segs,
            "language": info.language,
            "language_probability": round(float(info.language_probability), 3),
            "ms": (time.perf_counter() - t0) * 1000,
            "audio_s": round(len(pcm) / 16000, 2),
        }
