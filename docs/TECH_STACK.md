# 技术栈落地方案（已实现的部分 + 后续选型）

面向 Windows 10/11 x64 单机游戏。原则：**默认全离线**，云端只有规则库（manifest）一种可选同步；
任何需要 API Key 的能力只能作为 A/B 对照，不作为默认路径。

## 1. 组件选型总表

| 层 | 选型（默认） | 备选 | 状态 | 选型理由与实测 |
|---|---|---|---|---|
| 截屏 | Win32 `BitBlt`（`mss`） | DXGI Desktop Duplication / Windows.Graphics.Capture | ✅ 已用 | 13–18 ms/帧@1280×720；DXGI 是为独占全屏与更高帧率准备的升级路径，接口保持 `Rect → PIL.Image` 不变 |
| 文本捕获 A（钩子） | Textractor / VNRHook | 原生注入 + 内联钩子 | ✅ 传输层（桥接未做） | 延迟 <1 ms，零 OCR 误差；对应 manifest `hook.profiles`；`app/hooks.py` 已实现剪贴板监听（去重）+ 进程内 `HookQueue`，实时循环 `--hook` 路径 0 次 OCR；真实 Textractor 进程桥接与实测待做 |
| 文本捕获 B（视觉 OCR） | RapidOCR（PP-OCRv4 ONNX，CUDA EP） | Windows.Media.Ocr（更快，~30 ms，需验字体鲁棒性）；PaddleOCR | ✅ 已用 | GPU 热态 **153 ms**，CPU 1191 ms；CUDA 需 cuBLAS 12 + cuDNN 9 |
| 文本捕获 C（语音听译） | faster-whisper small（CT2，CUDA） | SenseVoice-small（int8，ONNX）；Whisper.cpp | 🔶 识别端已用 | `app/asr.py` 已用 faster-whisper 校验配音可懂度（CER 0.073，7.6 s 音频二次运行 291 ms）；还差 WASAPI loopback 抓游戏音频 + VAD 门控 |
| 翻译 | Argos Translate（CTranslate2） | NLLB-200-distilled-600M / Qwen3-1.7B-4B（量化） | ✅ 已用 Argos | 纯离线、en→zh 模型约 100 MB；一段 26 词台词未命中缓存 **167 ms**；DeepSeek 仅作 A/B（一次往返 ~576 ms 且破坏零云端承诺） |
| 术语表 | 全大写字母占位符 + 译后还原 | — | ✅ 已用 | Argos 会把直接嵌入的"尼弗迦德"吃掉，但原样保留 `XYZQ` 这类占位符；占位符由术语 md5 生成，稳定可缓存 |
| 覆盖渲染 | Tk 分层窗 + `-transparentcolor` 色键 | DirectComposition / ImGui 独立进程 | ✅ 已用 | 实测可行；色键半透明边缘略硬，正式版换 DirectComposition 做逐像素 alpha |
| 覆盖窗行为 | `WS_EX_TRANSPARENT`（点击穿透）+ `WDA_EXCLUDEFROMCAPTURE`（截屏自排除） | — | ✅ 已用 | 本机实测：加自排除后 `mss` 截到的是窗口后面的桌面，否则 OCR 会读到自己的译文陷入死循环 |
| 说话人识别 | 名字行区域 + manifest 正则；立绘框留给视觉特征 | — | ✅ 名字行（已实机） | `speakers.region` + `speakers.patterns`（命名组 `speaker`）；`live.py::_split_speaker_lines` 在 OCR 行进入分组前按名字框中心 + 正则把名字行拆出，实机 `Interviewer` 正确识别、无名牌旁白走 `*` |
| TTS | Kokoro-82M（ONNX，v1.0 权重）+ `misaki[zh]` 音素化 | Supertonic 3；Fish-Speech；GPT-SoVITS（角色克隆） | ✅ 已用 | 词表覆盖 misaki zh 音素 100%；GPU 热态首句 24 字 **343 ms**、整段 7.6 s 音频 681 ms；manifest `voices[].voice` → `app/tts.py` 音色目录 |
| 游戏库扫描 | Steam（`libraryfolders.vdf` + `appmanifest_*.acf`）、Epic（`.item`）、GOG（`goggame-*.info`）、独立文件夹 | — | ✅ 已用（本机无平台，合成库测试 6 项） | 纯只读、零依赖；Steam 用自写 KeyValues 解析器；主 exe 按 manifest 声明名 → 最大非安装器 exe 启发 |
| 外壳 | Tk 桌面启动器（`app/launcher.py`，纯标准库 + 现有依赖） | Tauri（Rust）+ Python 引擎 sidecar / C# WinUI | ✅ 已用（MVP） | 规则列表 + 游戏扫描结果 + 一键开启/停止 + 模态框选（`region_picker.py`）+ 导出规则草稿；引擎是独立 Python 包，PyInstaller/嵌入式 Python 均可打包，**安装包与托盘未做** |

许可提示：Argos Translate 为 MIT，Argos 模型与 RapidOCR 内置的 PP-OCR 模型、Kokoro 权重各自带许可条款，逐项见仓库根目录 `THIRD_PARTY_NOTICES.md`。

## 2. 一帧的生命周期与延迟预算

```
capture(14ms) → crop(0) → OCR(153ms) → 分组(2ms) → 翻译(167ms 冷 / 0ms 缓存)
             → 排版+取底板色(28ms) → overlay 绘制(5ms)
```

| 场景 | 实测（4090） | v0.1 目标 | 中端卡（3060/4060）预估 |
|---|---|---|---|
| 完整一帧（冷翻译） | 204–424 ms | < 600 ms | 需补测；OCR 预计 250–400 ms |
| 新台词（未命中缓存） | 424 ms | < 600 ms | 600–800 ms，接近上限 |
| 重复台词（命中缓存） | ~40 ms 级（仅 OCR+排版） | — | 同左 |

把预算压回 600 ms 以内的手段，按性价比排序：

1. **只 OCR 变化区域**：先做帧差/直方图变化检测，字幕没变就不 OCR（绝大多数时间）。
2. **行级差分翻译**：段落里只翻译新增/变化的行，命中缓存的行 0 ms。
3. **翻译与渲染流水线化**：段落拆句后逐句送出，第一句译完就渲染，不等全段。
4. **中端卡降 OCR 分辨率**：对话区域裁到 1.0× 或 0.75× 缩放，实测文本行高 ≥24 px 时可读性足够。
5. **钩子优先**：命中钩子的游戏完全绕过 OCR，延迟只剩翻译 + 渲染。

TTS 首字预算（Phase 2 目标 ≤0.5 s）：分句送 TTS，按 20–30 ms 音频块流式播放；首包时间取决于模型，Kokoro-82M 在 4090 上需实测后再写死指标。

### TTS 实测（Kokoro-82M v1.0，4090，CUDA，24 kHz 单声道）

| 指标 | 数值 |
|---|---|
| 首句（24 字）→ 首个音频块（热态） | **343 ms** |
| 整段（2 句，7.6 s 音频）合成完成 | 681 ms（RTF ≈ 0.09） |
| 冷启动后第一次合成 | ≈ 970 ms（含 CUDA kernel 预热；产品里应在启动时预热） |
| 音色区分 | `zh_male_deep_01` / `zh_female_young_01` / `zh_female_child_01` 同一句产出不同音频（时长 2.22 / 2.15 / 2.47 s，哈希互异） |
| 说话人路由 | manifest `voices[]` 中精确匹配优先，其次 `*`，最后目录默认；未知 voice id 回退到默认并标注 `catalog-default` |

接入要点（都是踩出来的）：

- **中文要自己音素化**：kokoro-onnx 0.6.1 的分词只走 espeak（无 `zh`）；`misaki[zh]` 的 `ZHG2P` 产出的音素在 Kokoro v1.0 词表中的覆盖率实测 100%，用 `create(..., is_phonemes=True, lang="zh")` 即可。
- **provider 强制指定**：kokoro-onnx 会把 TensorRT 排在 provider 列表首位，缺 `nvinfer` 时整段回落 CPU 且只打一条 warning；设 `ONNX_PROVIDER=CUDAExecutionProvider` 并复用同一套 cuBLAS/cuDNN 预加载。
- **权重**：`kokoro-v1.0.onnx`（311 MB）+ `voices-v1.0.bin`（27 MB），来自 `github.com/thewh1teagle/kokoro-onnx` releases `model-files-v1.0`；`scripts/fetch_models.py` 下载到 `~/.jal10n/models/kokoro/`（`GAMEL10N_KOKORO_DIR` 可覆盖，仓库 `models/kokoro/` 也会被查找）。
- **中文音色**：`zf_xiaobei/xiaoni/xiaoxiao/xiaoyi`、`zm_yunjian/yunxi/yunxia/yunyang` 共 8 个，映射到 manifest 的 `zh_*_01` 目录（`app/tts.py::VOICE_CATALOGUS`）。

### 实时循环（`app/live.py` + `app/audio.py`）

线程模型：**UI 线程**（Tk 主循环，15 ms 排空覆盖队列）‖ **live-loop 线程**（截屏→帧差→OCR→翻译→排版，把 RenderItem 放进队列）‖ **tts-worker 线程**（逐句合成→`player.submit`）‖ **audio-player 线程**（`sounddevice.OutputStream` 顺序写块）。

| 机制 | 取值 | 依据（实测） |
|---|---|---|
| 帧签名 | 160×40 灰度缩略，逐像素阈值 15 | 换行变化 2.9%、空→有 6.3%、未变 0%，阈值 1% 有 3 倍余量；每次 0.47 ms |
| 稳定确认 | 相对 `pending_sig` 的变化 < 0.05%（`stable_threshold=0.0005`）并连续 2 次轮询成立 | 实机 Ren'Py 打字机每 80 ms 只多 1–2 个字符（签名变化约 0.3%），若沿用 1% 变化阈值当稳定门槛会反复 OCR 半截台词；拆出独立门槛后 4 句台词 = 4 次 OCR；代价约 80 ms |
| 首帧 | `prev_sig` 从全零起步而不是跳过第一帧 | 会话开始时屏幕上已有的那句台词也立即翻译（实机第 1 句） |
| 播放 | 按设备默认采样率线性重采样（虚拟声卡 44.1 kHz，模型 24 kHz） | 避免 PortAudio 拒绝 24 kHz 共享模式；无设备时静音 sink，计时口径不变 |
| 流式 | 翻译按句/按 24 字从句切分，第一块合成完立即送播 | 首块在队列空闲时 0.8 ms 内进入流 |

实测（4090，3 句台词 + 1 次清屏）：

- 视觉路径（最近一次 176 次轮询，OCR 只跑 4 次，97% 轮询只做 15 ms 截屏+帧差）：检测→上屏 580–804 ms（第 2–3 句）；检测→首音频块 908–1094 ms；首句 TTS 290–327 ms。
- 钩子路径（`--hook`，252 次轮询，0 次 OCR）：台词→上屏本地步骤 0.1 ms（缓存命中），含 80 ms 轮询间隔 96–137 ms；台词→首音频块 344–432 ms（缓存命中）/ 505–529 ms（翻译未命中）。
- **ROI 帧差门控**：记住上一帧文字框（各边外扩裁剪区宽/高的 15%），框内变化 ≥1% 触发；仅框外变化需 ≥3 倍阈值（3%）才触发，用来压掉对话区外的 HUD/光标闪烁（`_roi_changed` / `_remember_text_roi`，单元测试 7 项）。
- **ASR 可懂度校验**：`app/asr.py` 用 faster-whisper small CUDA 转写合成的 7.6 s 中文音频，对比源文本 CER 0.073；首次 566 ms、二次 291 ms（模型已驻留）。这是 Phase 4 听译的识别端，采集端未做。

已知边界：① 对话区域**内部**若有闪烁的 HUD/光标仍会触发，还需要"稳定确认通过后再比对 OCR 文本"；ROI 门控只解决框外变化；
② 音频队列是串行的，长台词播放期间下一句的"首块延迟"会变成排队时间（`chunks[].wait_ms` 记录的就是这个）；
③ 说话人不在 manifest `voices[]` 里时走 `*` 通配，性别可能不符（演示里 "Chief Engineer Mara" 落到了男声），后续需要立绘/名字性别启发或人工配置；
④ 剪贴板钩子依赖全局剪贴板（会与用户复制操作互相干扰，正式 Textractor 桥接应走进程间管道而非剪贴板），且尚未在真实钩子工具上端到端验证。

### 真实游戏实测（桌面启动器 + Learn to Code RPG，2026-12-15）

环境：Ren'Py 8.6.2 官方 SDK 跑 freeCodeCamp/LearnToCodeRPG 源码包，窗口化客户区 1739×978，RTX 4090；
规则 `rules/games/learn-to-code-rpg.json`（OCR 优先，名字框在对话区左上 22%×5.6%）。原始快照与逐句数据见
`docs/verification/README.md`。

- 两次干净运行（4 句台词，启动器位于游戏后面不遮挡）：OCR 230–544 ms、Argos 43–84 ms、排版 9–22 ms、
  **检测→上屏 430–788 ms**、**检测→首句语音 698–1017 ms**、TTS 首块 229–289 ms；`ocr_runs = 4`，`tts_jobs = 4`。

### 真实游戏实测 2（桌面启动器 + Your Turn To Die，2026-12-15）

环境：Nankidai「Your Turn To Die」英文免费发布版（RPG Maker MV，NW.js/Electron `Game.exe`，x86），窗口化客户区
816×624，RTX 4090；规则 `rules/games/your-turn-to-die.json`（OCR 优先；对话区从名字框顶部 y=0.596 到框底，含子区域
`speaker`、两个 `exclude` 死区、术语表与音色路由）。原始快照与逐句数据见 `docs/verification/README.md`。

- 一次干净运行（5 句台词，Joe×3 / Sara×2，名字框全部识别正确）：OCR 140–452 ms、Argos 35–149 ms、
  **检测→上屏 331–623 ms**、**检测→首句语音 574–843 ms**、TTS 首块 131–334 ms；`ocr_runs = 8`、`tts_jobs = 5`。
- 新机制 **`region.exclude` 死区**：游戏在对话框左下角常驻画一个半透明的「Data」存档按钮，右侧画选项框；二者都在对话区
  内、每帧都会被 OCR 扫出来（`Data` / `L` / 选项文字）。规则在区域上声明 `exclude: [{x,y,w,h}]`（客户区归一化），
  `app/live.py::filter_excluded` 在 OCR 后按行框中心丢弃落在死区里的行，避免它们变成正文或额外译文（单元测试 3 项）。
- 边界：该作字号只有 24 px，PP-OCR 偶尔把行框切碎/粘连（漏空格、`I`→`T`/`V`），译文随之变差；探索画面中落在对话区
  内的 UI 文字（如 "Move"）会被当成一句台词一次。这两点属于 OCR 分辨率与"规则只描述区域、不描述场景状态"的通用限制。
- 同一套启动器还试过 Ib（RPG Maker 2000，640×480，15 px 像素字）：区域几何可测量，但 OCR 错字率过高、译文不可用，
  规则未纳入仓库；Beneath a Steel Sky（ScummVM 960×720）未能稳定走到带字幕的对话，未做规则。

启动器的几个实现要点（都是真机上定下来的）：

- **不最小化**：Tk 主窗一旦 withdraw/iconify，挂在它下面的覆盖 Toplevel 会被一起隐藏。一键开启后启动器只做
  `topmost=False → lower() → restore_window(game)`，把游戏切回前台。
- **停止/还原**：停 live 线程、关播放器、清空并销毁覆盖窗、恢复按钮；可选 `--session-json` 写快照（验收用）。
- **证明截图**：`--proof` 只在这 120 ms 内 `capture_visible(True)`；副作用是这段时间内实时循环可能多 OCR 一次
  覆盖层自己的中文，因此它只是诊断开关，正式测量会话不带 `--proof`。
- **录制界面**：启动器在游戏后面时，`PrintWindow(hwnd, PW_RENDERFULLCONTENT)` 仍能拿到完整界面（演示视频即此法）。
- **规则草稿**：`rules.py` 把框选结果夹取进对话区（名字框必须落在对话区内）、对话区移动即重置说话人规则，
  导出前跑 `validate_game_doc`（jsonschema + `manifest/validate.py` 语义检查），`channel` 只能写 `stable`/`beta`。

### v0.3 交互层实测（2026-12-16：全局快捷键 / 对话历史 / 覆盖层显隐 / 重译）

- **快捷键**：`app/hotkeys.py` 用 Win32 `RegisterHotKey(None, id, mods | MOD_NOREPEAT, vk)` 在独立的守护线程里注册，
  `hWnd = NULL` 让 `WM_HOTKEY` 投递到该线程自己的消息队列（`GetMessageW` 循环），因此不需要隐藏窗口类或 WndProc 回调；
  停止时 `PostThreadMessageW(tid, WM_QUIT)` 并 `UnregisterHotKey`。回调只做 `ui_queue.put(("hotkey", action))`，
  Tk 的控件操作仍然全部在主线程（`_drain_events` 每 30 ms 处理）。默认键：`Ctrl+Alt+G/O/H/R`；
  被其它程序占用时 `RegisterHotKey` 返回 0，启动器日志列出失败项；`--no-hotkeys` 整体关闭。
  `parse_hotkey` / `format_hotkey` 是纯函数（单测不碰 Win32）。
- **对话历史**：`app/history.py` 的 `HistoryWindow(tk.Toplevel)` + `ttk.Treeview`（clam 主题、深色配色、`topmost`），
  `format_utterance_row()` 是纯函数（单测覆盖）。启动器在 `_tick` 里把新 Utterance 追加到 `_history_utts` 并喂给已打开的窗口；
  新会话开始时清空。双击一行复制译文到剪贴板。
- **覆盖层显隐**：`Overlay.render()` 总是缓存 `_last_items`；`hidden=True` 时只清空画布不绘制；`set_hidden(False)` 立即用缓存重绘
  （不重新 OCR / 翻译）。`clear()`（对话区变空）同时丢弃缓存，避免恢复时画出旧句子。
- **重译当前句**：`LiveSession.request_retranslate()` 只设置 `threading.Event`；live 线程下一轮轮询看到事件后清掉事件、
  重置帧签名/稳定确认/`_last_key`（钩子路径同时清 `_last_hook_key`），走一遍完整的抓帧→稳定确认→OCR→翻译→覆盖→TTS。
  实测第 2 次处理同一句时翻译 0 ms（缓存命中）、OCR ~300 ms、上屏 444–457 ms、首音频 650–800 ms。
- **忽略正则**：`region.ignore` 在 `exclude` 之后、分组之前用 `filter_ignored()` 过滤 OCR 行（`re.search` 命中整行即丢）；
  钩子文本同样检查；非法正则运行时跳过、`validate.py` 告警。运行统计新增 `ignored_lines`。
- **实测（2026-12-16）**：Learn to Code RPG 4 条记录（3 句 + 1 次重译）`polls 160 · changed 25 · ocr_runs 4 · tts_jobs 4`，
  上屏 693–832 ms、首音频 935–1066 ms；`Ctrl+Alt+G` 停止后 1.1 s 重新开启并翻译当前句（上屏 766 ms）。
  YTTD 6 条记录（5 句 + 1 次重译）`polls 181 · changed 14 · ocr_runs 6 · tts_jobs 6`。记录见
  `docs/verification/2026-12-16_v03_hotkeys_history.md`。
- **验证方法的一个坑**：`PrintWindow(PW_RENDERFULLCONTENT)` 对带 `-transparentcolor` 的分层覆盖窗只返回单色，
  所以覆盖层显隐是借启动器 `--proof`（临时放开 `WDA_EXCLUDEFROMCAPTURE` 120 ms）截图对照验证的。

### v0.4 实测（2026-12-17：跟随窗口 / 自定义快捷键 / 规则同步 / 模型自检 / 安装程序）

- **窗口几何跟踪**：没有可用的「窗口移动 / 缩放」事件，`LiveSession._run` 每轮轮询（80 ms）直接读
  `client_rect(hwnd)`（内部 `IsIconic` + `GetClientRect` + `ClientToScreen`）；与上一轮矩形相同则零开销，
  变化才 `geometry_events += 1` 并 `ui_queue.put(("geometry", crect))`。变大 / 变小（宽或高变化）时 `_run` 返回 `True`
  让外层重置识别状态（帧签名、稳定确认、`_last_key`、`_text_roi=None`），下一轮按新尺寸重新截屏、OCR；
  只移动时覆盖层 `set_rect` 直接重绘缓存（`_last_items`），不重新识别。窗口最小化（`client_rect` 抛 `RuntimeError`）
  只发一次 `("geometry_min", True)` 并空转，恢复后发 `False` 并重置状态；覆盖窗 `withdraw()` / `deiconify()` +
  重设 `overrideredirect` 几何 + `_click_through()`；`render()` 在 `minimized` 时仅缓存不绘制。
- **实测数字**（Your Turn To Die，真窗口）：窗口从 (320,150) 移动 (+140,+110) → 覆盖层矩形与游戏客户区
  **delta 0**（`v04_proof_moved.png` 中文仍原位）；最小化后可见分层覆盖窗 0 个，恢复后 1 个；
  缩放 1084×781 → 816×624 → 1184×811（`MoveWindow`）→ 覆盖层同步为 816×624 与 1184×811，
  `geometry_events 2`，三次 `--proof` 截图的像素尺寸与客户区逐一相等；会话统计 `polls 186 · changed 10 · ocr_runs 3`。
- **配置与快捷键**：`app/config.py` 的 `sanitize_config` 是纯函数（单测覆盖）：四个动作逐个 `parse_hotkey`→
  `format_hotkey`，非法 / 重复回退 `DEFAULT_HOTKEYS[action]` 并给中文告警；`overlay` 只保留
  `max_font_px` 10..72、`padding_px` 0..40；写入用 `write_bytes`（LF、原子 `.tmp` 替换），
  测试断言文件里无 `\r\n`。`merged_overlay_style(game_style, user_cfg)` 先复制规则样式，只覆盖用户显式写出的键。
  `SettingsWindow` 的 `validate_entries` 也是纯函数；真实 Tk 冒烟：非法 `xyz` → 红字报错、窗口不关、不回调；
  重复 → 报错；`alt + ctrl + t` → 规范化为 `Ctrl+Alt+T` 并保存。实机自定义 `Ctrl+Alt+F9/F10/F11/F12` 后
  默认键 `Ctrl+Alt+G` 失效、四个新键逐一生效（含 F11 开 / 关历史、F12 重译缓存命中、F9 停止立即写会话快照）；
  单独测 `HotkeyManager` 连续 5 次自定义组合全部送达。
- **规则同步**：`app/rules_sync.py` 只用标准库 `urllib`（`default_fetch` 可注入，单测用 FakeFetch）。
  `GET api.github.com/repos/wangsheng1991/jal10n/contents/rules/games?ref=main` → 取 `.json` 项 →
  逐个下载 raw → 要求恰好 1 个 game、`id` 符合 `^[a-z0-9][a-z0-9._-]{0,63}:[a-z0-9][a-z0-9._-]{0,63}$`、
  过 `validate_game_doc` → 写 `~/.jal10n/rules/<冒号后>.json`（带 `$schema`、`schema_version: 1`）；
  单条失败只计入 `skipped` 并记录原因，列表拉取失败 / 空列表抛 `SyncError`。真实网络：
  首次 `新增 2`，再跑 `未变 2`；启动器 `--sync-rules` 在全新 `GAMEL10N_HOME` 下写入两份规则、日志与状态栏同步更新。
- **模型自检**：`app/preflight.py` 检查 `~/.jal10n/models/kokoro/` 下 `kokoro-v1.0.onnx`（300 MB）与
  `voices-v1.0.bin`（20 MB）是否存在，以及 `argostranslate` 里是否装了 en→zh 包（首次 `import argostranslate`
  约 3.5 s，所以在启动器里放后台线程 + `after(250)`，不在 Tk 主线程里调）。缺失 → 窗口底部 `side="bottom"`
  提示条（实测 y=677 h=50）+ 琥珀色按钮，点按钮在新控制台窗口起 `scripts/fetch_models.py` 并等待结束后复检。
  用 `GAMEL10N_KOKORO_DIR` 指向不存在目录验证了提示条与日志；恢复后日志「离线模型自检通过」。
- **对话历史导出**：`format_transcript(utts)` 纯函数（`[i] Speaker: src` + 4 空格缩进 `→ zh`，块间空行，末尾换行）；
  真实 Tk 写入 104 字节：UTF-8 BOM + CRLF，记事本直接打开不乱码。
- **安装程序**：`scripts/installer/Setup.cs`（WinForms，**C# 5 语法**）+ `scripts/build_installer.py`，
  编译命令：`csc /nologo /noconfig /target:winexe /optimize+ /codepage:65001 /out:…Setup.exe
  /resource:…zip,JaL10nPayload.zip /r:System.dll System.Core.dll System.Drawing.dll System.Windows.Forms.dll
  System.IO.Compression.dll System.IO.Compression.FileSystem.dll Setup.cs`；版本号用 `@@VERSION@@` 文本替换，
  编译后把 exe 的 SHA-256 追加并去重进 `SHA256SUMS.txt`。C# 侧：`Assembly.GetManifestResourceStream` 读内嵌 zip，
  `ZipArchive` 逐项解压并剥掉顶层目录、拒绝 `..` / 空段；`BackgroundWorker` 报进度；快捷方式通过反射
  `WScript.Shell.CreateShortcut`（`TargetPath = <dir>\run_launcher.cmd`）；卸载项写
  `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\JaL10n`；静默模式 `/S [/DIR=…]` 只解压并写 `uninstall.cmd`
  （错误写 `%TEMP%\JaL10n-setup-error.txt`，退出码 1）。
  **端到端实测**（`v04_installer_test.py`，ctypes `SendMessage` 跨进程驱动 WinForms 控件）：静默安装约 0.2 s，
  解压 100 个文件 = zip 内 99 个（逐文件 SHA-256 与 zip 完全一致）+ 生成的 `uninstall.cmd`；GUI 安装（`WM_SETTEXT`
  改目录、`BM_CLICK` 取消勾选首次设置、`BM_CLICK` 开始安装 → 完成）后文件齐全、桌面与开始菜单 `.lnk` 存在、
  注册表 4 个值正确；`uninstall.cmd` 退出 0，约 2 s 后安装目录与 `%TEMP%\JaL10n-uninstall.cmd` 都消失、
  两个快捷方式与注册表项全部清除。
- **验证方法上的坑**：
  - 安装程序图形界面是 WinForms：`GetWindowText` 跨进程读不到控件文字，要用 `SendMessageW(WM_GETTEXT)`；
    `BM_GETCHECK` 对 WinForms CheckBox 恒为 0（不可靠），改看截图确认勾选状态；`WM_SETTEXT` 的字符串缓冲区
    必须先 `create_unicode_buffer` 保活再传地址（临时 `c_wchar_p` 会被回收成乱码）。
  - 卸载脚本初版用 `start "" /min cmd /c "… rmdir /s /q \"%DIR%\""`：cmd 不认 `\"` 转义，引号解析坏导致目录没删；
    改写成 `%TEMP%` 临时批处理。`start "" xxx.cmd` 会以 `cmd /K` 打开（窗口不关且继承父管道句柄，调用方会一直等），
    必须 `start "" /min cmd /c "%HELPER%"`。
  - 驱动脚本在实时会话中途对「对话历史」窗口做 `PrintWindow`，会让之后的热键动作看起来「没生效」；
    不在会话中截那个窗口重跑，四个热键全部正常——这是驱动脚本的假象，不是产品问题。
  - 无头 Chrome 在 Windows 上会把窗口最小宽度钳到 500 px，验证 390 px 移动端布局要用 390 px 宽的 iframe 包一层，
    并加 `--virtual-time-budget` 等入场动画结束。
- **启动器状态栏裁切**：日志框 `tk.Text` 默认 `height=24` 让窗口 requested height 达 848 > 固定 760，
  `pack` 在后的状态栏被裁掉；改 `height=12`，状态栏 / 模型提示条用 `side="bottom"` 先于主体 `pack`。

## 3. 覆盖渲染的技术取舍

- **窗口必须是无边框窗口化**：独占全屏由 DWM bypass 接管，分层窗不可见。产品在启动时检测 `display_mode`，非 borderless 时给出一次性提示（manifest `capture.display_mode` 记录已验证的模式）。
- **截屏自排除是硬要求**：`SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)`。本机 Windows 11 + `mss` 实测生效（加排除后取到的像素是桌面背景色 `(254,254,254)`，未加是窗口红色 `(255,0,0)`）。
- **点击穿透**：`WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE`，鼠标全部留给游戏。
- **DPI**：进程启动即 `SetProcessDpiAwareness(2)`（Per-Monitor V2），否则 125%/150% 缩放下客户区坐标和覆盖层错位。
- **底板取色**：在文本盒外扩 6 px 的环上取中位 RGB（过滤近黑近白）。棋盘格/花纹背景时中位数会取到脏色，正式版应对环内做众数聚类，失败则回退到 `solid_color`。
- **字体与折行**：微软雅黑（`msyh.ttc`），按原文本行高拟合字号，按像素宽度逐字折行（中文无空格，Tk 的 `width=` 不折行）。
- **启动器与覆盖层的主从关系**：覆盖窗是启动器 Tk 主窗的 `Toplevel`，主窗被最小化/隐藏时子窗也会被隐藏；
  因此「一键开启」后的让位是 `lower()` 启动器并把游戏窗口切回前台，而不是最小化自己。

## 4. 防作弊与合规边界（写进通过标准）

| 反作弊 | 策略 |
|---|---|
| 无 / 仅客户端 | 允许覆盖与钩子（如 Witcher 3、绝大多数单机 RPG） |
| 内核级（EAC/BattlEye/Vanguard 等） | **策略禁止**：`validate.py` 对 `kernel_level` 条目直接报 ERROR，客户端不启动覆盖 |

因此"不触发任何反作弊"这条验证标准应改写为：**在无内核反作弊的单机/常规启动器上不触发误报**；内核级游戏不在支持范围内。
此外，常驻注入钩子（Textractor）比纯截屏覆盖更容易触发启发式检测，默认 `hook_priority` 对未收录的游戏走 `ocr_first`。

## 5. 本机资产与环境坑

- VLM：本机 `G:\llava-ov25`（LLaVA-OneVision-2.5-4B，:8930）解码 10–12 tok/s，**不适合实时字幕**，只适合离线做术语抽取/角色标注的辅助工具。
- OCR GPU：`onnxruntime-gpu==1.22.0`（CUDA 12）需要 `cublasLt64_12.dll` + `cudnn64_9.dll`；`app/ocr_engine.py` 的查找顺序是
  `GAMEL10N_CUDA_LIB` → `~/.jal10n/cuda_lib/` → 当前环境 CUDA 版 torch 的 `lib` 目录 → `%CUDA_PATH%\bin`
  （`ctypes.WinDLL` 预加载 + `os.add_dll_directory`）。装 `onnxruntime-gpu>=1.31` 会要求 CUDA 13，直接回落 CPU。
  开发机上 `~/.jal10n/cuda_lib` 与 `~/.jal10n/models/kokoro` 是指向共享 venv 资产的目录联接。
- 判定 GPU 是否生效：读 `detector.infer.session.get_providers()`，不要相信构造参数。
- 控制台是 GBK：所有输出统一 `PYTHONIOENCODING=utf-8`，或落盘成 UTF-8 文件再读。
