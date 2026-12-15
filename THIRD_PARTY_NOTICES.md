# Third-party notices

JaL10n's own source code is MIT-licensed (see `LICENSE`). The application uses
the following third-party components and model files; review their licenses
before shipping a binary distribution:

| Component | Use | License / notes |
|---|---|---|
| Argos Translate + `argospm` language packages | offline en→zh translation | MIT (software); language packages carry their own metadata — review before redistribution |
| RapidOCR / ONNX Runtime | offline OCR inference | Apache-2.0 (RapidOCR), MIT (ONNX Runtime); bundled PP-OCR models are Apache-2.0 |
| PP-OCRv4/v5 models inside rapidocr-onnxruntime | OCR weights | Apache-2.0 (PaddleOCR project) |
| Kokoro-82M / `kokoro-onnx` / `misaki` | offline Chinese TTS | Apache-2.0 (model), MIT (runtime and G2P) |
| `kokoro-v1.0.onnx` + `voices-v1.0.bin` | TTS weights downloaded by `scripts/fetch_models.py` | Apache-2.0 (Kokoro-82M); fetched from `thewh1teagle/kokoro-onnx` release `model-files-v1.0` |
| faster-whisper / CTranslate2 | ASR verification & Phase-4 capture | MIT |
| `mss`, Pillow, NumPy, jsonschema, sounddevice | capture / image / validation / audio | MIT, HPND, BSD-3, MIT, MIT |
| Python, Tkinter | runtime / GUI | PSF License, Tcl/Tk license |
| Learn to Code RPG (example rule, not bundled) | real-game verification | BSD-3-Clause — game code/assets belong to freeCodeCamp.org; only the region/glossary numbers in `rules/games/learn-to-code-rpg.json` are shipped |
| Your Turn To Die -Death Game By Majority- (not bundled) | real-game verification | freeware release by Nankidai (English localisation by vgperson) — game code/assets belong to their authors; only the region/glossary numbers in `rules/games/your-turn-to-die.json` are shipped |
