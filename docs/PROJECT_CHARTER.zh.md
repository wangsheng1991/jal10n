# 项目立项书（Project Charter）

> 游戏原位 AI 汉化与配音启动器 · 含对标项目拆解、功能融合蓝图与验证方法
> 版本：2026-12-15（v0.2：桌面启动器 + 实机验证 + 开源化就绪）

## 一、核心对标项目分析与功能借鉴（Benchmark Analysis）

本项目采用"双维度对标"：**产品架构与增长模式对标 RHI**，**核心业务功能吸收并超越 GitHub 上 4 款顶尖开源翻译工具**。

| 对标项目 | 项目定位 | 直接吸收的功能 | 它的致命痛点（我们的降维打击点） |
|---|---|---|---|
| **RHI** (ReShade HDR Installer)（架构与增长标杆） | PC 游戏画质模组一站式管理器 | 1. 自动扫描 8 大游戏平台（Steam/Epic/GOG/Xbox 等）<br>2. "一键 Tune / 一键完美还原"无痛体验<br>3. 云端 `manifest.json` 规则库（社区 PR 维护）<br>4. CLI 与 MCP 接口（可被 AI 助手调用） | 只管画质（HDR/DLSS/ReShade），不涉及语言翻译与配音 |
| **RSTGameTranslation**（实时视觉与音频流标杆） | 屏幕 OCR + 原位覆盖 + 游戏语音转译 | 1. 原位擦除并覆盖（In-place Overlay）：取背景色盖住原文，原位渲染母语<br>2. 游戏原生语音实时转译（Audio-to-Text）：过场无字幕也能听译 | 重度极客配置：自装 Ollama/LM Studio 或填云端 Key，无游戏库管理 |
| **LunaTranslator**（文本钩子与模拟器的巅峰） | 视觉小说 / GalGame 翻译器 | 1. 海量内存/文本钩子库：从进程内存毫秒级抓取纯文本，零误差<br>2. 模拟器（Switch/PSP/PS2）原生支持 | 上手门槛极高、设置极其繁杂，仅适合视觉小说硬核玩家，3A 泛用性差 |
| **OCR-Translator (GCT)**（离线零成本配音先锋） | 离线视觉翻译 + 神经语音合成 | 1. 全离线端侧流水线：本地 VLM 识别 + 本地轻量 TTS（Supertonic 3 / Kokoro），断网可用<br>2. 零 API 费用 | 每次换游戏手动框选区域，无法区分不同对话角色音色 |

## 二、项目背景（Project Background）

- **算力与端侧模型成熟**：2026 年，消费级显卡运行量化端侧视觉大模型与超低延迟神经语音模型已无压力，本地实时多模态推理全面普及。
- **游戏本地化供需严重失衡**：大量优质日系 RPG、欧美独立神作及新发售游戏缺乏官方中文及全语音配音，玩家只能苦等民间汉化组或忍受生硬机翻。
- **"RHI 式聚合"在翻译领域的缺位**：现有工具各有绝活（RST 的原位覆盖、Luna 的内存钩子、GCT 的离线配音），但都是"零散工具思维"——填 API Key、自己配本地模型、自己框选区域。尚无一款像 RHI 那样用"自动扫描游戏库 + 云端规则库 + 开箱即用内置引擎"解决所有问题的工具。

## 三、项目动机（Project Motivation）

- 打造"游戏本地化领域的 RHI"：融合 4 个标杆项目的核心能力，内置轻量化端侧推理引擎，下载即用、无 API Key、无手动框选。
- 实现"视听双重沉浸"的降维打击：字幕原位无感替换（In-place Overlay）+ 自动识别说话人并分配不同音色的端侧 TTS，让纯文字外语游戏拥有"母语全语音配音"。
- 建立"数据驱动 + 社区共建"的护城河：复刻 RHI 的 manifest.json 架构，把每款游戏的内存钩子地址、字幕固定区域、术语表（Glossary）与角色音色映射剥离到云端，吸引全球玩家共建。

## 四、吸纳对标项目后的功能蓝图（Feature Blueprint）

- **【RHI】全平台游戏扫描与一键生命周期管理**：自动扫描 Steam、Epic、GOG、Xbox 及本地独立游戏；【一键开启 AI 汉化配音】与【一键还原】，不修改游戏原始文件。
  - 边界说明：覆盖窗对内核级反作弊游戏按策略禁用（见 `docs/TECH_STACK.md` §4），"不改游戏文件"不等于"在所有反作弊下可用"。
- **【LunaTranslator】双模文本捕获引擎（钩子优先，视觉兜底）**：
  - 模式 A（极速钩子）：规则库收录了该游戏的内存/文本钩子时，毫秒级提取原生文本（支持 PC 及 Switch/PS 模拟器）；
  - 模式 B（端侧视觉）：无钩子时调用内置量化端侧 OCR/VLM 识别对话与 UI 文本。
- **【RSTGameTranslation】沉浸式原位渲染 + 语音听译**：
  - 提取原文背景色平滑擦除，原位置渲染排版精美的母语字幕；
  - 内置轻量语音识别（Whisper/SenseVoice 量化版），过场动画纯语音实时翻译字幕。
- **【GCT & 超越】多角色智能分离 + 端侧情感配音**：
  - 自动识别对话框内的说话人名称或立绘特征，为不同 NPC 分配专属男女老少音色；
  - 内置超低延迟端侧 TTS，字幕出现后 0.5 秒内完成流式朗读。
- **【RHI】云端 manifest.json 规则库与术语表**：启动自动同步最新游戏配置（专属术语表防乱翻、字幕固定坐标框、角色音色表），支持软件内一键提交配置 PR。
  - 字段定义已落地：`manifest/schema/v1.json`，说明见 `manifest/README.md`。

## 五、预期结果与分阶段里程碑（Expected Outcomes）

| 阶段 | 核心交付物（对齐标杆功能） | 量化成功指标 |
|---|---|---|
| **Phase 1：MVP 原型**（第 1–2 周） | 发布 v0.1：RHI 式游戏库扫描 + 内置端侧视觉/文本捕获 + RST 式原位覆盖渲染（In-place Overlay），零 API Key 零配置 | 跑通 3 款无中文热门游戏的完整闭环；端到端翻译延迟 < 600 ms；显存占用 ≤ 1.5 GB |
| **Phase 2：配音引爆点**（第 3–4 周） | 发布 v0.3：集成 GCT 式离线神经 TTS，新增说话人自动识别与多角色音色分配，实现实时中文配音 | 2 条"原生外语 vs 一键中文配音 + 原位字幕"对比短视频；GitHub 首批 500+ Stars |
| **Phase 3：规则库飞轮**（第 2 个月） | 发布 v0.6：上线云端 `games_manifest.json`（术语表、固定识别坐标、角色音色映射）与软件内规则提交 | 沉淀 100+ 款热门游戏规则；收到首批社区 PR |
| **Phase 4：多语种与听译**（第 3 个月） | 发布 v1.0：过场动画纯语音听译（Audio-to-Text）、智能显存调度（与 DLSS/帧生成共存），扩展俄/西/葡/韩界面与输出 | GitHub 突破 2,000+ Stars；成为非英语玩家标配工具 |

## 六、验证方法（Validation Methods）

1. **端侧性能与兼容性基准测试（第 1 周）**
   - 方法：RTX 3060 / 4060 上同时运行 3A 游戏与本工具（OCR/翻译 + TTS 朗读）。
   - 标准：画面出现外语台词到听见母语配音首字 ≤ 0.8 秒；开启工具后游戏帧率损耗 ≤ 5%；在无内核反作弊的游戏与常规启动器上不触发误报。
2. **"零配置盲测"体验验证（第 2 周）**
   - 方法：邀请 10 名非技术背景玩家，在没有任何说明书的情况下用 v0.1 给一款纯英文游戏开启汉化。
   - 标准：80% 以上玩家能在 2 分钟内独立完成并看到正常渲染的原位中文字幕（直接验证是否超越 LunaTranslator 与 RST 的易用性）。
3. **病毒式传播与市场需求验证（第 4 周）**
   - 方法：挑选近期 Steam 热度高但无中文（或机翻差评）的新作，录制 15–20 秒"一键原位汉化 + 角色情感配音"对比视频，投放 B站、Reddit（r/pcgaming、r/JRPG）与 Discord。
   - 标准：评论区求下载链接与求适配的互动密度；单条视频带来 200+ 仓库访问或社群加入即视为强需求验证。
4. **社区规则库自增长验证（第 2 个月）**
   - 方法：公开 `games_manifest.json` 的术语表与角色音色 JSON 规范，观察自发贡献。
   - 标准：无官方刻意运营下，每周出现自发的规则 PR 或 Issue 配置分享，验证"RHI 式数据飞轮"跑通。

## 附：v0.1 垂直切片已在仓库中跑通的部分（2026-12-14）

- 已完成并实测：截屏 → 离线 OCR（GPU 约 150–180 ms）→ 术语表离线翻译（未命中缓存约 153–167 ms）→ 原位覆盖渲染（端到端热态约 200–230 ms，首帧约 420 ms），译后读回校验通过；规则库 schema v1 + 校验器。
- 已完成并实测（2026-12-15 追加）：Steam/Epic/GOG/独立文件夹游戏库扫描 + manifest 匹配（本机无平台，用合成 Steam 库做了 6 项单元测试）；Kokoro-82M 中文配音 + 说话人→音色路由（热态首句 24 字 343 ms，整段 7.6 s 音频 681 ms），"字幕出现 → 首句语音"约 0.55 s（4090 数据）；共 22 项单元测试通过。
- 已完成并实测（2026-12-15 再追加）：实时循环（帧差跳帧 98% 轮询不 OCR、稳定确认、覆盖队列 + TTS 队列 + 流式音频播放）；3 句台词实测：检测→上屏 560–618 ms，检测→首音频块 891–918 ms；单元测试 29 项通过。
- 已完成并实测（2026-12-15 第三批）：文本钩子传输层（`app/hooks.py`：剪贴板监听 + 进程内 HookQueue）、实时循环 `--hook` 快速路径（0 次 OCR，台词→首音频块 344–432 ms 缓存命中 / 505–529 ms 未命中）；ROI 帧差门控（只对文字框内变化敏感，框外需 3 倍变化量；视觉路径复测检测→上屏 580–804 ms、检测→首音频块 908–1094 ms）；Whisper small CUDA ASR 校验 Kokoro 配音，字错误率 CER 0.073（二次运行 291 ms / 7.6 s 音频）；单元测试 37 项通过。
- 已完成并实测（2026-12-15 第四批 · v0.2）：桌面启动器 `app/launcher.py`（规则列表 / 游戏扫描 / 一键开启·停止还原 / 框选对话区与说话人 / 导出规则草稿 / 日志与统计）+ `app/rules.py` + `app/region_picker.py`；说话人名字框拆行与独立稳定门槛（打字机不再误 OCR）；`scripts/fetch_models.py` 一键下载 Kokoro 权重与 Argos en→zh；实机验证 freeCodeCamp/LearnToCodeRPG（Ren'Py 8.6.2，窗口 1739×978，RTX 4090）：4 句台词 = 4 次 OCR，检测→上屏 430–788 ms、检测→首句语音 698–1017 ms，点名说话人音色路由与点击穿透通过（数据见 `docs/verification/`）；开源化文件（MIT LICENSE、THIRD_PARTY_NOTICES、CONTRIBUTING、CI、PR/Issue 模板、中英文 README、`docs/media` 截图与 43 秒实机演示视频）；单元测试 46 项通过。
- 已完成并实测（2026-12-15 第五批）：规则库新增第 2 款实机验证游戏 **Your Turn To Die**（RPG Maker MV / NW.js，816×624）`rules/games/your-turn-to-die.json`——对话区含名字框 + `speaker` 子区域 + 术语表 + 音色路由（Joe/Sara 全部正确），新增 **`region.exclude` 死区**机制（schema + `validate.py` 告警 + `app/live.py::filter_excluded` + 3 项单测）屏蔽常驻在对话框上的「Data」按钮与选项框；干净运行 5 句台词：OCR 140–452 ms、检测→上屏 331–623 ms、检测→首句语音 574–843 ms，`ocr_runs 8 / tts_jobs 5`（数据与原始 JSON 见 `docs/verification/`，截图 `docs/media/yttd_before.png` / `yttd_after.png`）；单元测试 49 项通过。Ib（RPG Maker 2000 像素字）与 Beneath a Steel Sky（ScummVM）探索后因 OCR 质量/无法稳定到对话未纳入规则库（记录在 `docs/verification/README.md`）。
- 已完成并实测（2026-12-16 第六批 · v0.3.0）：面向「常用工具该有的都有」的交互层迭代——**全局快捷键**（`app/hotkeys.py`，Win32 `RegisterHotKey` 独立消息线程；`Ctrl+Alt+G` 开始/停止、`Ctrl+Alt+O` 显隐覆盖层、`Ctrl+Alt+H` 对话历史、`Ctrl+Alt+R` 重译当前句；`--no-hotkeys` 可关）、**对话历史窗口**（`app/history.py`，序号/说话人/OCR 原文/中文译文/上屏延迟/音色，双击复制，工具栏按钮 + `--open-history`）、**覆盖层显隐**（`Overlay.set_hidden` 缓存重绘）、**`region.ignore` 忽略正则**（schema + `validate.py` 非法正则告警 + `filter_ignored`；YTTD 规则加入 `^Move$`）；两轮实机验证（Learn to Code RPG 3 句 + 1 次重译：`polls 160 · changed 25 · ocr_runs 4 · tts_jobs 4`，上屏 693–832 ms；YTTD 5 句 + 1 次重译：`ocr_runs 6 · tts_jobs 6`；`Ctrl+Alt+G` 停止后 1.1 s 用缓存引擎重新开启），`--proof` 截图对照验证 `Ctrl+Alt+O` 隐藏/恢复（`docs/media/yttd_overlay_shown.png` / `yttd_overlay_hidden.png`、`docs/media/history.png`、更新后的 `docs/media/launcher.png`）；仓库工程化：`CHANGELOG.md`、`ROADMAP.md`、`SECURITY.md`、`CODE_OF_CONDUCT.md`、`docs/FAQ.md`、`.gitattributes`、`pyproject.toml`（ruff，CI 加 lint）、Dependabot、Issue 模板（问题反馈 / 功能建议 / 配置）、`scripts/build_release.py` 与 `.github/workflows/release.yml`（推 `v*` 标签自动跑 lint+单测+打包并创建 GitHub Release）、README 徽章/下载说明/快捷键表/同类项目对比表；单元测试 72 项通过。
- 已完成并实测（2026-12-17 第七批 · v0.4.0）：**覆盖层跟随游戏窗口**（`app/live.py` 每轮读客户区矩形，移动 → `Overlay.set_rect` 重绘缓存，缩放 → 重置识别状态重新 OCR，最小化 → `set_minimized(True)` withdraw / 恢复 deiconify；实测移动后覆盖层与客户区差值 0、最小化后可见覆盖窗 1 → 0、缩放 1084×781 → 816×624 → 1184×811 同步且 `geometry_events 2`）、**快捷键可配置**（`app/config.py` 读写 `~/.jal10n/config.json` 含损坏/非法回退与 `overlay.max_font_px/padding_px` 微调；`app/settings.py`「快捷键设置」真实 Tk 窗口校验格式与重复；实机把四键改成 `Ctrl+Alt+F9–F12` 后默认键失效、新键全部生效）、**规则库一键同步**（`app/rules_sync.py` 拉取 GitHub `rules/games/` → schema 校验 → 写入本地规则，真实网络 `新增 2` → `未变 2`）、**离线模型自检与下载引导**（`app/preflight.py` + 启动器底部提示条 + 一键在新窗口跑 `fetch_models.py` 后复检）、**对话历史导出 TXT**（UTF-8 BOM + CRLF）、**单文件 Windows 安装程序**（`scripts/installer/Setup.cs`（C# 5 WinForms）+ `scripts/build_installer.py` 用系统 `csc.exe` 编译出 4.2 MB `JaL10n-v0.4.0-Setup.exe`，内嵌源码包；实测静默安装 0.13–0.21 s 解压 91 个文件与 zip 逐文件 SHA-256 一致，GUI 安装建快捷方式与 HKCU 卸载项，`uninstall.cmd` 清除目录/快捷方式/注册表项；Release 工作流增加构建与静默安装+卸载冒烟测试）；启动器工具栏增至 6 按钮并修复状态栏被日志框撑出窗口；108 项单元测试通过（新增 36 项）。
- 尚未开始：自带 Python 运行时的离线免安装包（目前 Setup.exe 只是引导安装，仍需本机 Python 3.10+ 与联网首次设置）与托盘、真实 Textractor/原生钩子进程桥接、WASAPI 游戏音频环回 + VAD 听译采集、多语种、更多真实游戏规则；真实游戏上的对话区域泛化（ROI 框内闪烁 HUD 误触发）、跨显示器 / 分辨率切换的窗口跟随与 3060/4060 实测待验证；示例规则仍是草稿。详细选型与预算见 `docs/TECH_STACK.md`。
