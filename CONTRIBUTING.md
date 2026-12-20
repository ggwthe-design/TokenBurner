# 参与贡献

1. Fork 仓库并从 `main` 拉分支。
2. 装依赖：`pip install -r requirements-dev.txt`。
3. 改完必须跑：`python run_tests.py`，三组共 74 项全绿再提交。
4. 新增协议：在 `tokenburner/protocols.py` 加一个 `ProtocolAdapter` 子类，
   注册进 `PROTOCOLS` 与 `PROTOCOL_OPTIONS`，再在 `work/mock_server.py`
   补 mock 与 `work/test_protocols.py` 用例。不要动引擎和 UI 的协议分支。
5. 提交信息用 `feat:` / `fix:` / `docs:` / `test:` 前缀。

## 不要提交

- 任何真实 API Key、`config.json`、`.env`
- `dist/`、`build/`、`*.spec`、`__pycache__`

`.gitignore` 已覆盖这些。
