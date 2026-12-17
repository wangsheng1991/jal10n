# 贡献指南 / Contributing

欢迎贡献游戏规则、引擎改进与翻译术语。**规则库 PR 不需要写代码**，大多数 PR 应该是一份
`rules/games/<slug>.json`。

## 1. 提交一个游戏规则（最需要的贡献）

1. 启动游戏，切到**窗口化或无边框窗口**模式（独占全屏的覆盖窗不可见）。
2. 打开启动器：双击 `run_launcher.cmd`（或 `python -m app.launcher`）。
3. 左侧点「选择任意窗口（未收录游戏）」，选中游戏窗口。
4. 点「框选对话区」拖出包含**说话人名字 + 正文**的对话框；若名字单独一行，再点「框选说话人」。
   点「一键开启汉化 + 配音」实测：中文是否对齐、是否被反复触发、配音音色是否合理。
5. 点「导出规则草稿（提交 PR）」。草稿在 `~/.jal10n/submissions/<slug>.json`。
6. 把它复制到本仓库 `rules/games/<slug>.json`，填好 `voices`（角色 → `zh_male_calm_01` 等，
   可用音色见 `app/tts.py::VOICE_CATALOGUS`）和 `glossary`（人名/专有名词防机翻漂移）。
7. 本地校验必须通过：

   ```bash
   python manifest/validate.py rules/games/<slug>.json
   ```

8. 在 PR 描述里写清：游戏版本号、分辨率、窗口模式、实测截图或 10 秒录屏。

规则约定：

- 每个文件是一份完整的 manifest 文档，只包含一个 game。
- `provenance.verified_by` 填你的 GitHub 用户名，`verified_at` 是 UTC 时间；
  `provenance.source` 写测试用的版本/来源。`schema-draft` 或留空会被校验器标为"未验证"。
- 不要提交游戏本体文件、截图里的版权素材或破解内容；只提交坐标、正则、术语与音色映射。
- 内核级反作弊游戏（EAC/BattlEye/Vanguard 等）会被 `validate.py` 拒绝，请勿提交。

## 2. 提交代码

```bash
python -m pip install -r requirements-dev.txt     # 单元测试 + lint 只需要这些
python -m ruff check .                            # lint（pyproject.toml：E9/F/W6 正确性规则）
python -m unittest discover -s tests -t . -v      # 108 项，全绿才能提 PR
```

- 发版打包（需要 Windows + .NET Framework 4.x 自带的 `csc.exe`）：
  ```bash
  python scripts/build_release.py       # dist/JaL10n-v<版本>.zip + SHA256SUMS.txt
  python scripts/build_installer.py     # 再加 dist/JaL10n-v<版本>-Setup.exe（--rebuild-zip 同时重打 zip）
  ```
  安装程序源码在 `scripts/installer/Setup.cs`，只能用 C# 5 语法（`csc` 不支持新语法），文件内是 UTF-8 中文。

- 引擎改动请保持"默认全离线、零 API Key"；云端模型只能作为可选 A/B。
- 新行为请补单元测试（不需要 GPU/模型，也不要注册真实全局快捷键），并更新 `README.md` / `docs/TECH_STACK.md` 中受影响的数字。
- 不要写进游戏安装目录；「停止并还原」只能撤掉覆盖窗。
- 新增规则字段必须同步更新 `manifest/schema/v1.json`、`manifest/validate.py`（如需要语义检查）与 `manifest/README.md`。
- 改完记得在 `CHANGELOG.md` 的 `Unreleased` 或对应版本下加一行。

## 3. 报告问题

用仓库的 Issue 模板，附上：游戏名与版本、分辨率、窗口模式、`~/.jal10n/submissions/` 里的规则
（如适用）、启动器日志里的报错行。

---

### English summary

- **Game rules** are plain JSON files in `rules/games/<slug>.json`. Create one from the
  launcher ("导出规则草稿"), validate with `python manifest/validate.py <file>`, and open a PR.
  Include provenance (tester, UTC date, game build, resolution, window mode).
- **Code PRs**: install `requirements-dev.txt`, run `python -m ruff check .` and
  `python -m unittest discover -s tests -t . -v`, stay offline-by-default, never write into game directories,
  add a model-free unit test, and note the change in `CHANGELOG.md`.
- Kernel-level anti-cheat games are policy-blocked and will be rejected by the validator.
