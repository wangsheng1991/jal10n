# Changelog / 更新日志

本项目的主要变更都记录在这里。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
版本号遵循 [语义化版本](https://semver.org/lang/zh-CN/)。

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
