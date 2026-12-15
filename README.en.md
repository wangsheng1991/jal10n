# JaL10n — in-place game localisation + Chinese voice-over (open source, fully offline)

**中文:** [README.md](README.md)

> Pick a game → one click → the original dialogue text is replaced in place with Chinese and read aloud
> in a per-character voice. Fully offline, zero API keys, click-through, never touches game files.

![JaL10n desktop launcher while running](docs/media/launcher.png)

JaL10n brings the "game library scan + rule manifest + one-click toggle" idea of RHI (ReShade HDR Installer)
to game localisation, and folds in RSTGameTranslation's in-place overlay, LunaTranslator-style text hooks and
GCT's offline on-device pipeline. The repository is currently a **working Windows desktop launcher + offline
engine**: a rule-driven real-time chain — screen capture → offline OCR → glossary-aware translation →
in-place overlay → speaker-routed neural TTS — verified end-to-end on two **real games** (an open-source Ren'Py
game and a freeware RPG Maker MV game).

**Demo video (43 s, recorded live):** [docs/media/demo.mp4](docs/media/demo.mp4) · GIF: [docs/media/demo.gif](docs/media/demo.gif)

## What works today

- **Desktop launcher** (`app/launcher.py`, Tk dark UI): lists rules from the repo/example/local folders and
  games found by the library scanner; one button starts, one stops and restores.
- **Any window**: built-in rules cover two verified games (Learn to Code RPG, Your Turn To Die); for everything else pick
  "选择任意窗口（未收录游戏）" (choose any window) → "框选对话区 / 框选说话人" (drag the dialogue box / speaker line)
  → start. Rules are saved to `~/.jal10n/rules/`.
- **Rule contribution loop**: "导出规则草稿（提交 PR）" exports a validated rule JSON and copies it to the
  clipboard; drop it into `rules/games/<slug>.json` and open a PR (see [CONTRIBUTING.md](CONTRIBUTING.md)).
- **Live loop**: 80 ms polls, ROI frame-diff skipping (~15 ms per unchanged poll), a strict stability gate so
  typewriter text reveal is never OCR'd half-typed.
- **Offline OCR**: RapidOCR (PP-OCR ONNX, CUDA with automatic CPU fallback, verified via real provider list).
- **Offline translation**: Argos Translate en→zh (CTranslate2) + glossary placeholder protection + cache;
  DeepSeek is an optional A/B only.
- **In-place overlay**: topmost colour-key layered window, click-through, excluded from screen capture
  (`WDA_EXCLUDEFROMCAPTURE`) so the live loop never OCRs its own output.
- **Voice-over**: speaker name line → `voices` rules (exact, then `*`) → Kokoro-82M streaming Chinese TTS → speaker.
- **Rule validation**: JSON Schema (2020-12) + semantic checks (duplicate ids, kernel anti-cheat rejection,
  unverified example regions), run in CI. Regions may declare `exclude` dead zones (a HUD button or choice
  window that a game keeps drawing inside the dialogue box).
- Also included: Steam/Epic/GOG/standalone game scanner; clipboard / in-process text-hook fast path;
  faster-whisper intelligibility check (CER) for the generated speech; JSON session snapshots with per-stage timings.

## Real-game demo: Learn to Code RPG

[freeCodeCamp/LearnToCodeRPG](https://github.com/freeCodeCamp/LearnToCodeRPG) (BSD-3-Clause, English Ren'Py
visual novel) running windowed under Ren'Py 8.6.2 SDK (client 1739×978 on a 1920×1080 desktop), RTX 4090,
Windows 11. Only the launcher and `rules/games/learn-to-code-rpg.json` were used; no game file was modified.

| Before | After (same line, overlaid in place) |
|---|---|
| ![before](docs/media/real_game_before.png) | ![after](docs/media/real_game_after.png) |

A longer sentence stays on one fitted line and the name box is kept: ![long line](docs/media/real_game_long_line.png)

One clean run (4 dialogue lines from the first line; raw data in [docs/verification/](docs/verification/README.md)):

| # | Speaker (auto-detected) | Source → Chinese | OCR | **On screen** | TTS first chunk | **First audio** |
|---|---|---|---|---|---|---|
| 1 | Interviewer | So - are you feeling excited? → 你觉得兴奋吗? | 478 ms | **698 ms** | 237 ms | **935 ms** |
| 2 | (no name box, player) | U-um... I definitely am. I'm just a bit nervous.. → 我绝对是 我只是有点紧张... | 433 ms | **645 ms** | 283 ms | **928 ms** |
| 3 | Interviewer | Don't sweat it! Everyone gets nervous during the interviews - even the pros. → 不要担心! 在采访中每个人都会紧张 甚至职业选手 | 544 ms | **788 ms** | 229 ms | **1017 ms** |
| 4 | Interviewer | How about we start with your name? → 我们从你的名字开始吧? | 230 ms | **430 ms** | 268 ms | **698 ms** |

- Poll stats: `polls 170 · changed 30 · ocr_runs 4 · tts_jobs 4` — **4 lines, exactly 4 OCR runs**.
- A second equivalent clean run (226 polls) gave 628–777 ms to screen and 915–998 ms to first audio.
- Speakers 1/3/4 were routed by a name-box match to `zh_female_mature_01` (`zf_xiaoyi`); line 2 has no name
  box and falls back to the `*` voice (`zh_female_young_01` / `zf_xiaoxiao`).
- Clicking on top of the Chinese overlay still advances the game (click-through verified).
- The Chinese in the screenshots was captured with the launcher's `--proof` switch, which briefly lifts
  capture exclusion; during normal operation the overlay is invisible to screen capture.

## Second real game: Your Turn To Die (RPG Maker MV / NW.js)

Nankidai's "Your Turn To Die -Death Game By Majority-" freeware English release (vgperson localisation,
`Game.exe`, RPG Maker MV / NW.js window at 816×624). Rule: `rules/games/your-turn-to-die.json`.
This one switches engines (Electron/NW.js instead of Ren'Py) and draws two persistent widgets over the
message box, which is why regions gained `region.exclude`: the bottom-left "Data" save button (drawn dimmed
inside the dialogue box) and the right-hand choice window. OCR lines whose centre falls into a dead zone are
dropped instead of becoming body text or a bogus translation. The speaker name box sits above the message
box, so the dialogue region includes it and a `speaker_name` sub-region routes voices
(Sara → `zf_xiaoxiao`, Joe → `zm_yunxia`, everything else → default).

| Before | After (same line, overlaid in place) |
|---|---|
| ![before](docs/media/yttd_before.png) | ![after](docs/media/yttd_after.png) |

One clean run (5 lines, starting from the line already on screen at the first frame; raw data in
[docs/verification/](docs/verification/README.md)):

| # | Speaker (auto-detected) | Source (OCR) → Chinese | OCR | **On screen** | TTS first chunk | **First audio** |
|---|---|---|---|---|---|---|
| 1 | Joe | Adorable! → 可爱! | 452 ms | **623 ms** | 131 ms | **754 ms** |
| 2 | Joe | And I sawher swallowa doner kebab Y whole today! She's_a_real glutton to boot! → 今天我看见了她的"燕子" "多尔克巴" "Y" 她真够恶心的! | 212 ms | **508 ms** | 334 ms | **843 ms** |
| 3 | Sara | "A whole doner kebab → "一个完整的"克巴" | 151 ms | **331 ms** | 243 ms | **574 ms** |
| 4 | Sara | "Wait... You went on a date?! → "等一会... 你约会了? | 352 ms | **550 ms** | 261 ms | **810 ms** |
| 5 | Joe | "Wahaha... V Was on it'til just a second ago! → "哇哈,V在它直到一秒钟之前! | 140 ms | **345 ms** | 293 ms | **638 ms** |

- Poll stats: `polls 231 · changed 37 · ocr_runs 8 · tts_jobs 5`; all 5 lines got the right speaker
  (Joe 3×, Sara 2×), and neither the "Data" button nor the choice window leaked into any source or translation.
- Z (the in-game confirm key) kept advancing the dialogue while the overlay was up (click-through / no focus steal);
  the `--proof` screenshot compares the same line, "Alright! Bragging complete....", before and after.
- Honest caveat: at 24 px PP-OCR sometimes loses word spacing, reads a capital `I` as `T`/`V` or merges two words
  into one (see lines 2 and 5 above), which degrades the translation; line 3 was read only half-way. The 1080p
  Ren'Py game does not show this. The rule's `known_issues` says so.

> Caveat up front: two real games (Ren'Py 1080p / RPG Maker MV 816×624) are verified end-to-end so far; the
> Witcher 3 / Steins;Gate rules in `manifest/examples/` still have draft region geometry (the validator warns).

## Quick start (Windows 10/11 x64, Python 3.10+)

```bat
:: 1) once, from the repository root:
setup_windows.cmd
::    creates .venv, installs requirements.txt, downloads the offline models (Kokoro TTS + Argos en->zh, ~440 MB)

:: 2) start the launcher:
run_launcher.cmd
```

Then in the launcher:

1. Start the game you want to localise in **windowed or borderless** mode (exclusive fullscreen is not supported).
2. Select it on the left: built-in rules / examples / scanned installed games / "choose any window".
3. Check the dialogue region on the right; for a new game drag "框选对话区" (dialogue box) and
   "框选说话人" (speaker name line).
4. Click **▶ 一键开启汉化 + 配音** — the launcher moves behind the game, the overlay shows Chinese in place
   and speaks it.
5. To stop, Alt+Tab back to the launcher and click **■ 停止并还原**.

Command line (debug / demo):

```bash
.venv\Scripts\python.exe -m app.launcher
.venv\Scripts\python.exe -m app.launcher --no-gpu --no-tts
.venv\Scripts\python.exe scripts\fetch_models.py --check
```

**Where things live**

| Item | Location | Override |
|---|---|---|
| Kokoro Chinese TTS weights (338 MB) | `~/.jal10n/models/kokoro/` | `GAMEL10N_KOKORO_DIR` |
| Argos en→zh model (~100 MB) | current Python environment | `scripts/fetch_models.py` |
| Local rules created by the picker | `~/.jal10n/rules/*.json` | `GAMEL10N_HOME`, `GAMEL10N_RULES_DIR` |
| Exported rule drafts | `~/.jal10n/submissions/` | `GAMEL10N_HOME` |
| Translation cache | `~/.jal10n/mt_cache.json` | `GAMEL10N_HOME` |

**GPU acceleration**: `onnxruntime-gpu` needs CUDA 12 cuBLAS + cuDNN 9. Search order: `GAMEL10N_CUDA_LIB` →
`~/.jal10n/cuda_lib/` → a CUDA build of torch installed in the environment → `%CUDA_PATH%\bin`.
Without them OCR falls back to CPU automatically (~7× slower, still works).

## Synthetic benchmark (1280×720 fake game window)

| Stage | GPU (warm median, range of 3 runs) | CPU (warm median) |
|---|---|---|
| Capture + client rect | 11–19 ms | 18 ms |
| Offline OCR (detect + recognise) | 150–180 ms | 1191 ms |
| Argos en→zh (cache miss) | 153–167 ms | 165 ms |
| Layout + plate colour | 30–32 ms | 41 ms |
| **End to end** | **200–230 ms** | **1246 ms** |
| Translation cache hit | OCR + layout only (0 ms MT) | same |
| Kokoro TTS (first 24-char sentence, warm) | 343 ms first chunk; 681 ms for 7.6 s of audio | not measured |

Live loop (`app/live_demo`, 3 lines + 1 clear): 176 polls / 4 OCR runs; line change → Chinese on screen
580–804 ms (lines 2–3); line change → first audio chunk 908–1094 ms; hook path (`--hook`): 252 polls, 0 OCR,
96–137 ms to screen and 344–432 ms to first audio (cache hit). TTS intelligibility: faster-whisper small
(CUDA) transcribes the 7.6 s audio with **CER 0.073** against the source text.

## Pitfalls already encoded in the code

- **Self-capture loop**: the overlay is hidden from screen capture via `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`
  (only `--proof` lifts it briefly).
- **Typewriter reveal ≠ new line**: Ren'Py adds 1–2 characters per 80 ms poll (~0.3 % signature change), so a
  separate 0.05 % stability threshold plus 2 stable polls gates OCR.
- **Tk hides owned Toplevels when the root is iconified**: the launcher lowers itself behind the game and
  restores the game instead of withdrawing.
- **Launcher over the game blocks the dialogue box during capture**: the launcher stays behind the game; its
  UI was captured with `PrintWindow(PW_RENDERFULLCONTENT)`.
- **Chinese has no spaces**: wrap by pixel width (`app/layout.py`).
- **Glossary protection**: terms become uppercase placeholders before translation and are restored after.
- **Silent CPU fallback in onnxruntime**: the code checks `get_providers()`; only `CUDAExecutionProvider` counts.
- **Per-Monitor V2 DPI awareness** is set at process start so picked regions match window coordinates.
- **Kokoro needs `misaki[zh]` phonemes** and `ONNX_PROVIDER=CUDAExecutionProvider` (TensorRT is listed first
  and silently drops to CPU when nvinfer is missing).

## Repository layout

```
app/                     engine + launcher (launcher.py, rules.py, region_picker.py, live.py, overlay.py,
                         ocr_engine.py, layout.py, translate.py, tts.py, audio.py, library.py, hooks.py, asr.py,
                         platform_win.py, pipeline.py, demo.py, live_demo.py)
rules/games/             built-in game rules (learn-to-code-rpg.json, your-turn-to-die.json are the verified ones)
manifest/                schema/v1.json, examples/, validate.py (schema + semantic checks)
scripts/fetch_models.py  downloads Kokoro weights and installs the Argos en->zh package
setup_windows.cmd · run_launcher.cmd · run_demo.cmd
docs/                    PROJECT_CHARTER.zh.md, TECH_STACK.md, verification/, media/
tests/                   49 unit tests (no GPU / no models needed)
.github/                 CI (tests + validate all rules), PR template, game-request issue template
LICENSE (MIT) · THIRD_PARTY_NOTICES.md · CONTRIBUTING.md
```

## Known limitations

- Real-game coverage is thin: only Learn to Code RPG (Ren'Py, 1739×978 window) and Your Turn To Die
  (RPG Maker MV / NW.js, 816×624 window) are verified end-to-end; at 24 px the latter's OCR occasionally loses
  spaces or misreads letters; Unity, Unreal, other resolutions and dynamic dialogue boxes are untested; example
  rules are still drafts. Ib (RPG Maker 2000, 640×480, 15 px pixel font) was measured but its OCR errors make
  the translation unusable, so its rule is not shipped; Beneath a Steel Sky (ScummVM) never reached a stable
  subtitled dialogue in testing, so no rule was written.
- No installer yet: requires Python 3.10+ and `setup_windows.cmd`; PyInstaller packaging is not done.
- The overlay is pinned to the window position at session start; moving/resizing/minimising needs a restart.
- Speaker detection is rule-driven (name box + regex); games without a name box get one default voice.
- Translation quality is Argos offline NMT (occasional dropped words); glossary helps with names, not grammar.
- Audio transcription (ASR) capture side (WASAPI loopback + VAD) is not implemented; hooks only reach the
  transport layer (clipboard + in-process queue), Textractor bridging is not done.
- Windows only; measured only on an RTX 4090 (mid-range GPUs untested).

## License

Code: [MIT](LICENSE). Third-party components and models: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
LearnToCodeRPG is used as a test subject only (BSD-3-Clause); the repository ships rule coordinates and
glossary for it, no game assets.
