"""Streaming audio playback: chunks arrive from the TTS worker and are written to
the default output as they are produced, so sentence 1 is audible while sentence 2
is still being synthesised.

A null sink (`enabled=False`) keeps the same timing semantics without a device,
which is what CI / headless runs use.
"""
from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass, field

import numpy as np


def resample_linear(audio: np.ndarray, sr_from: int, sr_to: int) -> np.ndarray:
    if sr_from == sr_to or len(audio) == 0:
        return audio
    n_out = int(round(len(audio) * sr_to / sr_from))
    x_old = np.linspace(0.0, 1.0, num=len(audio), endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=n_out, endpoint=False)
    return np.interp(x_new, x_old, audio).astype(np.float32)


@dataclass
class PlaybackStats:
    submitted: int = 0
    played: int = 0
    dropped: int = 0
    audio_seconds: float = 0.0
    first_chunk_latency_ms: float | None = None
    chunks: list[dict] = field(default_factory=list)


class AudioPlayer:
    def __init__(self, initial_rate: int = 24000, device: int | None = None, enabled: bool = True) -> None:
        self.initial_rate = initial_rate
        self.device = device
        self.enabled = enabled
        self.stats = PlaybackStats()
        self._q: queue.Queue[tuple[np.ndarray, int, float, str] | None] = queue.Queue()
        self._stop = threading.Event()
        self._stream = None
        self._rate = initial_rate
        if enabled:
            try:
                import sounddevice as sd

                info = sd.query_devices(device, kind="output")
                self._rate = int(info["default_samplerate"])
            except Exception as exc:  # no device: degrade, never crash the pipeline
                self.enabled = False
                self.backend_error = f"{type(exc).__name__}: {exc}"
        self._thread = threading.Thread(target=self._run, name="audio-player", daemon=True)
        self._thread.start()

    # -- public API ---------------------------------------------------------
    def submit(self, audio: np.ndarray, sample_rate: int, label: str = "") -> None:
        self.stats.submitted += 1
        self._q.put((audio, sample_rate, time.perf_counter(), label))

    def close(self, wait: bool = True) -> None:
        self._stop.set()
        self._q.put(None)
        if wait:
            self._thread.join(timeout=30)

    # -- worker -------------------------------------------------------------
    def _run(self) -> None:
        import sounddevice as sd

        stream = None
        try:
            if self.enabled:
                stream = sd.OutputStream(
                    samplerate=self._rate,
                    channels=1,
                    dtype="float32",
                    device=self.device,
                    latency="low",
                )
                stream.start()
            while True:
                item = self._q.get()
                if item is None:
                    break
                audio, sr, submitted_at, label = item
                t_first = time.perf_counter()
                chunk = resample_linear(np.asarray(audio, dtype=np.float32), sr, self._rate) if self.enabled else audio
                if self.stats.first_chunk_latency_ms is None:
                    self.stats.first_chunk_latency_ms = (t_first - submitted_at) * 1000
                if stream is not None and len(chunk):
                    if self._stop.is_set():
                        self.stats.dropped += 1
                        continue
                    stream.write(chunk.reshape(-1, 1))
                self.stats.played += 1
                self.stats.audio_seconds += len(chunk) / (self._rate if self.enabled else sr)
                self.stats.chunks.append(
                    {
                        "label": label,
                        "wait_ms": round((t_first - submitted_at) * 1000, 1),
                        "duration_s": round(len(chunk) / (self._rate if self.enabled else sr), 2),
                    }
                )
        finally:
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception:
                    pass
