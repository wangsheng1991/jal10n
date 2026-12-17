# Changelog / 更新日志

本项目的主要变更都记录在这里。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

## [0.4.0] — 2026-12-17

向「装好就能一直用」靠近的一次迭代：覆盖层跟随窗口、快捷键可配置、规则一键同步、
模型自检、历史导出，以及一个单文件 Windows 安装程序。

### Added

- **覆盖层跟随游戏窗口**（`app/overlay.py`、`app/live.py`）：会话运行中持续跟踪游戏客户区矩形，
  窗口移动 → 覆盖层同步平移并立即重绘缓存内容；窗口缩放 → 覆盖层同步改尺寸并按新尺寸重新识别；
  窗口最小化 → 覆盖层自动隐藏，恢复后重新贴合。会话统计新增 `geometry_events`。
  `set_rect` / `set_minimized` 对同一矩形去重，最小化期间不渲染。
- **快捷键可配置**（`app/config.py`、`app/settings.py`）：
  - 用户配置保存在 `~/.jal10n/config.json`（`GAMEL10N_HOME` 可改根目录）。缺省、损坏或非法值
    都会安全回退到默认值并在日志里给出中文提示；支持 `overlay.max_font_px`（10–72）与
    `overlay.padding_px`（0–40）对覆盖层样式做微调（只覆盖显式写出的项，未写的沿用规则里的样式）。
  - 启动器新增「快捷键设置」窗口：四个动作（开始/停止、覆盖层显隐、对话历史、重译当前句）
    各自可改（「清除」后重新输入）、可一键恢复默认；保存前校验格式与重复，错误就地红字提示；
    保存后立即重新注册全局快捷键并写入配置文件（`--open-settings` 可在启动时打开）。
- **规则库一键同步**（`app/rules_sync.py`）：启动器「同步规则」按钮（或
  `python -m app.rules_sync [--home PATH] [--dry-run]`）从仓库 `rules/games/` 拉取全部规则，
  逐个按 schema 校验后写入 `~/.jal10n/rules/<slug>.json`；统计新增 / 更新 / 未变 / 跳过，
  单条非法规则只跳过不中断，列表拉取失败会明确报错。
- **离线模型自检与下载引导**（`app/preflight.py`）：启动器启动后自动检查 Kokoro 配音模型
  （`kokoro-v1.0.onnx` + `voices-v1.0.bin`）与 Argos en→zh 翻译包；缺失时在窗口底部显示黄色提示条与
  「下载缺失模型（约 440 MB）」按钮（在新控制台窗口运行 `scripts/fetch_models.py`，完成后自动复检），
  日志同时列出缺失项。命令行 `python -m app.preflight` 返回 0/1。
- **对话历史导出 TXT**（`app/history.py`）：历史窗口新增「导出对话（TXT）」按钮，保存为带 BOM 的
  UTF-8（Windows 记事本直接可读）：
  ```text
  [1] Speaker: Original line
      → 中文译文
  ```
  窗口提示行会显示当前实际的「对话历史」快捷键。
- **Windows 单文件安装程序**（`scripts/installer/Setup.cs`、`scripts/build_installer.py`）：
  `dist/JaL10n-v0.4.0-Setup.exe`（约 4.5 MB）内嵌源码压缩包。图形界面可选安装目录（默认
  `%LOCALAPPDATA%\JaL10n`）、解压并创建桌面 / 开始菜单快捷方式、写入当前用户的「应用和功能」卸载项、
  可勾选立即运行 `setup_windows.cmd` 完成首次设置（创建 `.venv`、装依赖、下模型）；
  附带 `uninstall.cmd`（撤销快捷方式、卸载项并自删安装目录）。支持静默安装
  `Setup.exe /S /DIR=C:\path`。安装包仍要求本机已有 Python 3.10+ x64，不自带 Python 运行时。
  `scripts/build_installer.py` 用系统自带的 .NET Framework 4.x `csc.exe` 编译（`--rebuild-zip`
  可同时重建源码包），并把安装包哈希追加到 `SHA256SUMS.txt`。
- `app/launcher.py`：`--proof` / `--proof-at` 改为可重复传入多组；新增 `--no-restore-proof`
  （最小化状态截图用）、`--open-settings`、`--sync-rules`。

### Changed

- 启动器工具栏从 4 个按钮增加到 6 个（新增「同步规则」「快捷键设置」）；运行会话期间同步按钮禁用。
- 启动器日志框高度固定为 12 行并把底栏改为先于主体布局，修复底部状态栏在部分 DPI 下被挤出窗口的问题；
  模型缺失提示条固定在状态栏上方。
- `app/__init__.py` 与 `rules.py::CLIENT_VERSION` 升到 `0.4.0`。
- 单元测试从 72 项增加到 108 项（配置读写与容错、快捷键校验、规则同步、模型自检、覆盖层改尺寸/最小化、
  真实 Tk 历史导出格式等，全部不需要 GPU / 模型 / 网络 / 真实全局快捷键）。

### Fixed

- 窗口移动 / 缩放 / 最小化后覆盖层不再停留在旧位置。
- 启动器状态栏不再被裁切。

## [0.3.0] — 2026-12-16

面向「常用工具该有的都有」的一次迭代：补齐同类项目（RSTGameTranslation / LunaTranslator 等）
里玩家最常用的操作方式，并补上仓库的发布、贡献与安全文档。

### Added

- **全局快捷键**（`app/hotkeys.py`，Win32 `RegisterHotKey`，不需要管理员权限）：
  - `Ctrl+Alt+G` 开始 / 停止会话
  - `Ctrl+Alt+O` 显示 / 隐藏覆盖层（不停止会话，游戏原文可见；再按恢复）
  - `Ctrl+Alt+H` 显示 / 隐藏「对话历史」窗口
  - `Ctrl+Alt+R` 重新识别并翻译屏幕上当前这句台词
  - 启动器里会显示实际注册成功的快捷键；被其它程序占用而注册失败的会在日志里提示；`--no-hotkeys` 可关闭。
- **对话历史窗口**（`app/history.py`，对照 RST 的 ChatBox）：序号、说话人、OCR 原文、中文译文、
  上屏延迟、所用音色；双击一行复制译文；启动器工具栏新增「对话历史」按钮，`--open-history` 可在启动时打开。
- **覆盖层显隐开关**（`app/overlay.py`）：缓存最近一次渲染内容，隐藏后恢复无需重新识别。
- **规则字段 `region.ignore`**：一组正则，对 OCR 每一行去掉首尾空白后的文本做匹配，命中即丢弃
  （例如 Your Turn To Die 探索模式落在对话区里的 "Move" 标签，规则里已加入 `^Move$`）；
  `manifest/validate.py` 对非法正则在告警。与 `region.exclude`（矩形死区）互补。
- 发布流程：`.github/workflows/release.yml`（推 `v*` 标签时跑 lint + 单测 + 打包并创建 GitHub Release）、
  `scripts/build_release.py`（生成 `dist/JaL10n-v<版本>.zip` 与 `SHA256SUMS.txt`）。
- 仓库工程化：`pyproject.toml`（ruff 配置，CI 增加 lint 步骤）、`.gitattributes`、Dependabot（pip + GitHub Actions）、
  Issue 模板（问题反馈 / 功能建议 / 配置入口）、`CHANGELOG.md`、`ROADMAP.md`、`SECURITY.md`、
  `CODE_OF_CONDUCT.md`、`docs/FAQ.md`；README 增加徽章、下载说明、快捷键表、同类项目对比表。

### Changed

- `app/__init__.py` 增加 `__version__ = "0.3.0"`（`scripts/build_release.py` 与启动器打包共用）。
- `rules/games/your-turn-to-die.json`：对话区新增 `ignore: ["^Move$"]`，`provenance.client_version` 更新为 0.3.0。
- 清理 13 处 ruff 检出的未使用导入 / 变量（行为不变）。
- 单元测试从 49 项增加到 72 项（快捷键解析/格式化 5、历史行格式化 3、忽略正则 6、忽略正则 schema 校验 3、覆盖层显隐状态机 4、重译事件与版本号等）。

## [0.2.0] — 2026-12-15

首次公开发布：可用的桌面启动器 + 全离线引擎。

### Added

- 桌面启动器（Tk 深色界面）：规则库列表、已装游戏扫描、一键开启 / 停止并还原、框选对话区与说话人、
  导出规则草稿、运行日志与统计。
- 实时循环：80 ms 轮询 + ROI 帧差跳帧 + 稳定确认（打字机逐字显示不误 OCR）。
- 离线 OCR（RapidOCR / ONNX，CUDA 优先、CPU 自动回退，按真实 provider 判定）、
  离线翻译（Argos en→zh + 术语表占位符 + 缓存）、原位覆盖层（色键透明、点击穿透、截屏自排除）、
  角色音色路由的中文配音（Kokoro-82M 流式合成 + 声卡播放，无设备时静音 sink）。
- 规则库 schema v1 + `manifest/validate.py` 语义校验；`region.exclude` 矩形死区。
- 两款实机验证游戏规则：Learn to Code RPG（Ren'Py，1739×978）与 Your Turn To Die（RPG Maker MV，816×624）。
- 文本钩子传输层（剪贴板监听 + 进程内队列）、faster-whisper 配音可懂度校验、合成假游戏基准。
- 中文 / 英文 README、43 秒实机演示视频、CI（windows-latest 单测 + 规则校验）、MIT 许可与第三方声明。
