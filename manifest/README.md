# games_manifest.json — 规则库字段说明（schema v1）

一份 JSON 描述**所有**受支持游戏的本地化规则。客户端启动时拉取，按 `id` 或可执行文件名匹配。
所有几何坐标都按**客户区渲染区域归一化到 0–1**，因此 16:9 / 21:9 / 4:3 共用一条记录。

## 顶层

| 字段 | 必填 | 说明 |
|---|---|---|
| `schema_version` | ✅ | 固定 `1`；不兼容变更时升 2，客户端按版本选解析器 |
| `updated_at` | ✅ | ISO 8601 UTC |
| `channel` | | `stable` / `beta`，客户端可只订阅 stable |
| `min_client_version` | | 低于此版本的客户端忽略本文件 |
| `games[]` | ✅ | 游戏条目，见下 |

## 游戏条目 `games[]`

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | ✅ | `steam:292030` / `epic:` / `gog:` / `xbox:` / `custom:<slug>` |
| `title` / `aliases` | ✅ / | 展示名与别名（扫描时做模糊匹配） |
| `platforms[]` | ✅ | `steam` `epic` `gog` `xbox` `standalone` `emulator` |
| `executables[]` | ✅ | `{name, sha1?, arch?}`；`sha1` 用于把钩子绑定到验证过的具体构建 |
| `engine` | | 参考信息（`unity` / `unreal4` / `nitroplus` …），不驱动逻辑 |
| `capture` | ✅ | 见下 |
| `hook` | | 文本钩子配置，见下 |
| `speakers` | | 说话人识别规则，见下 |
| `glossary[]` | | 术语表，见下 |
| `voices[]` | | 角色 → 音色绑定，见下 |
| `overlay` | | 覆盖样式（底板模式、字体、最大字号、行高、内边距） |
| `compatibility` | | `anti_cheat`: `none` / `client_side_only` / `kernel_level`；`kernel_level` 被校验器直接拒绝 |
| `provenance` | | `verified_by` / `verified_at` / `client_version` / `source` / `notes` |

### `capture`

| 字段 | 说明 |
|---|---|
| `display_mode[]` | 已验证可用的显示模式；`exclusive_fullscreen` 只有验证过 DXGI flip-model 捕获才能写，否则校验器告警 |
| `hook_priority` | `hook_first`（默认）/ `ocr_first` / `hook_only` |
| `regions[]` | `{id, label?, kind, rect{x,y,w,h}, text_language?, input?, ocr_profile?, poll_interval_ms?, exclude?, ignore?}` |
| `asr` | `{enabled, language, vad_threshold}`，过场语音听译用 |

`kind`：`dialogue`（正文） / `subtitle` / `speaker_name`（说话人名字条） / `hud` / `menu`，各自独立轮询。
`input`：`ocr` / `hook` / `asr`。
`exclude[]`：区域内部的**死区**（`{x,y,w,h}`，同样按客户区归一化，且必须落在本区域内）。实时循环对对话区 OCR 后，
行框中心落进任一死区的 OCR 行会被丢弃——用来屏蔽叠在对话框上的常驻按钮/水印/选项框（例如 Your Turn To Die 左下角
的「Data」存档按钮与右侧选项框），避免它们变成正文或多余译文。示例：`rules/games/your-turn-to-die.json`。
`ignore[]`：一组正则，对 OCR 每一行去掉首尾空白后的文本做 `re.search` 匹配，命中即丢弃（在 `exclude` 之后、分组之前执行；
钩子文本同样适用）。用来屏蔽位置会变或形状不规则、无法用矩形框掉的非台词文字，例如探索模式画在对话区里的地图标签
`"ignore": ["^Move$"]`（YTTD 规则已带）。只忽略整行时请加 `^...$` 锚点；非法正则在 `validate.py` 里告警，客户端运行时跳过。

### `hook.profiles[]`

| 字段 | 说明 |
|---|---|
| `engine` | `textractor` / `vnrhook` / `native` / `asr` |
| `codepage` | 游戏文本编码（如 `932` 日文 Shift-JIS） |
| `threads[]` | Textractor 钩子地址，如 `HSN-4@1F2A3B40` |
| `extract_regex` | 从钩子原始字符串里取说话人与正文，命名组 `speaker` / `text` |
| `context_lines` | 回溯上下文行数（补全被截断的句子） |
| `verified_on_sha1` | 这些地址在哪个构建上验证过 |
| `priority` | `primary` / `fallback` |

### `speakers`

| 字段 | 说明 |
|---|---|
| `detect` | `name_line` / `portrait` / `name_prefix` / `hook_metadata` / `none` |
| `region` | 名字条所在区域的 `id`（必须是已声明的 region） |
| `patterns[]` | 按顺序匹配的正则，第一个命中生效，必须带命名组 `(?P<speaker>…)` |
| `portrait_boxes[]` | 立绘框（`detect=portrait` 时用） |
| `fallback_voice` | 无法识别说话人时的默认音色 |

### `glossary[]`

`{source, target, match, case_sensitive?, scope?, note?, added_by?}`

- `match`：`exact` / `word`（两者都是整词边界匹配，`exact` 用于多词专有名词如 `Wild Hunt`） / `contains`（子串） / `regex`。
- 实现方式：翻译前把源词替换为纯大写字母占位符（源词 md5 派生，如 `QZGCHA`），翻译后还原为 `target`。
  实测 Argos 会原样保留占位符，但会把直接嵌入的汉字吃掉——所以必须走占位符，不能先替换成中文。

### `voices[]`

`{speaker, voice, rate?, pitch?, emotion?}`

- `speaker` 是名字或通配 `*`（默认音色），同一说话人取第一条。
- `voice` 引用客户端内置音色目录（如 `zh_male_calm_01`），规则库不携带模型本身。
- `emotion`：`neutral` / `calm` / `angry` / `sad` / `happy` / `whisper`。

## 校验

```bash
python manifest/validate.py manifest/examples/manifest.example.json
```

Schema（JSON Schema 2020-12）+ 语义检查：重复 ID、重复 region、`speakers.region` 未声明、
说话人区域不在对话区域内、`exclude` 死区超出所在区域（告警）、`ignore` 不是合法正则（告警）、`hook_only` 却没有钩子、术语/音色重复定义、`kernel_level` 反作弊、
未验证几何（告警）、缺术语表（告警）。退出码 0 = 无 error，可直接用作 CI 关卡。

## 贡献流程

1. Fork 规则库仓库，在 `games[]` 里新增或修改自己的游戏条目，至少给出：`id`、`title`、`platforms`、`executables`、`capture.regions`。
2. 跑 `validate.py`，zero error 后再提 PR；标了 `hook` 的条目请填 `verified_on_sha1` 和 `provenance`。
3. `provenance.verified_by` 不是 `schema-draft` 才会去掉"几何未验证"警告；客户端 UI 也会给未验证条目打标。
4. 术语表条目带 `added_by`（GitHub 用户名），便于合并冲突时追溯。

## 规则文件放在哪（启动器口径）

| 位置 | 内容 |
|---|---|
| `rules/games/<slug>.json` | 仓库内置规则，一份文档只含一个 game（模板：`rules/games/learn-to-code-rpg.json`、`rules/games/your-turn-to-die.json`，实机验证过） |
| `manifest/examples/*.json` | 示例规则（The Witcher 3 / Steins;Gate，区域几何为草稿，校验会告警） |
| `~/.jal10n/rules/*.json` | 启动器里框选后保存的本地规则，同名 `id` 优先于仓库内置；`GAMEL10N_HOME` / `GAMEL10N_RULES_DIR` 可改位置 |
| `~/.jal10n/submissions/<slug>.json` | 启动器「导出规则草稿（提交 PR）」写出的提交稿（同时复制到剪贴板），复制进 `rules/games/` 即可开 PR |

最快的出新规则方式：启动器左侧「选择任意窗口（未收录游戏）」→ 选游戏窗口 →「框选对话区」→（可选）「框选说话人」→
「导出规则草稿（提交 PR）」。`rules.py::new_game_entry` 会生成合法的 `custom:<slug>` 条目（`id` 为 `custom:` 前缀、
对话区默认 `{x:0.06,y:0.68,w:0.88,h:0.26}`），名字框会被夹在对话区内，导出前自动跑一遍
`validate_game_doc`（jsonschema + `validate.py` 语义检查）。
