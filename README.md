# JaL10n — 游戏原位汉化 + 中文配音（开源 · 全离线）

**English:** [README.en.md](README.en.md)

[![CI](https://github.com/wangsheng1991/jal10n/actions/workflows/ci.yml/badge.svg)](https://github.com/wangsheng1991/jal10n/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/wangsheng1991/jal10n?display_name=tag)](https://github.com/wangsheng1991/jal10n/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078d4)
![Python](https://img.shields.io/badge/python-3.10%2B-3776ab)

> 选游戏 → 一键开启 → 原文位置直接变成中文，并按角色音色朗读出来。
> 全离线、零 API Key、不改游戏文件、点击穿透。
> 当前版本 **v0.4.0**（[更新日志](CHANGELOG.md) · [Releases](https://github.com/wangsheng1991/jal10n/releases) · [路线图](ROADMAP.md) · [FAQ](docs/FAQ.md) · [在线主页](https://wangsheng1991.github.io/jal10n/)）。

![JaL10n 桌面启动器运行中](docs/media/launcher.png)

把 RHI（ReShade HDR Installer）式的「游戏库扫描 + 规则库 + 一键开关」搬到游戏本地化领域，
并吸收 RSTGameTranslation 的原位覆盖、LunaTranslator 的文本钩子、GCT 的离线端侧流水线。
仓库当前是一个**可用的桌面启动器 + 离线引擎**：规则库驱动的实时「截屏 → 离线 OCR → 术语表翻译 →
原位覆盖 → 角色音色配音」全链路已经打通，并在两款**真实游戏**（一款开源 Ren'Py 游戏、一款免费软件 RPG Maker MV 游戏）上做过端到端验证。

**演示视频（43 秒，实机录制）：** [docs/media/demo.mp4](docs/media/demo.mp4) · 动图 [docs/media/demo.gif](docs/media/demo.gif)

## 现在就能做什么

- **桌面启动器**（`app/launcher.py`，Tk 深色界面）：左侧列出规则库游戏、示例、本地规则与扫描到的已装游戏；
  右侧显示对话区域 / 说话人 / 状态，一个「▶ 一键开启汉化 + 配音」开始，「■ 停止并还原」结束（不动游戏文件）。
- **任意窗口都能用**：内置规则有两款实机验证游戏（Learn to Code RPG、Your Turn To Die），其余游戏点「选择任意窗口（未收录游戏）」→
  「框选对话区」/「框选说话人」→ 直接开跑；规则自动保存到 `~/.jal10n/rules/`。
- **规则贡献闭环**：「导出规则草稿（提交 PR）」生成一份通过校验的规则 JSON 并复制到剪贴板，
  放进 `rules/games/<slug>.json` 提 PR 即可（见 [CONTRIBUTING.md](CONTRIBUTING.md)）。
- **实时循环**：80 ms 轮询，ROI 帧差跳帧（大多数轮询只花 ~15 ms 截屏 + 帧差），
  打字机逐字显示用「稳定确认」挡住（不会 OCR 半截台词），稳定后才 OCR。
- **离线 OCR**：RapidOCR（PP-OCR ONNX，CUDA 优先、CPU 自动回退，强制检查真实 provider）。
- **离线翻译**：Argos Translate en→zh（CTranslate2）+ 术语表占位符保护 + 翻译缓存；DeepSeek 仅作可选 A/B。
- **原位覆盖**：置顶分层窗 + 色键透明，点击穿透；`WDA_EXCLUDEFROMCAPTURE` 对截屏自排除，
  所以实时循环永远 OCR 不到自己的中文。覆盖层会**跟随游戏窗口**移动 / 缩放，窗口最小化时自动隐藏、恢复后重新贴合。
- **角色配音**：说话人名字框 → manifest 里的 `voices` 规则（精确 → `*` 兜底）→ Kokoro-82M 流式中文配音 → 声卡
  （无音频设备时降级为静音 sink，计时口径不变）。
- **全局快捷键**（游戏在前台也生效，不需要管理员权限）：默认 `Ctrl+Alt+G` 开始/停止、`Ctrl+Alt+O` 显隐覆盖层、
  `Ctrl+Alt+H` 对话历史、`Ctrl+Alt+R` 重译当前句；可在启动器「快捷键设置」里改键并保存到 `~/.jal10n/config.json`；
  被其它程序占用时会在日志里提示，`--no-hotkeys` 可关闭。
- **对话历史窗口**：序号、说话人、OCR 原文、中文译文、上屏延迟、音色；双击一行复制译文，可一键导出 TXT。
- **规则一键同步**：启动器「同步规则」从 GitHub 拉取最新规则库并逐条校验后合并到 `~/.jal10n/rules/`。
- **模型自检**：启动时检查 Kokoro 配音模型与 Argos 翻译包，缺失时显示提示条并一键启动下载（约 440 MB）。
- **规则校验**：JSON Schema（2020-12）+ 语义检查（重复 ID、内核级反作弊拒绝、示例区域未验证告警），
  区域可声明 `exclude` 矩形死区（屏蔽常驻在对话框里的 HUD 按钮/选项框）与 `ignore` 忽略正则
  （丢弃位置会变或形状不规则的非台词文字，如 `^Move$`），CI 里直接作为关卡。
- **其它已带上的部件**：Steam/Epic/GOG/独立文件夹游戏库扫描；剪贴板 / 进程内队列文本钩子快速路径（绕过 OCR）；
  faster-whisper 配音可懂度校验；JSON 会话快照（每句各阶段毫秒数）。

## v0.4 新增：跟随窗口 · 自定义快捷键 · 规则同步 · 模型自检 · 单文件安装程序

- **覆盖层跟随窗口**：移动游戏窗口时覆盖层同步平移（下图为移动后的实机 `--proof` 截图，中文仍贴在对话框原位）；
  缩放窗口时覆盖层改尺寸并重新识别；最小化时自动隐藏，恢复后重新贴合。
  ![覆盖层跟随移动后的游戏窗口](docs/media/window_follow.png)
- **快捷键设置**（工具栏「快捷键设置」）：四个动作各自可改（「清除」后重新输入）、可一键恢复默认；保存前校验格式与重复，
  保存后立即生效并写入 `~/.jal10n/config.json`（`GAMEL10N_HOME` 可改根目录）：
  ![快捷键设置窗口](docs/media/settings.png)
  ```json
  {
    "version": 1,
    "hotkeys": {
      "toggle": "Ctrl+Alt+G",
      "overlay": "Ctrl+Alt+O",
      "history": "Ctrl+Alt+H",
      "retranslate": "Ctrl+Alt+R"
    },
    "overlay": { "max_font_px": 30, "padding_px": 12 }
  }
  ```
  `overlay` 两项可省略；写了的项覆盖规则里的样式（范围 `max_font_px` 10–72、`padding_px` 0–40），没写就沿用规则。
  配置文件损坏或值非法时自动回退默认值并在日志提示。
- **规则一键同步**（工具栏「同步规则」或 `python -m app.rules_sync`）：拉取仓库 `rules/games/` 的规则，逐条按 schema
  校验后写入 `~/.jal10n/rules/`，日志里给出「新增 / 更新 / 未变 / 跳过」统计；非法规则只跳过不中断。
  ![同步规则](docs/media/sync_rules.png)
- **模型自检**：启动后自动检查 Kokoro 配音模型与 Argos en→zh 翻译包；缺失时在窗口底部出现提示条与
  「下载缺失模型（约 440 MB）」按钮（也可命令行 `python -m app.preflight` / `scripts\fetch_models.py --check`）：
  ![模型缺失提示条](docs/media/model_banner.png)
- **对话历史导出 TXT**：历史窗口新增「导出对话（TXT）」，输出带 BOM 的 UTF-8，记事本直接可读：
  ```text
  [1] Interviewer: Hello there!
      → 你好！

  [2] General Kenobi.
      → 肯诺比将军。
  ```
- **Windows 单文件安装程序**：`JaL10n-v0.4.0-Setup.exe`（约 4.5 MB）内嵌源码包，图形界面选目录、解压、
  建桌面 / 开始菜单快捷方式与卸载项，可勾选立即运行首次设置；`uninstall.cmd` 撤销全部并删除安装目录；
  支持 `Setup.exe /S /DIR=C:\path` 静默安装。**注意**：它是引导安装器，仍需本机已有 Python 3.10+ x64。
  ![安装程序](docs/media/installer.png)

以上交互在 Your Turn To Die 实机上实测（默认键与自定义键、移动 / 缩放 / 最小化恢复、历史导出、规则同步、
模型缺失提示），记录见 [docs/verification/2026-12-17_v04_window_follow_hotkeys_sync.md](docs/verification/2026-12-17_v04_window_follow_hotkeys_sync.md)。

## v0.3 新增：全局快捷键 · 对话历史 · 覆盖层显隐

| 快捷键 | 作用 |
|---|---|
| `Ctrl+Alt+G` | 开始 / 停止会话（停止后覆盖层消失，游戏原文件不被修改） |
| `Ctrl+Alt+O` | 显示 / 隐藏覆盖层（不停止会话，隐藏时看到游戏原文；再按恢复，不用重新识别） |
| `Ctrl+Alt+H` | 显示 / 隐藏「对话历史」窗口 |
| `Ctrl+Alt+R` | 重新识别并翻译屏幕上当前这句台词（OCR 读错、覆盖被遮住、想再听一遍时用） |

对话历史窗口（`app/history.py`，双击一行复制译文；工具栏「对话历史」按钮或 `Ctrl+Alt+H` 打开）：

![对话历史窗口](docs/media/history.png)

`Ctrl+Alt+O` 隐藏 / 恢复覆盖层（同一句台词，Your Turn To Die，`--proof` 截图对照）：

| 覆盖层显示（中文） | 按 `Ctrl+Alt+O` 隐藏后（游戏原文） |
|---|---|
| ![覆盖层显示](docs/media/yttd_overlay_shown.png) | ![覆盖层隐藏](docs/media/yttd_overlay_hidden.png) |

规则字段 `region.ignore` 示例（Your Turn To Die 规则已带，屏蔽探索模式落在对话框里的 "Move" 标签）：

```json
"ignore": ["^Move$"]
```

以上交互都在两款真实游戏上实测过，记录与原始会话快照见
[docs/verification/2026-12-16_v03_hotkeys_history.md](docs/verification/2026-12-16_v03_hotkeys_history.md)。

## 实机演示：Learn to Code RPG（真实开源游戏）

[freeCodeCamp/LearnToCodeRPG](https://github.com/freeCodeCamp/LearnToCodeRPG)（BSD-3-Clause，英文 Ren'Py 视觉小说），
用 Ren'Py 8.6.2 SDK 以窗口模式运行（客户区 1739×978，1920×1080 桌面），RTX 4090，Windows 11。
全程只用到启动器 + `rules/games/learn-to-code-rpg.json`，没有改游戏任何文件。

| 开启前 | 开启后（同一句，原文位置原位覆盖） |
|---|---|
| ![开启前](docs/media/real_game_before.png) | ![开启后](docs/media/real_game_after.png) |

长句自动贴合对话框单行显示，名字框保持原文：![长句](docs/media/real_game_long_line.png)

一次干净运行（4 句台词，从第一句开始；原始数据见 [docs/verification/](docs/verification/README.md)）：

| # | 说话人（自动识别） | 原文 → 译文 | OCR | **上屏** | 配音首块 | **首句语音** |
|---|---|---|---|---|---|---|
| 1 | Interviewer | So - are you feeling excited? → 你觉得兴奋吗? | 478 ms | **698 ms** | 237 ms | **935 ms** |
| 2 | （无名牌，主角） | U-um... I definitely am. I'm just a bit nervous.. → 我绝对是 我只是有点紧张... | 433 ms | **645 ms** | 283 ms | **928 ms** |
| 3 | Interviewer | Don't sweat it! Everyone gets nervous during the interviews - even the pros. → 不要担心! 在采访中每个人都会紧张 甚至职业选手 | 544 ms | **788 ms** | 229 ms | **1017 ms** |
| 4 | Interviewer | How about we start with your name? → 我们从你的名字开始吧? | 230 ms | **430 ms** | 268 ms | **698 ms** |

- 轮询统计：`polls 170 · changed 30 · ocr_runs 4 · tts_jobs 4`——**4 句台词恰好 4 次 OCR**。
  Ren'Py 打字机逐字显示约 300 ms 才打完，稳定确认门槛调到 0.05%（而不是 1%）后不再把半截台词送去 OCR。
- 第二次等价干净运行（226 次轮询）得到上屏 628–777 ms、首句语音 915–998 ms，量级一致。
- 说话人 1/3/4 走名字框识别 → `zh_female_mature_01`（`zf_xiaoyi`）；第 2 句没有名字框，按规则走 `*` 默认音色
  （`zh_female_young_01` / `zf_xiaoxiao`）。
- 在覆盖着中文的位置鼠标点击，游戏照常前进（点击穿透实测）。
- 上表是「检测到台词变化 → 完成」的口径；对话区外的 HUD/光标闪烁由 ROI 门控压掉。
- 截图里的中文是启动器 `--proof` 临时放开截屏捕获拍的；正常运行中覆盖层对所有截屏不可见。

## 第二款实机验证：Your Turn To Die（RPG Maker MV / NW.js）

Nankidai「Your Turn To Die -Death Game By Majority-」英文免费发布版
（`Game.exe`，vgperson 英化，RPG Maker MV / NW.js 窗口 816×624，独立免费软件）。规则：`rules/games/your-turn-to-die.json`。
这一款换了一个引擎（Electron/NW.js 而不是 Ren'Py），并且对话框上叠着两个常驻界面元素，逼出了新机制 `region.exclude`：
左下角的「Data」存档按钮（半透明画在对话框里）与右侧选项框，OCR 行中心落进死区就被丢弃，不会变成正文或译文；
说话人名字框在对话框上方，因此对话区把名字框一起框进来，再用 `speaker` 子区域把名字拆出去走角色音色
（Sara → `zf_xiaoxiao`，Joe → `zm_yunxia`，其余 → 默认）。

| 开启前（原文） | 开启后（同一句，原位覆盖） |
|---|---|
| ![开启前](docs/media/yttd_before.png) | ![开启后](docs/media/yttd_after.png) |

一次干净运行（5 句台词，从第一帧屏幕上已有的那句开始；原始数据见 [docs/verification/](docs/verification/README.md)）：

| # | 说话人（自动识别） | 原文（OCR） → 译文 | OCR | **上屏** | 配音首块 | **首句语音** |
|---|---|---|---|---|---|---|
| 1 | Joe | Adorable! → 可爱! | 452 ms | **623 ms** | 131 ms | **754 ms** |
| 2 | Joe | And I sawher swallowa doner kebab Y whole today! She's_a_real glutton to boot! → 今天我看见了她的"燕子" "多尔克巴" "Y" 她真够恶心的! | 212 ms | **508 ms** | 334 ms | **843 ms** |
| 3 | Sara | "A whole doner kebab → "一个完整的"克巴" | 151 ms | **331 ms** | 243 ms | **574 ms** |
| 4 | Sara | "Wait... You went on a date?! → "等一会... 你约会了? | 352 ms | **550 ms** | 261 ms | **810 ms** |
| 5 | Joe | "Wahaha... V Was on it'til just a second ago! → "哇哈,V在它直到一秒钟之前! | 140 ms | **345 ms** | 293 ms | **638 ms** |

- 轮询统计：`polls 231 · changed 37 · ocr_runs 8 · tts_jobs 5`；5 句台词全部识别对说话人（Joe 3 次 / Sara 2 次），
  左下角「Data」按钮与右侧选项框没有出现在任何一句的原文或译文里（`region.exclude` 生效）。
- 覆盖层开着时按 Z（游戏内确认键）照常翻页——覆盖窗点击穿透/不抢焦点；`--proof` 截图里是同一句
  "Alright! Bragging complete...." 的原文与译文对照。
- 诚实说明：这一款字号只有 24 px，PP-OCR 在部分句子上会漏空格、把大写 `I` 读成 `T`/`V` 或把两个单词连成一个
  （上表第 2、5 句的 OCR 原文可见），译文质量随之下降；第 3 句 OCR 只读出半句。
  Ren'Py 1080p 那款没有这个问题。规则里的 `known_issues` 已写明。

> 局限说在前面：目前有两款真实游戏（Ren'Py 1080p / RPG Maker MV 816×624）做过端到端验证；示例规则里的
> The Witcher 3 / Steins;Gate 区域几何仍是草稿（`validate.py` 会告警）。

## 下载与快速开始（Windows 10/11 x64，Python 3.10+）

**下载**：[Releases](https://github.com/wangsheng1991/jal10n/releases) 提供三种文件：

| 文件 | 说明 |
|---|---|
| `JaL10n-v0.4.0-Setup.exe`（约 4.5 MB） | **Windows 安装程序（推荐）**：选目录 → 安装 → 创建桌面/开始菜单快捷方式与卸载项；勾选「安装完成后立即运行首次设置」即可继续装依赖和模型 |
| `JaL10n-v0.4.0.zip`（约 4.5 MB） | 源码快照（绿色免安装：解压后运行 `setup_windows.cmd` 再 `run_launcher.cmd`） |
| `SHA256SUMS.txt` | 以上两个文件的 SHA-256 校验值 |

> 安装程序是引导安装器，**不会自带 Python**：电脑上需要已有 64 位 Python 3.10+，首次设置要联网安装依赖与下载模型
> （约 440 MB）；装好之后日常使用全离线。静默安装：`JaL10n-v0.4.0-Setup.exe /S /DIR=C:\path\to\JaL10n`。
> 卸载：Windows「应用和功能」里的 JaL10n，或运行安装目录下的 `uninstall.cmd`（删除快捷方式、卸载项与安装目录）。
> 也可以直接 `git clone https://github.com/wangsheng1991/jal10n.git`。

```bat
:: 用安装程序：双击 JaL10n-v0.4.0-Setup.exe，按提示下一步即可。
:: 或者用源码包 / git clone，在目录里手动两步：
setup_windows.cmd
::    建 .venv → 安装 requirements.txt → 下载离线模型（Kokoro 中文配音 + Argos en→zh，约 440 MB）

:: 启动桌面启动器（安装程序创建的开始菜单 / 桌面快捷方式也是它）：
run_launcher.cmd
```

然后在启动器里：

1. 先运行想汉化的游戏，切到**窗口化或无边框窗口**（独占全屏下覆盖层不可见）。
2. 左侧选中它：内置规则 / 示例 / 启动器自动扫描到的已装游戏 / 「选择任意窗口（未收录游戏）」。
3. 右侧确认「对话区域」；没有内置规则时点「框选对话区」拖出对话框，再点「框选说话人」框住名字那一行。
4. 点 **▶ 一键开启汉化 + 配音**（或按 `Ctrl+Alt+G`）—— 启动器自动退到游戏后面，覆盖层贴在对话框上直接出中文并朗读。
5. 结束汉化：按 `Ctrl+Alt+G`，或 Alt+Tab 切回启动器点「■ 停止并还原」（覆盖层清除，游戏文件未被改动）。
6. 游戏中想对照原文按 `Ctrl+Alt+O`，想看刚才翻过的句子按 `Ctrl+Alt+H`，想重翻当前这句按 `Ctrl+Alt+R`。

> 首次开启会话要加载离线模型（约 10–20 秒），之后点停止再开启会复用已加载的引擎（约 1 秒）。
> 快捷键被其它程序占用、声卡不可用等情况都会写在启动器日志里。遇到问题先看 [docs/FAQ.md](docs/FAQ.md)。

也可以直接命令行运行（调试 / 演示用）：

```bash
.venv\Scripts\python.exe -m app.launcher
.venv\Scripts\python.exe -m app.launcher --no-gpu --no-tts          # 纯 CPU、不配音
.venv\Scripts\python.exe -m app.launcher --no-hotkeys              # 不注册全局快捷键（自动化/测试）
.venv\Scripts\python.exe -m app.launcher --open-history            # 启动时打开对话历史窗口
.venv\Scripts\python.exe -m app.launcher --open-settings           # 启动时打开快捷键设置窗口
.venv\Scripts\python.exe -m app.launcher --sync-rules              # 启动时同步一次规则库
.venv\Scripts\python.exe -m app.rules_sync --dry-run               # 只看规则库有哪些更新，不写文件
.venv\Scripts\python.exe -m app.preflight                          # 离线模型自检（0=就绪，1=缺失）
.venv\Scripts\python.exe scripts\fetch_models.py --check            # 模型自检（旧入口，同样可用）
```

**模型与规则放在哪**

| 内容 | 位置 | 覆盖方式 |
|---|---|---|
| Kokoro 中文配音权重（338 MB） | `~/.jal10n/models/kokoro/` | `GAMEL10N_KOKORO_DIR` |
| Argos en→zh 模型（~100 MB） | 当前 Python 环境（`argostranslate` 包目录） | `scripts/fetch_models.py` |
| 本地规则（框选后保存） | `~/.jal10n/rules/*.json` | `GAMEL10N_HOME`、`GAMEL10N_RULES_DIR` |
| 规则草稿（导出 PR 用） | `~/.jal10n/submissions/` | `GAMEL10N_HOME` |
| 翻译缓存 | `~/.jal10n/mt_cache.json` | `GAMEL10N_HOME` |
| 用户配置（快捷键、覆盖层微调） | `~/.jal10n/config.json` | `GAMEL10N_HOME` |

**GPU 加速**：`onnxruntime-gpu` 需要 CUDA 12 的 cuBLAS + cuDNN 9。自动查找顺序：
`GAMEL10N_CUDA_LIB` → `~/.jal10n/cuda_lib/`（把 `cublasLt64_12.dll`、`cudnn64_9.dll` 等放在这里）→
环境里已装的 CUDA 版 torch 的 `lib` 目录 → `%CUDA_PATH%\bin`。找不到就自动回退 CPU（OCR 慢约 7 倍，仍可用）；
是否真跑在 GPU 上以 onnxruntime 实际拿到的 provider 为准。

## 合成假游戏基准（1280×720 假游戏窗口，保持原始测量）

用于验证引擎各阶段本身的上限与回退行为，和上面的实机数据分开看：

| 阶段 | GPU（热态中位，3 次运行区间） | CPU（热态中位） |
|---|---|---|
| 截屏 + 客户区坐标 | 11–19 ms | 18 ms |
| 离线 OCR（行检测 + 识别） | 150–180 ms | 1191 ms |
| 离线翻译 Argos en→zh（未命中缓存） | 153–167 ms | 165 ms |
| 排版 + 取底板色 | 30–32 ms | 41 ms |
| **端到端** | **200–230 ms** | **1246 ms** |
| 首帧（含冷启动） | 420–425 ms | 2233 ms |
| 命中翻译缓存时 | 只剩 OCR + 排版（翻译 0 ms） | 同左 |
| Kokoro 中文配音（首句 24 字，热态） | 343 ms 出首段；整段 681 ms / 7.6 s 音频 | 未测 |

实时循环（`app/live_demo`，3 句台词 + 1 次清屏）：

| 路径 | 指标 | 数值 |
|---|---|---|
| 视觉 | 轮询 / 实际 OCR | 176 / 4（97% 轮询只做 15 ms 截屏 + 帧差） |
| 视觉 | 台词变化 → 中文字幕上屏 | 580–804 ms（第 2–3 句；第 1 句含冷翻译 2.9 s） |
| 视觉 | 台词变化 → 首个音频块交给播放器 | 908–1094 ms |
| 钩子（`--hook`） | 252 次轮询，0 次 OCR；检测→上屏 | 本地 0.1 ms；含 80 ms 轮询 96–137 ms |
| 钩子（`--hook`） | 台词出现 → 首个音频块 | 344–432 ms（缓存命中）/ 505–529 ms（未命中） |

配音可懂度校验：7.6 s 合成音频喂给 faster-whisper small（CUDA），对比源文本 **CER 0.073**
（首次 566 ms、二次 291 ms）。这是听译（游戏音频→文本）的识别端，采集端还没接。

## 实测中踩过、并写进代码的坑

- **自我捕获死循环**：覆盖窗会对下一次截屏读回来。用 `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`
  让 `mss`/BitBlt 截到的是窗口后面的游戏；只有 `--proof` 截图时临时恢复。
- **打字机逐字显示 ≠ 新台词**：Ren'Py 每 80 ms 轮询只多 1–2 个字符（签名变化约 0.3%），
  用 1% 阈值会反复 OCR 半截台词 → 引入独立的 0.05% 稳定门槛 + 连续 2 次稳定才 OCR。
- **Tk 主窗最小化会把覆盖子窗一起藏掉**：一键开启后启动器是「置顶关掉 → lower → 把游戏切回前台」，
  而不是 withdraw/iconify；否则覆盖层会跟着消失。
- **演示/录制陷阱**：启动器窗口如果置顶盖在游戏上，截屏会把游戏左侧（名字框）挡住 → 启动器必须在游戏后面，
  用 `PrintWindow(PW_RENDERFULLCONTENT)` 都能把它的界面截出来。
- **中文无空格**：Tk 只在空格处换行，所以按像素宽度逐字折行（`app/layout.py`）。
- **术语表保护**：把术语换成大写字母占位符再翻译（Argos 会原样保留 `XYZQ`，却会把直接嵌入的汉字吃掉），译后还原。
- **onnxruntime 静默回落 CPU**：`RapidOCR(...use_cuda=True)` 失败不报错、只变慢 7 倍；
  代码里强制读 `get_providers()`，只有真拿到 `CUDAExecutionProvider` 才算 GPU。
- **屏幕缩放**：进程启动即设 Per-Monitor V2 DPI 感知，否则高 DPI 下框选坐标与窗口坐标错位。
- **Kokoro 中文不是开箱即用**：kokoro-onnx 自带分词只走 espeak（无 `zh`），先用 `misaki[zh]` 音素化再
  `create(..., is_phonemes=True)`；它的 provider 列表把 TensorRT 排第一，缺 nvinfer 时整段回落 CPU →
  必须设 `ONNX_PROVIDER=CUDAExecutionProvider`。
- **GPU 覆盖层/说话人规则细节**：名字框的坐标必须夹在对话区之内，否则校验告警；对话区一移动就重置说话人规则。
- **游戏窗口最小化没有单独的「事件」**：实时循环每轮直接读 `GetClientRect` / `IsIconic` 判断窗口是否还在、多大、在哪，
  变化才发事件（会话统计 `geometry_events`）；最小化期间覆盖窗 `withdraw`，恢复后再贴合并重置识别状态。
- **`--proof` 截图会短暂放开截屏自排除**：那一刻实时循环可能 OCR 到自己刚画上去的中文，诊断会话里偶尔多出一条
  假台词；正常使用（不开 `--proof`）不会发生。
- **Tk 状态栏被挤出窗口**：日志框默认 24 行让窗口请求高度超过固定的 760 px，底部状态栏被裁掉；
  日志框改成 12 行并让底栏 / 模型提示条先于主体 pack。
- **卸载脚本不能删自己所在的目录**：`cmd` 还在读批处理时目录删不掉，带 `\"` 的 `start cmd /c` 引号也会被解析坏；
  改成写一个 `%TEMP%` 里的临时批处理、`start "" /min cmd /c` 启动，等 2 秒后删除安装目录并自删
  （直接 `start "" xxx.cmd` 会留下一个 `/K` 不关的命令行窗口）。
- **安装程序编译器**：不额外装工具链，用 Windows 自带的 .NET Framework 4.x `csc.exe`，源码只能写 C# 5 语法，
  加 `/codepage:65001` 才能正确编译中文字符串。

## 与同类项目对比（诚实版）

同类工具各有绝活，JaL10n 不是要替代其中任何一个，而是把「全离线、零配置、原位覆盖 + 角色配音」
这条路线做到开箱即用。下面只列各项目 README 里写明的能力，具体以它们各自文档为准：

| 维度 | JaL10n | [LunaTranslator](https://github.com/HIllya51/LunaTranslator)（~14.7k★） | [RSTGameTranslation](https://github.com/thanhkeke97/RSTGameTranslation)（~800★） | [Textractor](https://github.com/Artikash/Textractor)（~2.7k★） |
|---|---|---|---|---|
| 核心路线 | 规则库驱动：截屏 OCR（或钩子快速路径）→ 原位覆盖 + TTS | 内存 HOOK 为主 + OCR/内嵌翻译，翻译器与引擎选择极多 | 实时屏幕翻译：OCR + 擦除原文覆盖 + 语音翻译 | 只做文字提取（HOOK），不翻译不覆盖 |
| 默认零 Key 全离线 | ✅ 识别/翻译/配音全部本地，无云端步骤 | 支持离线引擎，但通常要自己配置模型/引擎/API | 支持本地（Ollama / LM Studio 等）与多家在线服务 | 不适用（不翻译） |
| 原位覆盖 + 点击穿透 | ✅ 色键透明、截屏自排除 | 内嵌翻译/悬浮窗等多种显示 | ✅ 原位擦除 + 覆盖，是它的主打 | ❌ |
| 说话人 → 多音色配音 | ✅ 名字框/正则 → `voices` 规则 → Kokoro 中文配音 | 多 TTS 引擎可选 | 多 TTS 服务与语音翻译 | ❌ |
| 全局快捷键 | ✅ 默认 `Ctrl+Alt+G/O/H/R`，可在启动器里改键 | 可配置 | ✅ 一整套快捷键表 | 不适用 |
| 对话历史 | ✅ 历史窗口（原文/译文/延迟/音色，双击复制，导出 TXT） | 有历史/语言学习面板 | ✅ ChatBox | ❌ |
| 游戏 Profile / 规则库 | ✅ JSON Schema + 校验器 + CI，规则可导出 PR、启动器一键同步 | 配置按游戏保存 | ✅ Game Profile / 多选区 / 排除区域 | 钩子列表 |
| 安装包 | ✅ `Setup.exe`（引导安装，需本机 Python；自带 Python 的免安装包未做） | 有 | 有 | 有（含命令行） |
| 游戏内存 HOOK | ❌ 只有传输层（剪贴板/进程内队列），真实桥接未做 | ✅ 强项（含模拟器） | ❌（屏幕路线） | ✅ 强项 |
| 多语种 | ❌ 仅 en→zh | ✅ 多语种 | ✅ 多翻译服务 | 不适用 |
| 当前实机覆盖 | 2 款游戏做过端到端验证 | 成熟项目，用户量大 | 成熟项目，含安装包发布 | 成熟项目 |
| 许可 | MIT | GPL-3.0 | BSD（以仓库为准） | GPL-3.0 |

一句话：**要 HOOK / 多语种 / 在线大模型翻译，用 LunaTranslator 或 Textractor；要屏幕原位覆盖 + 快捷键 +
现成服务，RSTGameTranslation 很成熟；要「不填 Key、不配环境、下载就能在中文原位置看到中文字幕并听到中文配音」，
试 JaL10n**——代价是它还很年轻，目前只验证过两款游戏。

## 仓库结构

```
app/                     引擎 + 启动器
  launcher.py            桌面启动器（Tk）：规则列表 / 一键开启停止 / 框选 / 导出草稿 / 同步规则 / 快捷键设置 / 日志与统计
  hotkeys.py             Win32 RegisterHotKey 全局快捷键（独立消息线程，纯函数解析/格式化）
  config.py              用户配置 ~/.jal10n/config.json：快捷键校验/回退、覆盖层样式微调
  settings.py            「快捷键设置」窗口（Tk Toplevel，纯函数校验 + 红字报错）
  preflight.py           离线模型自检（Kokoro 权重 + Argos en→zh 包）
  rules_sync.py          从 GitHub 拉取规则库 → schema 校验 → 写入 ~/.jal10n/rules/（可 --dry-run）
  history.py             对话历史窗口（Treeview：序号/说话人/原文/译文/上屏 ms/音色，双击复制，导出 TXT）
  rules.py               规则读写、本地覆盖、草稿导出、校验（Schema + validate.py 语义）
  region_picker.py       模态框选：全屏截图 + 拖框 → 归一化 {x,y,w,h}
  platform_win.py        找窗口（hwnd/标题/exe/pid）、客户区坐标、mss 截屏、restore_window
  ocr_engine.py          RapidOCR + CUDA DLL 发现/预加载 + 真实 provider 自检
  layout.py              OCR 行→段分组、说话人拆行、底板取色、中文折行、字号拟合
  translate.py           Argos 离线翻译 / 术语表占位符 / 缓存 / DeepSeek A/B
  overlay.py             透明置顶覆盖窗（点击穿透、截屏自排除、显隐开关、跟随窗口改矩形/最小化隐藏）
  pipeline.py            截屏→OCR→翻译→渲染（单帧管线，供 demo/测试用）
  live.py                实时循环：ROI 帧差跳帧 → 稳定确认 → 说话人拆行 → 死区/忽略正则 → 翻译 → 覆盖队列 + TTS 队列 + 窗口几何跟踪
  library.py             Steam/Epic/GOG/独立文件夹扫描 + manifest 匹配（只读）
  tts.py                 Kokoro-82M 中文配音 + 说话人→音色路由 + 流式分句
  audio.py               流式播放（sounddevice，重采样；无设备时静音 sink）
  hooks.py               文本钩子传输层：剪贴板监听（去重）+ 进程内 HookQueue
  asr.py                 faster-whisper 语音识别 + CER 计算（配音可懂度校验）
  live_demo.py / demo.py 合成假游戏上的实时循环 / 单帧演示（含计时与截图）
rules/games/             内置游戏规则（JSON）；learn-to-code-rpg.json、your-turn-to-die.json 是实机验证过的两份
manifest/
  schema/v1.json         规则文档 JSON Schema（2020-12）
  examples/              两份示例规则（区域几何为草稿，validate 会告警）
  validate.py            Schema + 语义校验（重复 ID、内核反作弊、未验证区域、非法 ignore 正则等）
scripts/fetch_models.py  下载 Kokoro 权重 + 安装 Argos en→zh 模型（--check 自检）
scripts/build_release.py 打源码发布包 dist/JaL10n-v<版本>.zip + SHA256SUMS.txt（Release 工作流调用）
scripts/build_installer.py 用系统 csc.exe 编译单文件安装程序 dist/JaL10n-v<版本>-Setup.exe，哈希追加进 SHA256SUMS.txt
scripts/installer/Setup.cs Windows 安装程序源码（WinForms，C# 5；内嵌源码包、快捷方式、卸载项、/S 静默安装）
setup_windows.cmd        一次性环境搭建（.venv + 依赖 + 模型）
run_launcher.cmd         启动桌面启动器
run_demo.cmd             跑合成假游戏演示
docs/
  PROJECT_CHARTER.zh.md  对标拆解、功能蓝图、里程碑与验证方法
  TECH_STACK.md          组件选型、延迟预算、替代方案与风险
  FAQ.md                 常见问题（安装、规则、快捷键、模型、性能）
  index.html             在线主页（GitHub Pages，https://wangsheng1991.github.io/jal10n/）
  verification/          实机验证记录与原始会话 JSON
  media/                 README 用图 / 演示视频（demo.mp4 / demo.gif / history.png / settings.png 等）
tests/                   108 项单元测试（无需 GPU/模型/网络）：规则/启动器/说话人拆分、库扫描、术语表、校验、
                         音色路由、分句、帧差阈值与 ROI 门控、死区与忽略正则、重采样、钩子、快捷键、历史、
                         覆盖层显隐与改尺寸/最小化、配置读写与容错、快捷键校验、规则同步、模型自检
.github/                 CI（windows-latest：ruff + 108 项单测 + 校验全部规则）、Release（v* 标签自动打包并发布 zip + Setup.exe）、
                         Dependabot、PR 模板、Issue 模板（问题反馈 / 功能建议 / 游戏适配请求）
CHANGELOG.md · ROADMAP.md · SECURITY.md · CODE_OF_CONDUCT.md · CONTRIBUTING.md · README.en.md
pyproject.toml (ruff) · .gitattributes · LICENSE (MIT) · THIRD_PARTY_NOTICES.md
```

## 已知限制（诚实清单）

- **真实游戏覆盖还很少**：只在 Learn to Code RPG（Ren'Py，1739×978 窗口）和 Your Turn To Die
  （RPG Maker MV / NW.js，816×624 窗口）上做了完整端到端验证；后者 24 px 字号下 OCR 偶尔漏空格/认错字母。
  Unity/Unreal、其它分辨率、动态对话框（带立绘/动画边）都还没实测。示例规则仍是草稿。
  另外试过 Ib（RPG Maker 2000，640×480，15 px 像素字）：对话框几何能测准，但 OCR 字错太多、译文不可用，
  规则没有纳入仓库（等像素字体的 OCR 预处理方案）。Beneath a Steel Sky（ScummVM）因未能稳定走到带字幕的对话，未做规则。
- **安装程序仍需要本机 Python**：`JaL10n-v0.4.0-Setup.exe` 是引导安装器（解压源码 + 快捷方式 + 卸载项 +
  可选首次设置），**不自带 Python 运行时**，也没有把依赖和模型打进安装包；首次设置需要 64 位 Python 3.10+ 并联网
  （约 440 MB）。自带 Python 的离线免安装包在 [ROADMAP.md](ROADMAP.md) 里。
- **快捷键可在界面里改了，冲突仍需自己处理**：默认 `Ctrl+Alt+G/O/H/R`，在「快捷键设置」里改成别的组合；
  被其它程序占用时日志会提示，`--no-hotkeys` 可整体关闭。
- **对话历史窗口是置顶的**：可能挡住游戏的一部分，按 `Ctrl+Alt+H` 隐藏或拖动窗口。
- **覆盖层跟随只针对移动 / 缩放 / 最小化**：多显示器之间拖动、游戏切换分辨率或 DPI 后仍可能需要停止重开；
  DPI 感知只在进程启动时按 Per-Monitor V2 设置一次。
- **规则同步需要能访问 GitHub**：同步按钮请求 `api.github.com` / `raw.githubusercontent.com`（走系统代理设置，
  不支持自定义镜像）；同步的只是 `rules/games/` 下的官方规则，本地自己框选保存的规则一般不会被覆盖
  （只有与官方规则同 slug 时会按官方更新）。
- **说话人识别是规则驱动的**：名字框区域 + 正则；没有名字框的游戏全部走 `*` 默认音色（同一把声音）。
- **翻译质量 = Argos 离线 NMT**：能用，但偶尔漏词/生硬（见实机表第 2 句）；术语表可纠正专名，不是 LLM 级。
- **听译还没接**：`app/asr.py` 只有识别端 + 可懂度校验，没有 WASAPI 环回采集与 VAD。
- **文本钩子只到传输层**：剪贴板监听和进程内队列已通，真实 Textractor/VNRHook 进程桥接未做。
- **独占全屏不支持**：请用窗口化或无边框窗口。
- **仅 Windows**（Win32 截屏/窗口 API、Tk 覆盖窗）。
- 实机数据全部来自 RTX 4090；中端卡（3060/4060）未测。

## 路线图

完整列表见 [ROADMAP.md](ROADMAP.md)。近期重点：

1. 自带 Python 的运行时的离线免安装包（v0.4 的 `Setup.exe` 是引导安装，首次设置仍需本机 Python 与联网）。
2. 社区规则库：更多 `rules/games/*.json`（每份带 `provenance` 与测试截图），CI 校验 + 规则同步增强（代理/镜像、增量更新）。
3. 更多引擎适配与 UI 化的覆盖层字体 / 选项框微调。
4. 听译：WASAPI 环回 + VAD → faster-whisper → 同一套翻译/覆盖/配音。
5. 钩子桥接：Textractor/VNRHook 进程间管道（绕开全局剪贴板）。
6. 中端卡实测与 OCR 输入分辨率/批处理优化；更多语种（目前 en→zh）。

## 参与贡献与社区

- **不会写代码也能贡献**：贡献一份游戏规则（`rules/games/<slug>.json`）就是最大的帮助，流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。
- **问题 / 建议 / 新游戏请求**：用 [Issue 模板](https://github.com/wangsheng1991/jal10n/issues/new/choose) 提交。
- **安全问题**：请按 [SECURITY.md](SECURITY.md) 走私密渠道，不要公开提 Issue。
- **行为准则**：[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)（Contributor Covenant 2.1）。
- **更新日志**：[CHANGELOG.md](CHANGELOG.md)；**常见问题**：[docs/FAQ.md](docs/FAQ.md)。

## 许可

代码以 [MIT License](LICENSE) 发布。第三方组件与模型的许可见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
LearnToCodeRPG 仅作为测试对象（BSD-3-Clause），仓库只保留它的规则坐标与术语表，不包含任何游戏资源。
Your Turn To Die 英文免费发布版仅作为测试对象，仓库同样只保留坐标、正则、术语与音色映射。
