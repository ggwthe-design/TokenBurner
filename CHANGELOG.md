# 更新日志

## v1.1.0 - 2026-12-20

### 新增
- 四协议适配：OpenAI Responses、OpenAI Chat Completions、Anthropic Messages、Gemini。
- 真流式解析：四种协议的 SSE / 分块 JSON 全部按增量解析，统计真实 usage。
- 拟人模式多轮会话：上下文逐轮增长，模拟连续编程 / 排查问题的真实对话。
- Agent 请求头预设：Codex CLI、Claude Code、Gemini CLI、Cursor、OpenAI SDK，支持自动匹配。
- 完整 endpoint 输入：粘贴 `/v1/responses` 这类完整地址也能正确反推根地址拉模型。
- 一键回归 `run_tests.py`：自动拉起 mock 服务，74 项断言。
- GitHub Actions CI + `build.ps1` 一键构建。

### 修复
- 修复完整 endpoint 拉模型被拼成 `/responses/models` 的问题。
- 修复停止时在途请求不能立即中断的问题（CancelToken）。
- 修复高 DPI 下界面底部按钮被任务栏遮挡的问题。

### 变更
- 界面改为 Per-Monitor V2 DPI 感知。
- 「启动消耗」必须通过连接测试后才可点击；任何配置变更都会使测试失效。

## v1.0.0

- 首个可用版本：三档速度、并发 1-99、飞速模式警告、拉取模型、连接测试。
