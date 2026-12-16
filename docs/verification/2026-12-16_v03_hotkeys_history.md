# 2026-12-16 · v0.3.0 热键 / 对话历史 / 覆盖层显隐 / 重译当前句 · 实机记录

v0.3.0 新增的交互能力在两款真实游戏上实测（同一台机器：RTX 4090，Windows 11 26200，1920×1080）。
游戏来源与前两条记录相同（`LearnToCodeRPG-main` + Ren'Py 8.6.2 SDK；Your Turn To Die 英文免费版 `Game.exe`）。

## 1. 全局快捷键注册

启动器日志（`--select custom:learn-to-code-rpg --auto-start`）：

```
15:04:51  全局快捷键已就绪：Ctrl+Alt+G · Ctrl+Alt+O · Ctrl+Alt+H · Ctrl+Alt+R
15:04:51  开始会话：Learn to Code RPG  ·  窗口 Learn to Code RPG [renpy.exe]
15:05:02  引擎就绪（10.34 s）：OCR=cuda  翻译=argos:en->zh  配音=cuda  音频=声卡
```

`RegisterHotKey` 四个默认键全部注册成功；`app/hotkeys.py` 的解析/格式化/非法输入由 5 项单元测试覆盖。
（另在无窗脚本里实测过按键事件 → `Ctrl+Alt+O/H/R/G` 依次回调 `overlay / history / retranslate / toggle`。）

## 2. 实测会话 A：Learn to Code RPG（Ren'Py，新游戏开场 Interviewer 对话）

操作脚本在覆盖层出现后按时间顺序发送：`Enter` 推进台词 → `Ctrl+Alt+H` 开/关历史窗口 →
`Ctrl+Alt+O` 隐/显覆盖层 → `Ctrl+Alt+R` 重译 → `Ctrl+Alt+G` 停止 → `Ctrl+Alt+G` 重新开始 → 关闭启动器。

| 动作 | 观察结果 |
|---|---|
| 窗口启动 | 启动器主窗口（含「对话历史」按钮与快捷键提示行）截图见 `docs/media/launcher.png` |
| `Ctrl+Alt+H`（第 1 次） | 枚举到标题为 `JaL10n · 对话历史` 的窗口；截图 `docs/media/history.png`（2 行：Interviewer / U-um...） |
| `Ctrl+Alt+H`（第 2 次） | 窗口消失（枚举为 None） |
| `Enter` 推进 | 新台词被翻译并上屏：第 2 句 "U-um... I definitely am. I'm just a bit nervous.." → "我绝对是 我只是有点紧张..." |
| `Ctrl+Alt+R` | 当前句被重新识别/翻译，追加一条内容相同的记录：翻译 0 ms（缓存命中）、OCR 280 ms、上屏 444 ms、首音频 650 ms |
| `Ctrl+Alt+G`（停止） | 覆盖层窗口消失；写出会话快照（4 条记录：3 句台词 + 1 次重译） |
| `Ctrl+Alt+G`（再开） | 1.1 s 后覆盖层重新出现（引擎缓存复用），当前句 "Don't sweat it!..." 直接上屏（翻译 0 ms）；`Enter` 后下一句 "How about we start with your name?" → "我们从你的名字开始吧?" 上屏 766 ms / 首音频 1034 ms |

停止时快照：`polls 160 · changed 25 · ocr_runs 4 · tts_jobs 4`，OCR 483–569 ms，检测→上屏 693–832 ms，
检测→首句语音 935–1066 ms（与 v0.2 干净运行的量级一致）。
原始快照：[`2026-12-16_v03_learn_to_code_rpg_session.json`](2026-12-16_v03_learn_to_code_rpg_session.json)
（3 句台词 + 1 次 `Ctrl+Alt+R` 重译）。

## 3. 实测会话 B：Your Turn To Die（RPG Maker MV，开场独白场景）

| 动作 | 观察结果 |
|---|---|
| `Ctrl+Alt+H`（开） | 历史窗口出现，截图 3 行：说话人 `???` / `—` / `???`，各带 OCR 原文、译文、上屏 ms、音色 `zf_xiaoni`/`zf_xiaoxiao` |
| `Ctrl+Alt+H`（再按） | 历史窗口关闭（枚举为 None） |
| `Ctrl+Alt+G`（停止） | 覆盖层销毁；快照 `polls 181 · changed 14 · ocr_runs 6 · tts_jobs 6`，其中第 5、6 条为同一句（`Ctrl+Alt+R` 重译），第 6 条翻译 0 ms、OCR 308 ms、上屏 457 ms、首音频 800 ms |
| `Ctrl+Alt+G`（再开） | 1.1 s 后覆盖层出现，并翻译屏幕当前句（上屏 467 ms、首音频 817 ms） |

原始快照：[`2026-12-16_v03_your_turn_to_die_session.json`](2026-12-16_v03_your_turn_to_die_session.json)。

### 覆盖层显隐（`Ctrl+Alt+O`，用启动器 `--proof` 截图对照）

覆盖层平时对屏幕截取不可见（`WDA_EXCLUDEFROMCAPTURE`），`--proof` 只在截图的一瞬间放开 120 ms。
三轮独立会话（同一句 "Just a random question, but you know what a majority vote is?"）：

| 运行 | 操作 | `--proof` 截图 |
|---|---|---|
| A | 不操作 | 显示中文覆盖 "随便问个问题,但你知道一个多数决是什么吗?" → `docs/media/yttd_overlay_shown.png` |
| C | 会话稳定后按 `Ctrl+Alt+O` | 覆盖消失，只剩游戏原文（"majority vote" 仍为橙红色高亮）→ `docs/media/yttd_overlay_hidden.png` |
| B | 隐藏后再按 `Ctrl+Alt+O` | 中文覆盖重新出现（从缓存重绘） |

## 4. 没在这次实机里覆盖到的部分

- **`region.ignore`（`^Move$`）**：YTTD 这条规则已写入并通过校验（0 error / 0 warning），但本次进入的是开场独白场景，
  屏幕上没有出现探索模式的 "Move" 标签，所以运行快照里 `ignored_lines = 0`；过滤逻辑本身由单元测试
  `IgnorePhraseTests`（6 项）与 `ManifestIgnoreValidationTests`（3 项）覆盖。
- **隐藏期间出现新台词再恢复显示**：这次 YTTD 的 Z 键在选项框打开时没有推进台词，所以只验证了
  "同一句隐藏 → 恢复"；隐藏期间 `render` 会缓存 items、`set_hidden(False)` 会用缓存重绘，这条路径是代码层面的，
  没有单独截图。
- **尝试过的方法**：用 `PrintWindow(PW_RENDERFULLCONTENT)` 直接截取分层覆盖窗得到的是单色（分层透明窗不通过
  PrintWindow 绘制），所以显隐验证改用 `--proof`。
- 这次 YTTD 的开场独白用了风格化字体，OCR 误读明显（如 `SOk >- 7 Test`），是已知 24 px 字体局限的又一次体现；
  Learn to Code RPG 的 1080p 字体则全部识别正确。
