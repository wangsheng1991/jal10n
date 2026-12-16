# Security Policy / 安全策略

## 支持的版本

| 版本 | 是否接收安全修复 |
|---|---|
| 0.3.x（当前） | ✅ |
| < 0.3 | ❌ 请先升级 |

## 报告漏洞

请**不要**用公开 Issue 报告安全问题。请通过 GitHub 的私密渠道提交：

- [私密安全公告 / Private vulnerability report](https://github.com/wangsheng1991/jal10n/security/advisories/new)

请在报告里写明：受影响版本、复现步骤、影响范围（例如：任意文件写入、覆盖层截获输入、
模型下载校验缺失、规则 JSON 导致的命令执行等）。收到后我们会先确认收到，再评估修复与披露时间。

## 范围说明

JaL10n 的安全边界（设计如此，不属于漏洞）：

- **不注入游戏进程、不改游戏文件**：只做屏幕截图 + 独立置顶覆盖窗 + 外部 TTS 播放；
  `region.exclude` / `region.ignore` / 术语表 / 正则只作为数据解析，不会执行代码。
- **不联网运行**：除 `setup_windows.cmd` / `scripts/fetch_models.py` 下载依赖与模型外，启动器运行时不访问网络。
- **不收集遥测**：仓库里没有上传日志或会话数据的逻辑；`--session-json` / `--proof` 只写本地文件。
- **内核级反作弊游戏不在支持范围**：`manifest/validate.py` 对 `compatibility.anti_cheat = "kernel_level"`
  直接报错；请勿把本工具用于在线竞技或带反作弊的游戏。
- **模型与规则来自第三方**：Argos / Kokoro / RapidOCR 等模型与其许可见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)；
  从非官方地址下载的模型或规则 JSON 请自行确认可信度。

如果你发现的是**规则 JSON** 的问题（例如某些 `ignore` 正则造成灾难性回溯、异常区域坐标让实时循环卡死），
也欢迎按上面的私密渠道或普通 Issue 反馈；我们会把它当作健壮性问题处理。
