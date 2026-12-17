# 实机验证记录

这里保存真实游戏上跑出来的原始数据，供复核与对比。

## 2026-12-17 · v0.4.0 跟随窗口 / 自定义快捷键 / 规则同步 / 模型自检 / 历史导出 / 安装程序

在 Your Turn To Die 真窗口上测了 v0.4.0 的新能力，记录与截图说明见
[`2026-12-17_v04_window_follow_hotkeys_sync.md`](2026-12-17_v04_window_follow_hotkeys_sync.md)：

- 覆盖层跟随游戏窗口：移动 (+140,+110) 后覆盖层矩形与客户区差值 0（`docs/media/window_follow.png`）；
  最小化后可见覆盖窗 1 → 0，恢复后 0 → 1；`MoveWindow` 缩放 1084×781 → 816×624 → 1184×811 三次 `--proof` 截图尺寸逐一相等，
  `geometry_events 2`。原始快照：[`2026-12-17_v04_window_follow_session.json`](2026-12-17_v04_window_follow_session.json)
  （`polls 315 · ocr_runs 4 · geometry_events 1`，含 1 条 `--proof` 自捕获假记录）、
  [`2026-12-17_v04_resize_session.json`](2026-12-17_v04_resize_session.json)（`polls 186 · ocr_runs 3 · geometry_events 2`）。
- 快捷键可配置：`config.json` 改成 `Ctrl+Alt+F9/F10/F11/F12` 后默认键失效、新键逐一生效（开/关历史、重译缓存命中、停止写快照）；
  快照 [`2026-12-17_v04_hotkeys_session.json`](2026-12-17_v04_hotkeys_session.json)（`polls 303 · ocr_runs 2`）。
  「快捷键设置」窗口真实 Tk 实测非法输入红字报错、重复报错、`alt + ctrl + t` 规范化为 `Ctrl+Alt+T` 并保存（`docs/media/settings.png`）。
- 规则同步真实网络：首次 `新增 2`，再跑 `未变 2`；启动器 `--sync-rules` 在全新目录写入两份规则并更新日志 / 状态栏（`docs/media/sync_rules.png`）。
- 模型自检：正常时日志「离线模型自检通过」；Kokoro 目录缺失时底部出现黄色提示条与下载按钮（`docs/media/model_banner.png`）。
- 历史导出 TXT：104 字节，UTF-8 BOM + CRLF，格式 `[1] Speaker: 原文` / `    → 译文`。
- 安装程序 `JaL10n-v0.4.0-Setup.exe`（4,520,448 字节）：静默安装 0.2 s 解压 100 个文件（与 zip 内 99 个逐文件 SHA-256 一致）；
  GUI 安装创建快捷方式与 `HKCU\...\Uninstall\JaL10n` 卸载项；`uninstall.cmd` 清除目录、快捷方式与注册表项（`docs/media/installer.png`）。
- 108 项单元测试全部通过，ruff 无告警。

## 2026-12-16 · v0.3.0 全局快捷键 / 对话历史 / 覆盖层显隐 / 重译当前句

在两款实机验证过的游戏上测了 v0.3.0 的交互能力（完整记录见
[`2026-12-16_v03_hotkeys_history.md`](2026-12-16_v03_hotkeys_history.md)）：

- 四个默认全局快捷键全部注册成功：`Ctrl+Alt+G` 开始/停止、`Ctrl+Alt+O` 显隐覆盖层、`Ctrl+Alt+H` 对话历史、`Ctrl+Alt+R` 重译当前句。
- `Ctrl+Alt+H` 打开/关闭「对话历史」窗口（截图 `docs/media/history.png`）；
  `Ctrl+Alt+O` 隐藏后 `--proof` 只剩游戏原文，再按恢复中文（`docs/media/yttd_overlay_shown.png` / `yttd_overlay_hidden.png`）；
  `Ctrl+Alt+R` 在当前句上追加一条同文记录（翻译 0 ms 缓存命中）；`Ctrl+Alt+G` 停止并写出快照，再按 1.1 s 重新开始。
- 原始快照：[`2026-12-16_v03_learn_to_code_rpg_session.json`](2026-12-16_v03_learn_to_code_rpg_session.json)
  （3 句 + 1 次重译；`polls 160 · changed 25 · ocr_runs 4 · tts_jobs 4`）、
  [`2026-12-16_v03_your_turn_to_die_session.json`](2026-12-16_v03_your_turn_to_die_session.json)
  （5 句 + 1 次重译；`polls 181 · changed 14 · ocr_runs 6 · tts_jobs 6`）。
- 局限：`region.ignore`（`^Move$`）这次没有在实机画面上出现，只由单元测试覆盖；细节见记录文档第 4 节。

## 2026-12-15 · Learn to Code RPG（Ren'Py）· 桌面启动器

| 项 | 值 |
|---|---|
| 游戏 | [freeCodeCamp/LearnToCodeRPG](https://github.com/freeCodeCamp/LearnToCodeRPG) `main` 分支源码包，BSD-3-Clause，英文 |
| 引擎 | Ren'Py 8.6.2 SDK（官方 release，`renpy.exe <game> run`） |
| 窗口 | 窗口化，客户区 1739×978（1920×1080 桌面） |
| 机器 | RTX 4090，Windows 11 |
| 流水线 | 启动器 `python -m app.launcher`，OCR = RapidOCR CUDA，翻译 = Argos en→zh，配音 = Kokoro CUDA → 声卡 |
| 规则 | `rules/games/learn-to-code-rpg.json`（对话区 + 说话人名字框 + 术语表 + 音色路由） |
| 复现方式 | 启动器 `--auto-start --select custom:learn-to-code-rpg --session-json <file>`；外部按台词节奏点击游戏前进（或直接手动点），停止时写出快照 |

原始快照：[`2026-12-15_learn_to_code_rpg_session.json`](2026-12-15_learn_to_code_rpg_session.json)
（这是"启动器在游戏后面、不遮挡画面"的一次干净运行；4 句对话，从第一句开始）。

### 台词与识别结果

| # | 说话人 | 原文（OCR） | 译文（上屏） | 音色 |
|---|---|---|---|---|
| 1 | Interviewer | So - are you feeling excited? | 你觉得兴奋吗? | `zf_xiaoyi`（规则：speaker） |
| 2 | （无名牌，旁白/主角） | U-um... I definitely am. I'm just a bit nervous.. | 我绝对是 我只是有点紧张... | `zf_xiaoxiao`（规则：`*`） |
| 3 | Interviewer | Don't sweat it! Everyone gets nervous during the interviews - even the pros. | 不要担心! 在采访中每个人都会紧张 甚至职业选手 | `zf_xiaoyi` |
| 4 | Interviewer | How about we start with your name? | 我们从你的名字开始吧? | `zf_xiaoyi` |

### 延迟（毫秒，检测到变化 → 完成）

| # | OCR | 翻译 | 排版 | **上屏** | 配音首块 | **首句语音** |
|---|---|---|---|---|---|---|
| 1 | 477.6 | 48.7 | 9.3 | **697.6** | 237.2 | **934.9** |
| 2 | 432.8 | 46.4 | 13.4 | **645.0** | 282.6 | **927.7** |
| 3 | 543.7 | 83.7 | 22.0 | **787.7** | 229.0 | **1016.8** |
| 4 | 230.2 | 42.9 | 11.0 | **430.1** | 267.6 | **697.7** |

轮询统计：`polls 170 · changed 30 · ocr_runs 4 · same_text_skips 0 · tts_jobs 4`——4 句台词恰好 4 次 OCR；
Ren'Py 打字机逐字显示（约 300 ms 才打完）没有造成半截台词被 OCR。
另一次等价干净运行（226 次轮询）得到上屏 627.9–777.1 ms、首句语音 915.4–998.0 ms，量级一致。

### 同时人工确认过的行为

- 覆盖层与原台词逐行对齐、底板取自原背景色、名字框保持原样；中文可读（1080p 下约 20–24 px）。
- 点击穿透：在覆盖着中文的位置点击，游戏照常前进到下一句。
- 覆盖层默认对截屏不可见（`WDA_EXCLUDEFROMCAPTURE`），所以实时循环不会 OCR 到自己的中文；
  `docs/media/*.png` 里的中文是用启动器 `--proof` 临时放开捕获截的。
- 截图对照：`docs/media/real_game_before.png`（原文 "How about we start with your name?"）
  与 `docs/media/real_game_after.png`（同一句，覆盖后 "我们从你的名字开始吧?"）。

### 已知偏差

- 说话人 2（主角内心独白）没有名字框，走 `voices[].speaker = "*"` 的默认音色，属于规则预期。
- 翻译是 Argos 离线 NMT 水平（"我绝对是" 有轻微漏译），术语表能纠正人名/专名，但不是 LLM 级译文。
- `--proof` 截图会短暂放开截屏排除，那一次约 120 ms 内实时循环可能多 OCR 一次覆盖层自己的中文
  （只影响 `--proof` 诊断会话，不影响这里的正式快照）。

## 2026-12-15 · Your Turn To Die（RPG Maker MV / NW.js）· 桌面启动器

| 项 | 值 |
|---|---|
| 游戏 | Nankidai「Your Turn To Die -Death Game By Majority-」英文免费发布版（vgperson 英化），独立免费软件 |
| 引擎 | RPG Maker MV，NW.js/Electron 封装（`Game.exe`，x86） |
| 窗口 | 窗口化，客户区 816×624（游戏原生尺寸，1920×1080 桌面） |
| 机器 | RTX 4090，Windows 11 |
| 流水线 | 启动器 `python -m app.launcher`，OCR = RapidOCR CUDA，翻译 = Argos en→zh，配音 = Kokoro CUDA → 声卡 |
| 规则 | `rules/games/your-turn-to-die.json`（对话区含名字框 + `speaker` 子区域 + `exclude` 死区 + 术语表 + 音色路由） |
| 复现方式 | 先手动把游戏点到校门口的 Joe/Sara 对话，再 `--auto-start --select custom:your-turn-to-die --session-json <file>`；外部每 ~5.5 s 发一次 Z 键翻页（`run_on_game.py` 的按键计划），停止时写出快照 |

原始快照：[`2026-12-15_your_turn_to_die_session.json`](2026-12-15_your_turn_to_die_session.json)
（启动器在游戏后面、不带 `--proof` 的干净运行；5 句对话，从第一帧屏幕上已有的那句开始）。

### 台词与识别结果

| # | 说话人 | 原文（OCR） | 译文（上屏） | 音色 |
|---|---|---|---|---|
| 1 | Joe | Adorable! | 可爱! | `zm_yunxia`（规则：speaker） |
| 2 | Joe | And I sawher swallowa doner kebab Y whole today! She's_a_real glutton to boot! | 今天我看见了她的"燕子" "多尔克巴" "Y" 她真够恶心的! | `zm_yunxia`（规则：speaker） |
| 3 | Sara | "A whole doner kebab | "一个完整的"克巴" | `zf_xiaoxiao`（规则：speaker） |
| 4 | Sara | "Wait... You went on a date?! | "等一会... 你约会了? | `zf_xiaoxiao`（规则：speaker） |
| 5 | Joe | "Wahaha... V Was on it'til just a second ago! | "哇哈,V在它直到一秒钟之前! | `zm_yunxia`（规则：speaker） |

### 延迟（毫秒，检测到变化 → 完成）

| # | OCR | 翻译 | 排版 | **上屏** | 配音首块 | **首句语音** |
|---|---|---|---|---|---|---|
| 1 | 451.6 | 34.8 | 2.8 | **623.0** | 130.7 | **753.8** |
| 2 | 212.5 | 148.6 | 23.6 | **508.4** | 334.5 | **843.0** |
| 3 | 151.1 | 51.6 | 3.7 | **330.7** | 243.4 | **574.2** |
| 4 | 352.5 | 77.8 | 7.4 | **549.7** | 260.6 | **810.4** |
| 5 | 140.2 | 81.0 | 12.2 | **344.6** | 293.1 | **637.8** |

轮询统计：`polls 231 · changed 37 · ocr_runs 8 · same_text_skips 0 · tts_jobs 5`。
另一次带 `--proof` 的诊断运行（截图用，不计入干净数据）：`polls 213 · changed 16 · ocr_runs 4`，3 句；
其中 "Let's go home, Sara!" 经术语表译作 "我们回家吧,纱良!"；对话结束后切到探索画面时曾把界面上的
"Move" 误当成一句台词（OCR 区域内的地图 UI，规则未覆盖，见下）。

### 同时人工确认过的行为

- 名字框（对话框上方左侧）被拆成说话人：名字框是 `speaker_name` 子区域，整块对话区从名字框顶部
  （y=0.596）一直框到对话框底部；Joe/Sara 全部正确路由到男/女声，`???`、`Mr. Blue`、`Ms. Red` 也在
  `voices` 里有对应项。
- **`region.exclude` 死区**：左下角常驻的半透明「Data」存档按钮（客户区 x 8..204、y 522..622）与右侧选项框
  （x 636..807、y 373..443）在每帧对话里都会被 OCR 检出（`Data` 与 `L` 两行，以及选项文字）；规则声明两个
  死区后，OCR 行中心落进去即被丢弃——本次会话 5 句的原文/译文里都没有它们。单元测试 `ExcludeZoneTests` 3 项覆盖。
- Z 键翻页在覆盖层存在时照常生效（覆盖窗不抢焦点/点击穿透）。
- 截图对照：`docs/media/yttd_before.png`（原文 "Alright! Bragging complete...."）与
  `docs/media/yttd_after.png`（同一句，覆盖后 "罢! 说完了..."，由 `--proof` 在会话开始 3.6 s 时截取）。

### 已知偏差

- **OCR 准确率低于 1080p 的 Ren'Py 游戏**：24 px 字体的 PP-OCR 行框偶尔重叠——大写 `I` 读成 `T`/`V`、
  两个单词粘连（`sawher`、`swallowa`）、引号/撇号丢失；第 3 句只读出前半句。这是 OCR 行级错误，翻译随之变差。
  规则 `known_issues` 与 README 均已写明。曾尝试把裁剪放大 1.5×/2× 再 OCR，结果相近或更差，未采用。
- 探索模式（非对话）下地图界面上的文字（如 "Move"）若落在对话区内会被当成正文 OCR 一次；这是通用限制
  （规则只能描述区域，不能描述场景状态）。
- 选项框里的选项文字不翻译（被死区屏蔽，只翻译对话正文）。
- 与 Learn to Code RPG 一样，`--proof` 会短暂放开截屏排除，可能多 OCR 一次自己的中文（只影响诊断会话）。

### 探索过但未纳入规则库的游戏

| 游戏 | 引擎 | 结论 |
|---|---|---|
| Ib 1.07 英文版（RPG Maker 2000 VALUE!，640×480） | RPG Maker 2000 | 对话框几何已测准（去掉左侧头像的 0.255..0.98 × 0.725..0.965），已写出一份通过校验的规则；但 15 px 像素字体 OCR 错字太多（"We1 re"，"1 5"，"eTeIL"，"yo 11 enloy"），Argos 译文不可用；放大 2×/3×、NEAREST、二值化、加黑边都试过未解决，因此**不随仓库发布** |
| Beneath a Steel Sky CD 版（ScummVM 2026.4.0，960×720 窗口） | ScummVM（Virtual Theatre） | 可启动（`scummvm.exe --no-fullscreen --scale-factor=3 --path=<dir> sky`），但开场过场后未能稳定推进到带字幕的对话；未写规则 |
