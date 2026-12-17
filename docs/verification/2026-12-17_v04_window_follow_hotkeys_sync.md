# 2026-12-17 · v0.4.0 跟随窗口 / 自定义快捷键 / 规则同步 / 模型自检 / 历史导出 / 安装程序 · 实测记录

v0.4.0 的新能力在同一台机器上实测（RTX 4090，Windows 11 26200，1920×1080）。
真实游戏是 Your Turn To Die 英文免费版（RPG Maker MV / NW.js `Game.exe`，规则 `rules/games/your-turn-to-die.json`）；
屏幕上的台词是开场独白那句 "Just a random question, but you know what a majority vote is?"。
验证脚本是临时写的一次性驱动（不随仓库发布），通过 Win32 消息移动 / 缩放 / 最小化游戏窗口、发送全局快捷键、
读取覆盖窗矩形与可见性；启动器用 `--proof` 截图，`--session-json` 写会话快照。

## 1. 覆盖层跟随窗口（移动 / 缩放 / 最小化）

### 1.1 移动 + 最小化 + 自定义快捷键（同一会话）

配置 `GAMEL10N_HOME=<临时目录>`，其中 `config.json` 把四个快捷键改成 `Ctrl+Alt+F9/F10/F11/F12`。

| 动作 | 观察结果 |
|---|---|
| 启动器启动 | 日志显示实际注册的快捷键（F9–F12）；按默认键 `Ctrl+Alt+G` **没有**反应，覆盖窗数仍为 1（自定义配置生效） |
| 游戏窗口移动 (+140, +110) | 覆盖层矩形与新的游戏客户区矩形完全一致（差值 0）；`--proof` 截图 `v04_proof_moved.png` 中文仍贴在对话框原位（=`docs/media/window_follow.png`）；移动前 `v04_proof_before.png` 中文位置正确 |
| 最小化游戏窗口 | 可见的分层覆盖窗数量 1 → **0**；`Ctrl+Alt+F10` 等键仍由启动器接收 |
| 恢复游戏窗口 | 可见覆盖窗数量 0 → **1**，重新贴合且重新识别出中文（`v04_proof_restored.png`）；随后按 F12 重译当前句、F9 停止并立即写出会话快照 |

原始快照：[`2026-12-17_v04_window_follow_session.json`](2026-12-17_v04_window_follow_session.json)——
`polls 315 · changed 11 · ocr_runs 4 · tts_jobs 4 · geometry_events 1`。

诚实说明：这次是诊断会话（带 `--proof`），`--proof` 截图时覆盖层短暂对截屏可见，实时循环把刚画上去的中文
OCR 了一次，快照第 2 条是这条「？？? 随便问个问题，但你知道一个多数决是什么吗？」假记录（语音走了 `*` 默认音色）。
这是 `--proof` 的已知副作用，正常会话（不开 `--proof`）不会发生；见 README「踩过的坑」与 `docs/TECH_STACK.md`。

### 1.2 缩放跟随（独立会话）

同一个游戏窗口，用 `MoveWindow` 依次把客户区改成 1084×781 → 816×624 → 1184×811，每次等覆盖层稳定后 `--proof` 截图：

| 客户区 | 覆盖层矩形 | `--proof` 截图尺寸 | 结果 |
|---|---|---|---|
| 1084×781 | 1084×781 | 1084×781 | 中文覆盖在对话框内 |
| 816×624 | 816×624 | 816×624 | 游戏按新窗口重新缩放，覆盖层同步变小并重新 OCR / 排版 |
| 1184×811 | 1184×811 | 1184×811 | 覆盖层再次同步，中文覆盖正确的对话框位置 |

原始快照：[`2026-12-17_v04_resize_session.json`](2026-12-17_v04_resize_session.json)——
`polls 186 · changed 10 · ocr_runs 3 · tts_jobs 3 · ignored_lines 0 · geometry_events 2`（两次尺寸变化），
每次缩放后刚好各 1 次 OCR。1184×811 的 `--proof` 截图里说话人 `???` 名字框被 `--proof` 自身的 OCR 副作用干扰
（同样是诊断截图的问题，覆盖层与译文本身正确）。

## 2. 自定义快捷键（干净复跑，无会话中截图）

上一节 1.1 的驱动脚本在会话中途对「对话历史」窗口做了一次 `PrintWindow`，之后的 F11 / F9 看起来「没生效」。
去掉该截图重跑（`v04_live2.py`，同样的 F9–F12 配置）：

| 动作 | 观察结果 |
|---|---|
| F11 第 1 次 | 对话历史窗口出现（True） |
| F11 第 2 次 | 窗口关闭（False） |
| F12 | 追加一条重译记录（2 条 → 3 条，翻译 0 ms 缓存命中） |
| F9 | 覆盖层消失（0 个），立即写出会话快照，启动器退出码 0 |

原始快照：[`2026-12-17_v04_hotkeys_session.json`](2026-12-17_v04_hotkeys_session.json)（2 条 OCR 记录：
`polls 303 · changed 4 · ocr_runs 2 · tts_jobs 2 · geometry_events 0`）。
另：`HotkeyManager` 单独脚本连续 5 轮注册 / 接收自定义组合全部成功。

## 3. 「快捷键设置」窗口（真实 Tk）

| 操作 | 观察结果 |
|---|---|
| 输入非法值 `xyz` 点「保存并应用」 | 窗口内红字报错、窗口保持打开、保存回调未触发 |
| 输入重复组合 | 报错提示重复 |
| 输入 `alt + ctrl + t` 保存 | 规范化为 `Ctrl+Alt+T`，窗口关闭，回调收到干净的四项；写出的 `config.json` 为 LF |
| 单元测试 | `sanitize_config` 对缺失 / 损坏 / 非法 / 重复 / 越界值全部回退默认并给出中文告警；`config.json` 往返读写 |

截图：`docs/media/settings.png`（真实启动器 + 快捷键设置窗口）。

## 4. 规则一键同步（真实网络）

| 命令 | 观察结果 |
|---|---|
| `python -m app.rules_sync --home <临时目录> --dry-run` | `新增 2`，未写文件 |
| 再次执行（不带 `--dry-run`） | 写出 `learn-to-code-rpg.json`、`your-turn-to-die.json` 两份 |
| 第三次执行 | `未变 2` |
| 启动器 `--sync-rules`（全新 `GAMEL10N_HOME`） | 写入同样两份文件；界面日志「规则同步完成：新增 2 · 更新 0 · 未变 0」并逐条列出新增规则，状态栏显示「规则库已同步」 |

截图：`docs/media/sync_rules.png`。离线行为（列表拉取失败抛 `SyncError`、单条非法只跳过）由单元测试 `RulesSyncTests` 覆盖。

## 5. 模型自检与缺失提示条

| 场景 | 观察结果 |
|---|---|
| 正常环境 `python -m app.preflight` | Kokoro 目录与 Argos en→zh 均就绪，退出码 0 |
| 正常启动启动器 | 日志「离线模型自检通过：Kokoro 中文配音、Argos 翻译 en→zh 已就绪。」 |
| `GAMEL10N_KOKORO_DIR` 指向不存在目录启动启动器 | 窗口底部出现黄色提示条（y=677，高 50，位于状态栏上方不被裁切）+「下载缺失模型（约 440 MB）」按钮；日志列出缺失的两个文件；截图 `docs/media/model_banner.png` |

「点按钮 → 新控制台跑 `fetch_models.py` → 完成后自动复检」这条完整链路没有在现场真的下载 440 MB 重测
（模型本机已齐全，且下载脚本本身在 v0.2 已实测过）；线程与事件接线由代码审查 + 启动器日志确认。

## 6. 对话历史导出 TXT

真实 Tk `HistoryWindow` 写入 2 条记录、点导出 → 文件 104 字节：UTF-8 BOM + CRLF，内容：

```text
[1] Interviewer: Hello there!
    → 你好！

[2] General Kenobi.
    → 肯诺比将军。
```

窗口提示行显示当前实际的「对话历史」快捷键（自定义后随之变化）。导出前的窗口截图（4 行、带「导出对话（TXT）」
按钮与自定义快捷键提示）在临时记录里；`docs/media/history.png` 是 v0.3 拍摄的同类窗口。

## 7. 安装程序（`JaL10n-v0.4.0-Setup.exe`，4,520,448 字节）

用 ctypes `SendMessage` 驱动 WinForms 控件做端到端测试（`v04_installer_test.py`）：

| 步骤 | 观察结果 |
|---|---|
| 静默安装 `/S /DIR=<临时目录>` | 退出码 0，约 0.2 s；解压 100 个文件 = zip 内 99 个（逐文件 SHA-256 与 zip 完全一致）+ 生成的 `uninstall.cmd` |
| `uninstall.cmd`（静默安装目录） | 退出码 0；安装目录与 `%TEMP%\JaL10n-uninstall.cmd` 在约 2 s 内都被删除 |
| GUI 启动 | 窗口标题 `JaL10n 安装程序 0.4.0`，586×369；截图 `docs/media/installer.png` |
| 改安装目录、取消勾选「立即运行首次设置」、点「开始安装」 | 解压完成，弹出「JaL10n 0.4.0 已安装到：…」消息框（未勾选时提示先运行 `setup_windows.cmd`）；主窗口进度 100%、状态「安装完成。」、只剩「完成」按钮 |
| 安装结果 | 100 个文件齐全；桌面 `JaL10n.lnk` 与开始菜单 `JaL10n.lnk` 存在；`HKCU\...\Uninstall\JaL10n` 写入 DisplayName / DisplayVersion / InstallLocation / UninstallString |
| 点「完成」 | 进程退出码 0 |
| `uninstall.cmd`（GUI 安装目录） | 退出码 0；安装目录、两个快捷方式、注册表卸载项全部清除，恢复测试前状态（测试前后均确认桌面原本没有同名快捷方式） |

未在这次实测中覆盖：勾选「立即运行首次设置」后真的弹出 `setup_windows.cmd` 并完整装一遍依赖（会重新建 venv、
联网装包，耗时且环境已有依赖，未重跑）；`setup_windows.cmd` 本身在 v0.2 已实测。
安装程序的界面文字是 UTF-8 源码经 `csc /codepage:65001` 编译，截图中中文显示正常。

## 8. 单元测试与 lint

- `python -m ruff check .`：通过。
- `python -m unittest discover -s tests -t .`：**108 项全部通过**（v0.3 的 72 项 + v0.4 新增 36 项：
  配置读写与容错、快捷键校验、规则同步、模型自检、覆盖层改尺寸 / 最小化 / 缓存重绘、实时循环几何跟踪、
  历史导出格式、清理旧数据等；全部不需要 GPU / 模型 / 网络 / 真实全局快捷键）。
- 规则校验：`rules/games/your-turn-to-die.json` 与 `learn-to-code-rpg.json` 0 error / 0 warning；
  两份示例规则仍按预期只有「区域未验证」告警。

## 9. 没在这次实机里覆盖到的部分

- 启动器工具栏上的六个按钮没有逐一用真实鼠标点击（部分通过 `--open-settings` / `--sync-rules` 命令行参数或
  Tk 控件的 `.invoke()` 验证）；快捷键设置窗口、历史导出窗口是真实 Tk 实例，但按钮回调是脚本触发而非物理点击。
- 多显示器之间拖动游戏窗口、游戏自己切换分辨率 / DPI 的跟随没有测（只测了 `MoveWindow` 改变尺寸与同屏移动）。
- 规则同步只用当前两份官方规则测过；「单条规则非法被跳过」只有单元测试（假数据）覆盖。
- 模型下载按钮的完整下载流程未现场重跑（见第 5 节）。
