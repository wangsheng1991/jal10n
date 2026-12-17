# JaL10n — in-place game localisation + Chinese voice-over (open source, fully offline)

**中文:** [README.md](README.md)

[![CI](https://github.com/wangsheng1991/jal10n/actions/workflows/ci.yml/badge.svg)](https://github.com/wangsheng1991/jal10n/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/wangsheng1991/jal10n?display_name=tag)](https://github.com/wangsheng1991/jal10n/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078d4)
![Python](https://img.shields.io/badge/python-3.10%2B-3776ab)

> Pick a game → one click → the original dialogue text is replaced in place with Chinese and read aloud
> in a per-character voice. Fully offline, zero API keys, click-through, never touches game files.
> Current version **v0.4.0** ([changelog](CHANGELOG.md) · [releases](https://github.com/wangsheng1991/jal10n/releases) ·
> [roadmap](ROADMAP.md) · [FAQ (zh)](docs/FAQ.md) · [homepage](https://wangsheng1991.github.io/jal10n/)).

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
  (`WDA_EXCLUDEFROMCAPTURE`) so the live loop never OCRs its own output; it **follows the game window** when
  moved or resized and hides while the game is minimised.
- **Voice-over**: speaker name line → `voices` rules (exact, then `*`) → Kokoro-82M streaming Chinese TTS → speaker.
- **Global hotkeys** (work while the game is in the foreground, no admin rights): default `Ctrl+Alt+G` start/stop,
  `Ctrl+Alt+O` show/hide the overlay, `Ctrl+Alt+H` dialogue history, `Ctrl+Alt+R` re-translate the current line;
  rebindable in the launcher's settings window (saved to `~/.jal10n/config.json`); conflicts are reported in the
  launcher log and `--no-hotkeys` disables them.
- **Dialogue history window**: index, speaker, OCR source, Chinese translation, time-to-overlay, voice;
  double-click a row to copy the translation; export the whole transcript as a TXT file.
- **One-click rule sync**: the launcher's "同步规则" button pulls the latest `rules/games/` from GitHub,
  validates every rule and merges it into `~/.jal10n/rules/`.
- **Model preflight**: on startup Kokoro TTS weights and the Argos en→zh package are checked; if anything is
  missing an amber banner offers a one-click download (~440 MB).
- **Rule validation**: JSON Schema (2020-12) + semantic checks (duplicate ids, kernel anti-cheat rejection,
  unverified example regions), run in CI. Regions may declare `exclude` dead zones (a HUD button or choice
  window that a game keeps drawing inside the dialogue box) and `ignore` regexes that drop non-dialogue OCR
  lines wherever they appear (e.g. `^Move$`).
- Also included: Steam/Epic/GOG/standalone game scanner; clipboard / in-process text-hook fast path;
  faster-whisper intelligibility check (CER) for the generated speech; JSON session snapshots with per-stage timings.

## New in v0.4: window-following overlay · custom hotkeys · rule sync · model preflight · single-file installer

- **Overlay follows the game window**: moves with it (the screenshot below is the `--proof` capture after moving the
  game window — the Chinese stays over the dialogue box), resizes and re-OCRs when the window is resized, hides
  when it is minimised and re-attaches when restored.
  ![overlay after moving the game window](docs/media/window_follow.png)
- **Hotkey settings** (toolbar "快捷键设置"): rebind any of the four actions (clear an entry to retype it), restore defaults;
  format and duplicate checks are shown inline in red, and saving re-registers the hotkeys immediately and writes
  `~/.jal10n/config.json` (`GAMEL10N_HOME` relocates the folder):
  ![hotkey settings window](docs/media/settings.png)
  ```json
  {
    "version": 1,
    "hotkeys": { "toggle": "Ctrl+Alt+G", "overlay": "Ctrl+Alt+O", "history": "Ctrl+Alt+H", "retranslate": "Ctrl+Alt+R" },
    "overlay": { "max_font_px": 30, "padding_px": 12 }
  }
  ```
  `overlay` keys are optional (valid ranges: `max_font_px` 10–72, `padding_px` 0–40); an explicit value overrides the
  rule's style, anything omitted keeps the rule's value. A corrupt or invalid config falls back to defaults with a
  warning in the launcher log.
- **Rule sync** (toolbar "同步规则", or `python -m app.rules_sync`): downloads the rule files from the repository's
  `rules/games/`, validates each with the schema and writes it to `~/.jal10n/rules/`; the log reports
  added / updated / unchanged / skipped, and one bad rule never aborts the sync.
  ![rule sync](docs/media/sync_rules.png)
- **Model preflight**: checks Kokoro weights and the Argos en→zh package after startup; if missing, an amber banner
  with a "下载缺失模型（约 440 MB）" button appears (also `python -m app.preflight`, exit code 0 = ready):
  ![missing-model banner](docs/media/model_banner.png)
- **History export**: the history window has a "导出对话（TXT）" button that writes a UTF-8 (BOM) transcript:
  ```text
  [1] Interviewer: Hello there!
      → 你好！
  ```
- **Windows single-file installer**: `JaL10n-v0.4.0-Setup.exe` (~4.5 MB) embeds the source archive; the GUI picks
  an install folder (default `%LOCALAPPDATA%\JaL10n`), extracts, creates desktop / Start-menu shortcuts and a
  per-user uninstall entry, and can launch `setup_windows.cmd` for the first-time setup; `uninstall.cmd` removes
  shortcuts, the uninstall entry and the install folder. Silent install: `Setup.exe /S /DIR=C:\path`.
  **Note**: it is a bootstrapper — it does not bundle Python; the machine still needs 64-bit Python 3.10+ and Internet
  access for the first-time setup.
  ![installer](docs/media/installer.png)

Exercised on the real Your Turn To Die window (default and custom hotkeys, move / resize / minimise-restore,
history export, real rule sync, missing-model banner, installer silent + GUI install and uninstall); evidence:
[docs/verification/2026-12-17_v04_window_follow_hotkeys_sync.md](docs/verification/2026-12-17_v04_window_follow_hotkeys_sync.md) (Chinese).

## New in v0.3: hotkeys · dialogue history · overlay toggle

| Hotkey | Action |
|---|---|
| `Ctrl+Alt+G` | Start / stop the session (stopping removes the overlay; game files are never modified) |
| `Ctrl+Alt+O` | Show / hide the overlay without stopping (hidden = original game text; restore is instant) |
| `Ctrl+Alt+H` | Show / hide the dialogue history window |
| `Ctrl+Alt+R` | Re-OCR and re-translate the line that is on screen right now |

Dialogue history window (`app/history.py`; toolbar button or `Ctrl+Alt+H`):

![Dialogue history window](docs/media/history.png)

`Ctrl+Alt+O` hides / restores the overlay (same line, Your Turn To Die, `--proof` screenshots):

| Overlay shown (Chinese) | Hidden with `Ctrl+Alt+O` (original text) |
|---|---|
| ![overlay shown](docs/media/yttd_overlay_shown.png) | ![overlay hidden](docs/media/yttd_overlay_hidden.png) |

Rule field `region.ignore` (already set in the Your Turn To Die rule to drop the exploration-mode "Move" label):

```json
"ignore": ["^Move$"]
```

All of the above was exercised on the two real games; evidence and raw session snapshots:
[docs/verification/2026-12-16_v03_hotkeys_history.md](docs/verification/2026-12-16_v03_hotkeys_history.md).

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

## Download & quick start (Windows 10/11 x64, Python 3.10+)

**Download**: [Releases](https://github.com/wangsheng1991/jal10n/releases) ship three files:

| File | What it is |
|---|---|
| `JaL10n-v0.4.0-Setup.exe` (~4.5 MB) | **Windows installer (recommended)**: pick a folder → install → desktop / Start-menu shortcuts + uninstall entry; tick "安装完成后立即运行首次设置" to run the dependency + model setup right away |
| `JaL10n-v0.4.0.zip` (~4.5 MB) | Source snapshot (portable: unzip, run `setup_windows.cmd`, then `run_launcher.cmd`) |
| `SHA256SUMS.txt` | SHA-256 of both files above |

> The installer is a bootstrapper and **does not bundle Python**: the machine needs 64-bit Python 3.10+ and Internet
> access for the first-time setup (dependencies + ~440 MB of models). After that, day-to-day use is fully offline.
> Silent install: `JaL10n-v0.4.0-Setup.exe /S /DIR=C:\path\to\JaL10n`. Uninstall from Windows "Installed apps" or by
> running `uninstall.cmd` in the install folder (removes shortcuts, uninstall entry and the folder itself).
> Or `git clone https://github.com/wangsheng1991/jal10n.git`.

```bat
:: With the installer: double-click JaL10n-v0.4.0-Setup.exe and follow the dialog.
:: Or from the source zip / git clone, two steps in the repository root:
setup_windows.cmd
::    creates .venv, installs requirements.txt, downloads the offline models (Kokoro TTS + Argos en->zh, ~440 MB)

:: start the launcher (the shortcuts created by the installer run this too):
run_launcher.cmd
```

Then in the launcher:

1. Start the game you want to localise in **windowed or borderless** mode (exclusive fullscreen is not supported).
2. Select it on the left: built-in rules / examples / scanned installed games / "choose any window".
3. Check the dialogue region on the right; for a new game drag "框选对话区" (dialogue box) and
   "框选说话人" (speaker name line).
4. Click **▶ 一键开启汉化 + 配音** (or press `Ctrl+Alt+G`) — the launcher moves behind the game, the overlay
   shows Chinese in place and speaks it.
5. To stop, press `Ctrl+Alt+G` or Alt+Tab back to the launcher and click **■ 停止并还原**.
6. In game: `Ctrl+Alt+O` to compare with the original text, `Ctrl+Alt+H` for the history window,
   `Ctrl+Alt+R` to re-translate the current line.

The first session loads the offline models (~10–20 s); stopping and starting again reuses the loaded engines (~1 s).
Hotkey conflicts, missing audio devices etc. are reported in the launcher log. See [docs/FAQ.md](docs/FAQ.md) (zh).

Command line (debug / demo):

```bash
.venv\Scripts\python.exe -m app.launcher
.venv\Scripts\python.exe -m app.launcher --no-gpu --no-tts
.venv\Scripts\python.exe -m app.launcher --no-hotkeys              # disable global hotkeys
.venv\Scripts\python.exe -m app.launcher --open-history            # open the history window at startup
.venv\Scripts\python.exe -m app.launcher --open-settings           # open the hotkey settings window at startup
.venv\Scripts\python.exe -m app.launcher --sync-rules              # sync the rule library once at startup
.venv\Scripts\python.exe -m app.rules_sync --dry-run               # show rule updates without writing files
.venv\Scripts\python.exe -m app.preflight                          # offline model preflight (0 = ready, 1 = missing)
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
| User config (hotkeys, overlay tweaks) | `~/.jal10n/config.json` | `GAMEL10N_HOME` |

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

## How it compares (honest version)

Every tool in this space has its own strength; JaL10n does not replace any of them. It aims to make the
"fully offline, zero-config, in-place overlay + character voice-over" route work out of the box. Capabilities
below are taken from each project's README; check their docs for details.

| | JaL10n | [LunaTranslator](https://github.com/HIllya51/LunaTranslator) (~14.7k★) | [RSTGameTranslation](https://github.com/thanhkeke97/RSTGameTranslation) (~800★) | [Textractor](https://github.com/Artikash/Textractor) (~2.7k★) |
|---|---|---|---|---|
| Core route | Rule-driven: screen OCR (or hook fast path) → in-place overlay + TTS | Memory HOOK first + OCR / embedded translation, many engines & APIs | Real-time screen translation: OCR + erase-and-overlay + voice translation | Text extraction (HOOK) only — no translation or overlay |
| Zero-key fully offline by default | ✅ OCR, MT and TTS all local | Offline engines exist, but you configure engines / models / APIs | Local (Ollama / LM Studio etc.) and online services | n/a |
| In-place overlay, click-through | ✅ colour-key, excluded from capture | Embedded translation / floating windows | ✅ its main feature | ❌ |
| Speaker → multi-voice TTS | ✅ name box/regex → `voices` rules → Kokoro Chinese TTS | Many TTS engines | Several TTS services + voice translation | ❌ |
| Global hotkeys | ✅ default `Ctrl+Alt+G/O/H/R`, rebindable in the launcher | Configurable | ✅ full hotkey table | n/a |
| Dialogue history | ✅ history window (source/zh/latency/voice, double-click copy, TXT export) | History / language-learning panel | ✅ ChatBox | ❌ |
| Game profiles / rule manifest | ✅ JSON Schema + validator + CI, export-to-PR, one-click rule sync | Per-game config | ✅ Game profiles / multiple regions / exclude regions | Hook list |
| Installer | ✅ `Setup.exe` (bootstrapper, needs local Python; a Python-bundled offline installer is not done yet) | available | available | available (CLI) |
| In-memory game hooks | ❌ transport layer only (clipboard / in-process queue) | ✅ strong (incl. emulators) | ❌ (screen route) | ✅ strong |
| Languages | ❌ en→zh only | ✅ many | ✅ many services | n/a |
| Verified real games | 2 end-to-end | mature, large user base | mature, ships releases | mature |
| License | MIT | GPL-3.0 | BSD (per repo) | GPL-3.0 |

In short: for HOOKs, many languages or online LLM translation use LunaTranslator or Textractor; for a mature
screen-overlay tool with hotkeys and hosted services RSTGameTranslation is ahead; for "no API key, no engine
setup, subtitle in place + Chinese voice", try JaL10n — knowing it is young and only two games are verified.

## Repository layout

```
app/                     engine + launcher (launcher.py, hotkeys.py, config.py, settings.py, preflight.py,
                         rules_sync.py, history.py, rules.py, region_picker.py, live.py, overlay.py, ocr_engine.py,
                         layout.py, translate.py, tts.py, audio.py, library.py, hooks.py, asr.py, platform_win.py,
                         pipeline.py, demo.py, live_demo.py)
rules/games/             built-in game rules (learn-to-code-rpg.json, your-turn-to-die.json are the verified ones)
manifest/                schema/v1.json, examples/, validate.py (schema + semantic checks)
scripts/fetch_models.py  downloads Kokoro weights and installs the Argos en->zh package
scripts/build_release.py builds dist/JaL10n-v<version>.zip + SHA256SUMS.txt (used by the Release workflow)
scripts/build_installer.py + scripts/installer/Setup.cs  compiles dist/JaL10n-v<version>-Setup.exe with the
                         system .NET Framework csc.exe and appends its SHA-256 to SHA256SUMS.txt
setup_windows.cmd · run_launcher.cmd · run_demo.cmd
docs/                    PROJECT_CHARTER.zh.md, TECH_STACK.md, FAQ.md, index.html (GitHub Pages), verification/, media/
tests/                   108 unit tests (no GPU / models / network needed)
.github/                 CI (ruff + 108 tests + validate all rules), Release workflow (on v* tags: zip + Setup.exe),
                         Dependabot, PR template, issue templates (bug / feature / game rule request)
CHANGELOG.md · ROADMAP.md · SECURITY.md · CODE_OF_CONDUCT.md · CONTRIBUTING.md · pyproject.toml · .gitattributes
LICENSE (MIT) · THIRD_PARTY_NOTICES.md
```

## Known limitations

- Real-game coverage is thin: only Learn to Code RPG (Ren'Py, 1739×978 window) and Your Turn To Die
  (RPG Maker MV / NW.js, 816×624 window) are verified end-to-end; at 24 px the latter's OCR occasionally loses
  spaces or misreads letters; Unity, Unreal, other resolutions and dynamic dialogue boxes are untested; example
  rules are still drafts. Ib (RPG Maker 2000, 640×480, 15 px pixel font) was measured but its OCR errors make
  the translation unusable, so its rule is not shipped; Beneath a Steel Sky (ScummVM) never reached a stable
  subtitled dialogue in testing, so no rule was written.
- The installer still needs Python on the machine: `JaL10n-v0.4.0-Setup.exe` is a bootstrapper (source files,
  shortcuts, uninstall entry, optional first-time setup) and does **not** bundle a Python runtime, wheels or models;
  a Python-bundled offline installer is on the [roadmap](ROADMAP.md).
- Hotkeys are rebindable in the launcher (defaults `Ctrl+Alt+G/O/H/R`); a chord taken by another program is reported
  in the log and must be changed there. `--no-hotkeys` disables them all.
- The history window is topmost and can cover part of the game; hide it with `Ctrl+Alt+H` or drag it.
- Window following covers move / resize / minimise; dragging across monitors or switching game resolution / DPI may
  still need a stop and restart.
- Rule sync talks to `api.github.com` / `raw.githubusercontent.com` (uses the Windows proxy settings, no mirrors);
  only `rules/games/` is synced, and a rule with the same slug as an official one is updated from upstream.
- Speaker detection is rule-driven (name box + regex); games without a name box get one default voice.
- Translation quality is Argos offline NMT (occasional dropped words); glossary helps with names, not grammar.
- Audio transcription (ASR) capture side (WASAPI loopback + VAD) is not implemented; hooks only reach the
  transport layer (clipboard + in-process queue), Textractor bridging is not done.
- Windows only; measured only on an RTX 4090 (mid-range GPUs untested).

## Contributing & community

- No code needed to contribute: a game rule (`rules/games/<slug>.json`) is the most valuable PR — see
  [CONTRIBUTING.md](CONTRIBUTING.md).
- Bugs / ideas / new game requests: use the [issue templates](https://github.com/wangsheng1991/jal10n/issues/new/choose).
- Security issues: follow [SECURITY.md](SECURITY.md) (private report), please don't open a public issue.
- Code of conduct: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) (Contributor Covenant 2.1).
- [CHANGELOG.md](CHANGELOG.md) · [ROADMAP.md](ROADMAP.md) · [docs/FAQ.md](docs/FAQ.md) (Chinese).

## License

Code: [MIT](LICENSE). Third-party components and models: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
LearnToCodeRPG is used as a test subject only (BSD-3-Clause); the repository ships rule coordinates and
glossary for it, no game assets. The Your Turn To Die English freeware release is used as a test subject
only; only coordinates, regexes, glossary entries and voice mappings are shipped.
