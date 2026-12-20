# TokenBurner 流水器

一个运行在 Windows 上的桌面工具，用持续并发请求的方式快速消耗你自己的 API Key 余额 / Token 额度。
适合压测自建网关、验证计费链路、测试限流策略，或单纯把某个测试 Key 的额度跑完。

> 只对你自己的账号使用。用它去打别人的服务、绕过计费或刷量都属于滥用。

## 界面预览

![主界面](screenshots/主界面.png)

![飞速模式警告](screenshots/飞速模式警告.png)

## 直接运行

| 方式 | 说明 |
|---|---|
| `TokenBurner.exe`（[Releases](../../releases) 下载，或自行 `build.ps1` 构建） | 免安装单文件，双击即可，推荐 |
| `TokenBurner.bat` | 源码方式启动，需要本机已安装 Python 3.10+ 和 `pip install requests` |

界面为 1180×760 起，建议屏幕分辨率不低于 1440×900。已做 Per-Monitor V2 DPI 适配，125%/150%/200% 缩放下界面会整体放大而不是发糊；窗口会按屏幕大小自动收缩，避免底部按钮被任务栏挡住。

启动后按界面从上到下操作：**填地址和 Key → 拉取模型 → 选模型 → 连接测试 → 选速度和并发 → 启动消耗**。

## 使用流程（界面里的四步）

1. **连接**
   - `API 请求地址`：中转站或官方地址，例如 `https://api.example.com`、`https://api.example.com/v1` 都可以，程序会自动尝试 `/v1` 与 `/api/v1`。
   - `API Key`：只保存在本机配置里，默认打码显示。
   - 点 `拉取模型`：请求 `GET {地址}/models`，把返回的模型填进下拉框。**下拉框里只有真正拉到的模型，不能手输。**
2. **消耗模式**：三档速度，见下表。
3. **Agent 请求头**：有些中转站只放行特定客户端，选对应的指纹预设。默认 `自动匹配（推荐）` 会按模型名自动选。
4. **消耗内容**：`拟人模式` 或 `机器模式`，决定每次请求发出去的内容。

`启动消耗` 按钮默认是灰的，**必须连接测试成功**才会亮。改了地址、Key、模型、请求头中的任何一项，测试结果都会失效，需要重新测试。

## 三种速度

| 模式 | 每个并发的请求间隔 | 单次输出上限 | 说明 |
|---|---|---|---|
| 慢速消耗 | 约 6 秒 | 256 token | 最平稳，适合先观察计费 |
| 一般模式 | 约 1.5 秒 | 1024 token | 默认档 |
| 飞速模式 | 约 0.15 秒 | 8192 token | 最快；**切到这一档会强制弹警告窗**，确认后才生效 |

- 切到飞速模式时弹出的警告窗是模态的：点「取消，换回一般模式」会直接退回一般模式；点「我明白风险，继续」才会保留飞速模式。
- 已经确认过飞速模式后，点启动不会重复弹窗；如果没确认过就点启动，会先弹一次。

## 并发数

- 范围 **1–99**，默认 **1**。
- 并发数 = 同时发请求的线程数。每个线程独立循环，所以总速率 ≈ 单线程速率 × 并发数。
- 并发越高，程序会把单线程间隔稍微拉长（最多 4 倍），避免瞬间打爆本地连接。界面上的「约 N 请求/分钟」和「预计上限」是估算值。
- 99 只是本程序自己的上限，**不代表服务端一定接受**。多数站点有 RPM/TPM 限制，超了会返回 429。

## 请求头预设

| 预设 | 用途 |
|---|---|
| 自动匹配（推荐） | 按模型名选：GPT/Codex 系走 Codex CLI，Claude 系走 Claude Code，Gemini 系走 Gemini CLI，其余走 OpenAI SDK |
| 不带额外请求头 | 只发认证头 + `Content-Type`，适合自建网关 |
| Codex CLI / Codex CLI（最简指纹） | 只放行 `codex_cli_rs` 的站点 |
| Claude Code | Anthropic CLI 风格（含 `anthropic-version`、`x-app`） |
| Gemini CLI | Google CLI 风格 |
| Cursor / Cline / Roo Code / Aider | 对应编辑器或插件的 User-Agent |
| OpenAI Python SDK | 标准 SDK 指纹，没有白名单的站点最稳 |

勾选「附加自定义请求头」后可按 `Name: Value` 每行一条追加，会覆盖同名预设头。
`Content-Length` 和 `Host` 会被忽略。

> 请求头只是让请求看起来像对应客户端。如果站点校验的是 OAuth 令牌、签名或设备指纹，光换 User-Agent 是过不去的。

## 接口协议（v1.1 新增）

v1.0 只会发 OpenAI 的两种线格式，遇到 Claude、Gemini 的原生接口会直接失败。v1.1 把「协议」拆成独立适配层，内置四种：

| 协议 | 请求路径 | 认证头 | 流式格式 |
|---|---|---|---|
| OpenAI Responses | `POST /v1/responses` | `Authorization: Bearer` | SSE，`response.output_text.delta` |
| OpenAI Chat | `POST /v1/chat/completions` | `Authorization: Bearer` | SSE，`choices[0].delta.content` |
| Anthropic Messages | `POST /v1/messages` | `x-api-key` + `anthropic-version` | SSE，`content_block_delta` |
| Gemini generateContent | `POST /v1beta/models/{model}:generateContent` | `x-goog-api-key` | SSE，`candidates[].content.parts[].text` |

- 界面默认 `自动识别（推荐）`：按模型名和地址猜（`claude/sonnet/opus/haiku` → Anthropic，`gemini/gemma` → Gemini，其余 → OpenAI Responses），测试失败会自动依次换协议重试。
- 也可以手动锁死某一种协议。选错会测试失败，不会放行启动。
- 拉模型同样走协议：OpenAI 系 `GET /v1/models`，Anthropic `GET /v1/models`（带 `anthropic-version`），Gemini `GET /v1beta/models`。
- 地址既可以填根地址，也可以直接填完整 endpoint；程序会自动去掉重复的 `/v1`，并尝试 `/v1`、`/api/v1`、`/v1beta` 变体。

> **协议 ≠ 认证 ≠ 指纹 ≠ 路径。** 协议只决定「请求体长什么样、响应怎么解析」。站点是否放行还取决于认证方式、Agent 请求头、以及它自己支持的路径。中转站如果只兼容 Chat Completions，就把协议锁到 `OpenAI Chat`。

### 真流式与中断

- v1.1 起每个请求都是真流式读取（`iter_lines` 逐行解析 SSE），不是等整包返回再假装流式。
- 流式响应会实时累计输出 token；服务端在流里带 `usage` 时以服务端为准，没带才用字符估算。
- 点「停止」会通过 `CancelToken` 直接关闭底层连接，不等当前请求自然结束；实测 99 并发下停止在 1 秒内完成。

## 拟人模式（v1.1 升级为多轮会话）

v1.0 的拟人只是随机挑一条孤立问题，上下文长度为 0，很容易被识别成脚本。v1.1 改成**会话制**：

- 每个并发 worker 有独立的虚构项目（12 种：订单服务、日志采集、前端工作台、网关限流、移动端同步、推荐服务、CLI 工具……），带技术栈和业务目标。
- 会话内按权重插入 7 类动作：贴代码、报错、追问、深度问题、要求重写、要求写测试、要求 review。
- 每轮都会把之前的问答历史一起发回去，输入 token 随轮次增长；一个会话跑 8–26 轮后自动换新项目，避免无限重复同一段上下文。
- 历史里的「模型回复」是本地生成的占位文本，长度和形态接近真实回复，用于构造上下文，不消耗额外请求。

机器模式则维持批量结构化任务（生成测试数据、批量翻译、字段抽取、生成用例等 12 类），单条更长、更规整。

## 两种消耗内容

- **拟人模式**：多轮会话制，见上一节。适合需要「像真人在连续开发」的站点。
- **机器模式**：结构化批量任务，单条请求更长、更规整，适合快速堆量。

## 统计与日志

右侧实时显示：累计 Token、请求数、RPM（最近 60 秒）、Token/秒、成功、失败、在途、运行时长。

- Token 口径：响应里带 `usage` 时用服务端数字（输入 + 输出）；没带时按字符估算（CJK 约 1.5 字/token，其余约 4 字符/token），日志会标 `估算`。
- 请求失败按指数退避重试；服务端返回 `429` 且带 `Retry-After` 时按该秒数等待。
- `401/402/403` 会被判定为致命错误并自动停止；流式失败会自动降级为非流式再试一次。

## 配置位置

```
%APPDATA%\TokenBurner\config.json
```

保存地址、Key、模型、模式、并发、请求头预设、内容模式。Key 是明文存在这个文件里的，别把该文件发给别人。

## 常见错误

| 现象 | 原因 |
|---|---|
| `400 chat_completions_disabled` | 站点停用了 `/v1/chat/completions`，自动识别模式下会自动改用 `/v1/responses` |
| `404` 且四个协议都失败 | 站点路径不是标准 `/v1`；把完整 endpoint 填进地址栏，或确认它到底兼容哪家协议 |
| Claude 模型测试 400 | 协议没锁到 `Anthropic Messages`，或中转站要求 OpenAI Chat 兼容格式 |
| `403 client_not_allowed` | 客户端指纹被拒，换一个 Agent 请求头预设 |
| `401` | Key 无效或过期，程序会直接停止 |
| `402` | 余额不足，程序会直接停止 |
| `429` | 触发服务端限流，降低并发或换慢速模式 |
| `503` | 上游通道不可用，跟本地设置无关，等服务站恢复 |

## 从源码构建 exe

```bat
cd outputs\TokenBurner
pip install requests pyinstaller
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name TokenBurner --icon app.ico --add-data "tokenburner;tokenburner" main.py
```

产物在 `dist\TokenBurner.exe`。

## 目录

```
TokenBurner/
├─ main.py                 入口
├─ tokenburner/
│  ├─ ui.py                主窗口与交互
│  ├─ protocols.py         四种接口协议的适配与自动识别
│  ├─ api.py               模型拉取、连接测试、流式调用与取消
│  ├─ engine.py            并发消耗引擎与统计
│  ├─ modes.py             三档速度与并发间隔
│  ├─ headers_presets.py   Agent 请求头预设
│  ├─ personas.py          拟人 / 机器请求内容
│  └─ config.py            配置持久化
├─ app.ico
├─ TokenBurner.bat
└─ dist/TokenBurner.exe
```

## 免责

本工具会真实发出请求并产生真实费用。请确认你使用的是自己有权限的账号与额度，并自行承担消耗。

更新记录见 [CHANGELOG.md](CHANGELOG.md)。
