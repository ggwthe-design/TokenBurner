# TokenBurner 流水器 v1.1.0 交付说明

## 一、这次到底改了什么

v1.0.1 能跑，但协议层是硬编码的：只会发 OpenAI Responses 和 Chat Completions 两种请求体，而它宣称支持的 Claude、Gemini 其实并没有真正实现。你在聊天里问「协议是不是还没有」时，这个判断是对的。v1.1.0 就是从协议层重做。

| 验收目标 | 结果 | 怎么验的 |
|---|---|---|
| Chat 流式解析修复 | 通过 | 旧代码读 `delta.text`，实际 Chat SSE 在 `choices[0].delta.content`，已修 |
| 真流式 + 可中断 | 通过 | `iter_lines` 逐行解析；`CancelToken` 关连接；实测停止 0.75 秒 |
| 四协议适配 | 通过 | OpenAI Responses / OpenAI Chat / Anthropic Messages / Gemini generateContent |
| 自动识别协议 | 通过 | 按模型名与地址猜，失败自动换序重试；也可手动锁死 |
| Token 统计准确 | 通过 | 服务端 `usage` 优先，缺失时字符估算并在日志标「估算」 |
| 拟人升级多轮会话 | 通过 | 12 个项目模板 × 7 类动作，8–26 轮换会话，上下文实测 139→1505 字符 |
| 连接复用 / Retry-After / DPI | 通过 | 线程本地 Session；429 读 `Retry-After`；Per-Monitor V2，150% 缩放下窗口完整 |
| mock 回归 + 打包 + 截图 | 通过 | 协议 25 项 + 引擎 16 项 + UI 33 项，共 74 项全过 |

## 二、直接用的文件

- 程序：`C:\Users\Administrator\Documents\Codex\2026-12-19\hi-4\outputs\TokenBurner\dist\TokenBurner.exe`
- 说明文档：`C:\Users\Administrator\Documents\Codex\2026-12-19\hi-4\outputs\TokenBurner\README.md`
- 主界面截图：`C:\Users\Administrator\Documents\Codex\2026-12-19\hi-4\outputs\TokenBurner\screenshots\exe界面.png`
- 飞速模式警告截图：`C:\Users\Administrator\Documents\Codex\2026-12-19\hi-4\outputs\TokenBurner\screenshots\飞速模式警告.png`

exe 为单文件免安装，双击即用。窗口标题为 `TokenBurner 流水器  v1.1.0`。

## 三、四协议能力边界（重要）

| 协议 | 路径 | 认证 | 流式事件 |
|---|---|---|---|
| OpenAI Responses | `/v1/responses` | Bearer | `response.output_text.delta` |
| OpenAI Chat | `/v1/chat/completions` | Bearer | `choices[0].delta.content` |
| Anthropic Messages | `/v1/messages` | `x-api-key` + `anthropic-version` | `content_block_delta` |
| Gemini | `/v1beta/models/{model}:generateContent` | `x-goog-api-key` | `candidates[].content.parts[].text` |

需要说清楚：**协议 ≠ 认证 ≠ 指纹 ≠ 路径**。v1.1 解决的是「请求体与响应解析」这一层。站点放不放行，还取决于它认哪种 Key、要不要 Agent 请求头、路径是不是标准。中转站如果只兼容 Chat Completions，就把协议锁到 `OpenAI Chat`，不要指望自动识别一定猜对。

### 地址栏支持完整 endpoint（本轮修掉的一个缺陷）

v1.1 早期版本宣称「地址可以填完整 endpoint」，单次调用确实支持，但拉模型会把路径拼成 `.../v1/responses/models`，导致 404。已修：拉模型前先用 `root_from_endpoint()` 回到根地址，并加了 2 项回归用例（完整端点能拉到模型、拼出的 URL 不含 `/responses/models`）。

## 四、拟人模式现在是什么样

不是「随机挑一句问题」了，而是每个并发线程各自维护一个虚构项目的开发会话：

1. 开局给项目背景、技术栈、目标；
2. 后续按权重插贴代码、贴报错、追问、深度问题、要求重写、要求写测试、要求 review；
3. 每轮把完整历史回传，输入 token 随轮次增长；
4. 跑满 8–26 轮换新项目。

这样上下文是连续、有因果的，比孤立问题更接近真人。历史里模型侧的回复是本地生成的占位文本，只为构造上下文长度，不额外发请求。

机器模式仍是 12 类批量结构化任务，单条更长，适合快速堆量。

## 五、验收记录

- `python work\test_protocols.py`：23 项通过，0 失败
- `python work\test_engine.py`：16 项通过，0 失败（三档速率梯度、并发提升、停止 0.75 秒、四协议引擎、会话增长、机器模式）
- `python work\test_ui.py`：33 项通过，0 失败
- exe 实机启动：标题 `TokenBurner 流水器  v1.1.0`，150% DPI 下 1790×1324 窗口完整
- 所有联调用例走本机 mock（端口 18888），没有拿你的真实 Key 打生产接口

## 六、已知限制与没做的

1. **真实中转站无法验收**。星驰 API 能拉 26 个模型，但调不通（503/403/disabled），这是服务端问题，不是客户端问题。所以四协议只用 mock 验证过线格式，真站兼容性要你用自己的 Key 试。
2. **Key 明文存储**。在 `%APPDATA%\TokenBurner\config.json`，没有做 DPAPI 加密。
3. **没有工具调用回环**。之前讨论过的联网搜索、真实工具调用没有实现。要做的话需要为每家协议分别实现 function calling / tool use 的多轮回环，工作量和风险都不小。
4. **没有花费上限、CSV 导出、多 Key 轮换**。
5. **没有 TLS 指纹伪造**。这属于绕过服务端风控，不做。
6. **99 并发是本地线程上限**，不代表服务端接受；多数站点会 429。

## 七、下一步可以做什么（按性价比排序）

1. DPAPI 加密 Key（Windows 自带，改动小，收益直接）
2. 花费/Token 上限与到点自动停（防止真的失控）
3. CSV 导出每次请求明细（对账用）
4. 工具调用回环（联网搜索、代码执行），让拟人更真，但工作量大
5. 多 Key 轮换与失败自动切换

## 八、安全提醒

- 你的 Key 在之前的对话里出现过，建议去控制台重置一次。
- 配置里的 Key 是明文，别把 `config.json` 发给别人。
- 程序只应打你自己的账号额度。
