"""Offline OCR: RapidOCR (PP-OCRv4/v5 ONNX) with an explicit CUDA path.

The CUDA provider needs cuBLAS/cuDNN on the DLL search path. This machine already
has them inside another venv's torch wheel, so we preload from there instead of
shipping a 1 GB CUDA runtime. Falls back to CPU automatically and reports which
provider actually won, because onnxruntime fails *silently* to CPU otherwise.
"""
from __future__ import annotations

import ctypes
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

_CUDA_DLLS = (
    "cudart64_12.dll",
    "cublas64_12.dll",
    "cublasLt64_12.dll",
    "cufft64_11.dll",
    "curand64_10.dll",
    "cudnn64_9.dll",
    "cudnn_graph64_9.dll",
    "cudnn_ops64_9.dll",
    "cudnn_cnn64_9.dll",
    "cudnn_adv64_9.dll",
    "cudnn_engines_precompiled64_9.dll",
    "cudnn_engines_runtime_compiled64_9.dll",
    "cudnn_heuristic64_9.dll",
)


@dataclass
class Line:
    text: str
    box: tuple[int, int, int, int]  # x0, y0, x1, y1 in image pixels
    score: float


def _cuda_lib_dir() -> Path | None:
    env = os.environ.get("GAMEL10N_CUDA_LIB")
    home = Path.home()
    candidates = [Path(env)] if env else []
    # user-provided DLL folder (drop cuBLAS / cuDNN 9 DLLs here)
    candidates.append(home / ".jal10n" / "cuda_lib")
    # if this environment has a CUDA build of torch, its bundled cuBLAS/cuDNN is
    # the zero-setup source of the DLLs onnxruntime-gpu needs
    try:
        import importlib.util

        spec = importlib.util.find_spec("torch")
        if spec is not None and spec.origin:
            candidates.append(Path(spec.origin).resolve().parent / "lib")
    except Exception:
        pass
    cuda_path = os.environ.get("CUDA_PATH")
    if cuda_path:
        candidates.append(Path(cuda_path) / "bin")
    for path in candidates:
        if path.is_dir() and (path / "cudnn64_9.dll").exists():
            return path
    return None


def _preload_cuda() -> Path | None:
    lib = _cuda_lib_dir()
    if lib is None:
        return None
    os.add_dll_directory(str(lib))
    for name in _CUDA_DLLS:
        try:
            ctypes.WinDLL(str(lib / name))
        except OSError:
            pass
    return lib


class OcrEngine:
    def __init__(self, gpu: bool = True, threads: int | None = None) -> None:
        preloaded = _preload_cuda() if gpu else None
        from rapidocr_onnxruntime import RapidOCR

        kwargs = {}
        if gpu and preloaded is not None:
            kwargs = {"det_use_cuda": True, "cls_use_cuda": True, "rec_use_cuda": True}
        if threads:
            kwargs["intra_op_num_threads"] = threads
        self._engine = RapidOCR(**kwargs)
        self.providers = self._providers()
        self.device = "cuda" if any("CUDA" in p for p in self.providers) else "cpu"

    def _providers(self) -> list[str]:
        """RapidOCR nests sessions as detector.infer.session / recognizer.session.session."""
        for obj in (getattr(self._engine, "text_det", None), getattr(self._engine, "text_rec", None)):
            if obj is None:
                continue
            inner = getattr(obj, "infer", None) or getattr(obj, "session", None)
            sess = getattr(inner, "session", inner)
            try:
                return list(sess.get_providers())
            except Exception:
                continue
        return ["unknown"]

    def read(self, image: Image.Image) -> list[Line]:
        arr = np.asarray(image.convert("RGB"))[:, :, ::-1]  # RGB -> BGR for ppocr
        result, _ = self._engine(arr, use_det=True, use_cls=False, use_rec=True)
        lines: list[Line] = []
        for box, text, score in result or []:
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            lines.append(
                Line(
                    text=text.strip(),
                    box=(int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))),
                    score=float(score),
                )
            )
        return [ln for ln in lines if ln.text]
