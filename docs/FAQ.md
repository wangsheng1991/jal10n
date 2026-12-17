# 常见问题 / FAQ

## 安装与运行

**Q：需要 API Key、联网或注册账号吗？**
不需要。识别（RapidOCR）、翻译（Argos en→zh）、配音（Kokoro-82M）都跑在本机，运行时不访问网络。
只有第一次用 `setup_windows.cmd` / `scripts/fetch_models.py` 下载依赖与模型时需要联网。

**Q：安装程序怎么用？它自带 Python 吗？**
[Releases](https://github.com/wangsheng1991/jal10n/releases) 提供 `JaL10n-v0.4.0-Setup.exe`（约 4.5 MB）和
`JaL10n-v<版本>.zip`（源码快照，约 4.5 MB）。Setup.exe 会解压程序到所选目录（默认 `%LOCALAPPDATA%\JaL10n`）、
建桌面 / 开始菜单快捷方式、写入当前用户的卸载项，并可选立即运行 `setup_windows.cmd` 完成首次设置
（建 `.venv`、装依赖、下载约 440 MB 模型）。**它不自带 Python 运行时**：电脑上需要已有 64 位 Python 3.10+
并在首次设置时联网；装好之后日常使用全离线。自带 Python 的离线免安装包在 [ROADMAP.md](../ROADMAP.md) 里。

- 静默安装：`JaL10n-v0.4.0-Setup.exe /S /DIR=C:\path\to\JaL10n`（只解压文件并写 `uninstall.cmd`，不建快捷方式）。
- 卸载：Windows「应用和功能」里的 JaL10n，或运行安装目录里的 `uninstall.cmd`——删除桌面/开始菜单快捷方式、
  注册表卸载项，并在约 2 秒后删除安装目录本身（`~/.jal10n/` 里的规则、模型、配置不会被删，需要的话手动清理）。
- 也可以不用安装程序：下载 zip 解压后运行 `setup_windows.cmd`，再运行 `run_launcher.cmd`。

**Q：会修改游戏文件吗？会封号吗？**
不会。工具只做屏幕截图，在一个独立的置顶透明窗口里画中文，并把配音输出到声卡；
不改游戏目录、不注入进程、不读写游戏内存。停止后覆盖层直接消失。它不适用于带内核级反作弊
（EAC / BattlEye / Vanguard 等）的游戏，规则校验器也会拒绝这类规则。

**Q：支持 macOS / Linux 吗？**
暂不支持，目前只用到了 Windows 的截屏与窗口 API。

## 游戏与规则

**Q：我的游戏不在规则库里怎么办？**
启动器左侧点「选择任意窗口（未收录游戏）」→ 选中游戏窗口 → 点「框选对话区」拖出对话框 →
（可选）「框选说话人」框住名字那一行 → 直接开跑。规则会自动保存到 `~/.jal10n/rules/`。
想贡献给所有人：点「导出规则草稿（提交 PR）」，按 [CONTRIBUTING.md](../CONTRIBUTING.md) 提 PR。

**Q：为什么我的游戏没有中文覆盖，或者覆盖层看不见？**
1) 游戏必须是**窗口化或无边框窗口**，独占全屏下分层覆盖窗不可见。
2) 先确认启动器找到的是正确的游戏窗口（左侧选中后右侧能看到窗口标题）。
3) 框选对话区时要把「说话人名字 + 正文」都框进去；只框一部分会导致 OCR 读不到整句。
4) 会话中移动 / 缩放游戏窗口时覆盖层会自动跟随，最小化时自动隐藏、恢复后重新贴合；但在多显示器间拖动、
   或游戏切换分辨率 / DPI 之后如果对不上，停止后重开即可。

**Q：对话框里的常驻按钮/水印/选项框被当成台词翻译了怎么办？**
两种工具互补：
- `region.exclude`：矩形死区（按游戏客户区归一化坐标），落进死区中心的 OCR 行被丢弃——适合固定在某一处的按钮/选项框。
- `region.ignore`：正则列表，对每行 OCR 文本匹配，命中即丢弃——适合位置会变或形状不规则的非台词文字（如探索模式的地图标签）。
  例：`"ignore": ["^Move$"]`。只忽略整行时请加 `^...$` 锚点；不规则正则会在 `manifest/validate.py` 里告警。

**Q：为什么有些句子 OCR 读错字（漏空格、把 `I` 读成 `T`/`V`）？**
低分辨率游戏字体（例如 24 px 的 RPG Maker MV UI 字体）是 PP-OCR 的弱项，译文质量会随之下降。
规则里的 `known_issues` 和 `docs/verification/` 会如实记录。1080p 的 Ren'Py 游戏没有这个问题。
如果你有更好的 OCR 预处理或引擎方案，欢迎提 PR。

**Q：名字翻译每次都不一样 / 专有名词翻错？**
在规则的 `glossary` 里加词条（`source` → `target`），翻译前会换成占位符保护、译后还原，
人名和术语就不会漂移。`known_issues` 只是给读者看的，不参与运行。

## 快捷键与界面

**Q：有哪些快捷键？**
| 快捷键 | 作用 |
|---|---|
| `Ctrl+Alt+G` | 开始 / 停止会话 |
| `Ctrl+Alt+O` | 显示 / 隐藏覆盖层（不停止会话；再按恢复） |
| `Ctrl+Alt+H` | 显示 / 隐藏「对话历史」窗口 |
| `Ctrl+Alt+R` | 重新识别并翻译屏幕上当前这句台词 |

快捷键是全局的（游戏在前台也生效），以上是默认值。

**Q：怎么改快捷键？**
启动器工具栏点「快捷键设置」：四个动作各有一个输入框，改成任意「修饰键 + 主键」组合（例如 `Ctrl+Shift+F9`、
`Alt+Win+1`，可用键见窗口底部提示），或点「清除」重新输入，或点「恢复默认」。点「保存并应用」前会校验格式与重复，
有错会在窗口里红字提示且不会关闭；保存后立即重新注册全局快捷键，并写入 `~/.jal10n/config.json`。

**Q：快捷键没反应？**
- 用 `--no-hotkeys` 启动时快捷键是关闭的（界面上有提示）。
- 如果被其它程序占用，启动器日志会写「以下快捷键被其它程序占用或无效，未能注册」；关掉占用它的程序后重开启动器，
  或在「快捷键设置」里换一个组合。
- 你改过 `config.json` 的话，非法或重复的条目会自动回退成默认值，日志里会有提示。
- 无论如何，界面上的按钮（一键开启 / 停止 / 对话历史）始终可用。

**Q：「重译当前句」有什么用？**
它会让实时循环忘掉上一句的文本缓存，对屏幕当前画面重新做一次稳定确认 → OCR → 翻译 → 覆盖 + 配音。
适合刚才 OCR 读错了、覆盖层被遮住了，或者想再听一遍当前句的情况。

**Q：对话历史窗口能做什么？**
列出本次会话每一句的序号、说话人、OCR 原文、中文译文、上屏延迟和所用音色；双击一行把译文复制到剪贴板；
点「导出对话（TXT）」把整段对话保存成文本文件（带 BOM 的 UTF-8，Windows 记事本直接可读，每句两行：
`[序号] 说话人: 原文` 与缩进的 `→ 译文`）。不会把任何内容写回游戏。

**Q：覆盖层样式 / 字号能调吗？**
可以在 `~/.jal10n/config.json` 的 `overlay` 里写 `max_font_px`（10–72）和 `padding_px`（0–40），只覆盖你显式写出的项，
没写的沿用规则里的样式；超出范围或类型不对会忽略并在日志里提示。目前还没有可视化调节界面。

**Q：怎么更新规则库？**
启动器工具栏点「同步规则」：从仓库 `rules/games/` 拉取全部规则，逐条按 schema 校验后写入 `~/.jal10n/rules/`，
日志显示新增 / 更新 / 未变 / 跳过。命令行等价：`python -m app.rules_sync`（加 `--dry-run` 只预览不写文件）。
需要能访问 GitHub（走系统代理）；只同步官方规则，你本地框选的规则一般不会被覆盖（与官方同 slug 时会按官方更新）。

**Q：启动时提示缺少模型怎么办？**
启动器会自动检查 Kokoro 配音权重（`~/.jal10n/models/kokoro/` 下的 `kokoro-v1.0.onnx` 与 `voices-v1.0.bin`）
和 Argos en→zh 翻译包。缺失时窗口底部会出现黄色提示条，点「下载缺失模型（约 440 MB）」会在新的命令行窗口里
运行 `scripts/fetch_models.py`，下载完成后启动器自动复检。也可以手动运行：
`python -m app.preflight` 查看缺什么（退出码 0 表示齐全，1 表示缺失）。

## 模型与性能

**Q：怎么知道是否真的在用 GPU？**
启动器右上角的引擎标记会显示 `OCR CUDA` 或 `OCR CPU`。代码以 onnxruntime 实际拿到的 provider 为准，
`RapidOCR(use_cuda=True)` 失败时不会报错而是静默回退 CPU（慢约 7 倍）。
GPU OCR 需要 CUDA 12 的 cuBLAS + cuDNN 9，查找顺序：
`GAMEL10N_CUDA_LIB` → `~/.jal10n/cuda_lib/` → 环境里 CUDA 版 torch 的 `lib` → `%CUDA_PATH%\bin`。

**Q：模型放在哪？怎么离线部署到别的机器？**
| 内容 | 位置 | 覆盖环境变量 |
|---|---|---|
| Kokoro 配音权重 | `~/.jal10n/models/kokoro/`（约 338 MB） | `GAMEL10N_KOKORO_DIR` |
| Argos en→zh | 当前 Python 环境的 `argostranslate` 包目录 | `scripts/fetch_models.py` 安装 |
| 本地规则 | `~/.jal10n/rules/*.json` | `GAMEL10N_HOME`、`GAMEL10N_RULES_DIR` |
| 翻译缓存 | `~/.jal10n/mt_cache.json` | `GAMEL10N_HOME` |
| 用户配置（快捷键、覆盖层微调） | `~/.jal10n/config.json` | `GAMEL10N_HOME` |

`scripts/fetch_models.py --check` 或 `python -m app.preflight` 可自检模型是否齐全；启动器启动时也会自动检查。

**Q：支持哪些语言？延迟大概多少？**
目前只支持英文游戏 → 中文（en→zh），中文配音为普通话。RTX 4090 实测（两款真实游戏）：
台词稳定后到中文上屏约 330–790 ms，到第一句配音出声约 570–1020 ms；CPU 也能跑，OCR 约慢 7 倍。
中端显卡尚未实测。

**Q：为什么没有声音 / 配音去哪里了？**
启动器选项里勾选「中文配音」与「输出到声卡」。没有可用音频设备时播放器会降级为静音 sink（计时口径不变），
启动器日志会提示「声卡不可用，已降级静音」。音色由规则里的 `voices` 决定（精确名字 → `*` 兜底），
可用音色见 `app/tts.py::VOICE_CATALOGUS`。

**Q：能翻译日文 / 其它语种，或用云端大模型吗？**
当前版本只有 en→zh 的离线翻译。`app/translate.py` 里保留了 DeepSeek 的可选 A/B 入口（需要环境变量 `DEEPSEEK_API_KEY`），
但默认路径永远离线、零 Key。多语种在路线图里。

## 贡献与参与

**Q：我不懂代码，能贡献吗？**
能。最有价值的贡献就是一款新游戏的规则 JSON（对话区域坐标、说话人正则、术语表、音色映射），
流程见 [CONTRIBUTING.md](../CONTRIBUTING.md)。另外欢迎补充 [docs/verification/](verification/README.md) 的实测记录、
在 Issue 里反馈使用问题、或帮忙改进文档翻译。

**Q：哪里报告 bug / 提功能建议 / 报告安全问题？**
- Bug：[问题反馈模板](https://github.com/wangsheng1991/jal10n/issues/new?template=bug_report.yml)
- 功能建议：[功能建议模板](https://github.com/wangsheng1991/jal10n/issues/new?template=feature_request.yml)
- 新游戏规则：[游戏适配请求](https://github.com/wangsheng1991/jal10n/issues/new?template=game_request.yml)
- 安全漏洞：请用 [私密安全公告](https://github.com/wangsheng1991/jal10n/security/advisories/new)，见 [SECURITY.md](../SECURITY.md)
