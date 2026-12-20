# -*- coding: utf-8 -*-
"""协议层回归测试。"""
from __future__ import annotations

import sys
import threading
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, ".")

from tokenburner import api, protocols  # noqa: E402
from tokenburner.protocols import estimate_messages_tokens, estimate_tokens  # noqa: E402

BASE = "http://127.0.0.1:18888"
KEY = "sk-test"
MSGS = [{"role": "system", "content": "你是助手"},
        {"role": "user", "content": "请回答 OK"}]

_FAILS: list[str] = []
_PASSES = [0]


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        _PASSES[0] += 1
        print(f"  PASS  {name}")
    else:
        _FAILS.append(f"{name} :: {detail}")
        print(f"  FAIL  {name} :: {detail}")


def main() -> int:
    print("== 1. 模型列表 ==")
    r = api.fetch_models(BASE, KEY)
    check("拉取模型成功", not r.error and len(r.models) == 4, f"err={r.error} n={len(r.models)}")
    check("models/ 前缀被剥掉", any(m["id"] == "gemini-2.5-flash" for m in r.models),
          str([m["id"] for m in r.models]))

    cases = [
        ("openai_responses", "gpt-5-codex", "模拟回答"),
        ("openai_chat", "gpt-5-codex", "Chat 的回答"),
        ("anthropic", "claude-sonnet-4-5", "Claude 的模拟"),
        ("gemini", "gemini-2.5-pro", "Gemini 的模拟"),
    ]

    print("== 2. 四协议非流式 ==")
    for pkey, model, needle in cases:
        res = api.call_once(BASE, KEY, model, MSGS, 64, stream=False, protocol=pkey)
        ok = res.ok and needle in res.text and res.total_tokens > 0
        check(f"{pkey} 非流式", ok,
              f"ok={res.ok} status={res.status} err={res.error} text={res.text[:60]!r} tok={res.total_tokens}")
        print(f"        text={res.text!r} usage=({res.prompt_tokens},{res.completion_tokens},{res.total_tokens})")

    print("== 3. 四协议流式 ==")
    for pkey, model, needle in cases:
        res = api.call_once(BASE, KEY, model, MSGS, 64, stream=True, protocol=pkey)
        ok = res.ok and needle in res.text and res.total_tokens > 0 and not res.estimated
        check(f"{pkey} 流式", ok,
              f"ok={res.ok} status={res.status} err={res.error} text={res.text[:80]!r} tok={res.total_tokens} est={res.estimated}")
        print(f"        text={res.text!r} usage=({res.prompt_tokens},{res.completion_tokens},{res.total_tokens})")

    print("== 4. Chat 流式 usage ==")
    res = api.call_once(BASE, KEY, "gpt-5-codex", MSGS, 64, stream=True, protocol="openai_chat")
    check("Chat SSE 拿到 usage", res.prompt_tokens == 88 and res.completion_tokens == 21,
          f"p={res.prompt_tokens} c={res.completion_tokens}")

    print("== 5. Anthropic cache token 计入输入 ==")
    res = api.call_once(BASE, KEY, "claude-sonnet-4-5", MSGS, 64, stream=False, protocol="anthropic")
    check("cache_read 计入 prompt", res.prompt_tokens == 100, f"p={res.prompt_tokens}")

    print("== 6. 自动协议识别 ==")
    for model, expect in [("claude-sonnet-4-5", "anthropic"), ("gemini-2.5-pro", "gemini"),
                          ("gpt-5-codex", "openai_responses")]:
        got = protocols.auto_protocol_for_model(model, BASE)
        check(f"auto({model})={expect}", got == expect, got)

    print("== 7. 连接测试（含流式验证）==")
    t = api.connection_test(BASE, KEY, "gpt-5-codex", protocol="openai_responses")
    check("connection_test 成功", t.ok and t.stream_ok and t.protocol == "openai_responses",
          f"ok={t.ok} stream={t.stream_ok} proto={t.protocol} detail={t.detail}")
    print(f"        detail={t.detail}")

    print("== 8. 错误处理 ==")
    res = api.call_once(BASE + "/noacl", KEY, "gpt-5-codex", MSGS, 64, protocol="openai_responses")
    check("403 客户端拒绝", not res.ok and res.status == 403 and "客户端指纹" in res.error, res.error)
    bad = api.fetch_models(BASE + "/bad", KEY)
    check("401 拉模型失败", bool(bad.error) and "401" in bad.error, bad.error)

    print("== 9. 中断 ==")
    cancel = api.CancelToken()
    result = {}

    def work():
        result["r"] = api.call_once(BASE + "/slow", KEY, "gpt-5-codex", MSGS, 64,
                                    stream=True, protocol="openai_responses", cancel=cancel)

    th = threading.Thread(target=work)
    th.start()
    time.sleep(1.2)
    t0 = time.perf_counter()
    cancel.set()
    th.join(5)
    dt = time.perf_counter() - t0
    r2 = result.get("r")
    check("中断后 1 秒内返回", dt < 1.0, f"dt={dt:.2f}s")
    check("中断标记正确", bool(r2 and r2.cancelled), str(r2))

    print("== 10. Token 估算兜底 ==")
    check("中文估算非零", estimate_tokens("这是一段中文测试文本") >= 4, str(estimate_tokens("这是一段中文测试文本")))
    check("空串估算为 0", estimate_tokens("") == 0, "")
    check("消息估算含角色开销", estimate_messages_tokens(MSGS) > estimate_tokens("你是助手"), "")

    print("== 11. 完整端点拉模型 ==")
    full = BASE + "/v1/responses"
    fr = api.fetch_models(full, "sk-test", protocol="openai_responses")
    check("完整端点能反推根并拉到模型", bool(fr.models) and not fr.error, fr.error)
    check("拉模型 URL 不含 /responses/models", all("/responses/models" not in x for x in fr.tried), str(fr.tried))

    print()
    print(f"通过 {_PASSES[0]} 项，失败 {len(_FAILS)} 项")
    if _FAILS:
        for f in _FAILS:
            print("  ! " + f)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
