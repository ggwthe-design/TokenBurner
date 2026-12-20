# -*- coding: utf-8 -*-
"""引擎回归测试：三档速率、并发、统计、中断、降级。"""
from __future__ import annotations

import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, ".")

from tokenburner import api, engine  # noqa: E402

BASE = "http://127.0.0.1:18888"
fails: list[str] = []
passes = 0


def check(name, cond, detail=""):
    global passes
    if cond:
        passes += 1
        print(f"  PASS  {name}")
    else:
        fails.append(f"{name} :: {detail}")
        print(f"  FAIL  {name} :: {detail}")


def run(mode, conc, seconds, protocol="openai_responses", endpoint=None):
    cfg = engine.EngineConfig(
        base_url=BASE, api_key="sk-test", model="gpt-5-codex",
        endpoint=endpoint or (BASE + "/v1/responses"),
        mode=mode, concurrency=conc, persona="human", protocol=protocol, stream=True,
    )
    eng = engine.BurnEngine(cfg)
    eng.start()
    time.sleep(seconds)
    eng.stop(join=True, timeout=5)
    return eng.snapshot()


print("== 1. 三档速率梯度 ==")
res = {}
for mode, sec in [("slow", 8), ("normal", 5), ("turbo", 3)]:
    s = run(mode, 1, sec)
    res[mode] = s.requests
    print(f"        {mode}: {s.requests} req / {sec}s, ok={s.ok}, tok={s.total_tokens}")
check("slow 有请求且不异常", res["slow"] >= 1, str(res))
check("normal >= slow", res["normal"] >= res["slow"], str(res))
check("turbo > normal", res["turbo"] > res["normal"], str(res))

print("== 2. 并发提升吞吐 ==")
s1 = run("normal", 1, 5)
s4 = run("normal", 4, 5)
print(f"        1并发 {s1.requests} req, 4并发 {s4.requests} req")
check("4 并发请求数明显更多", s4.requests > s1.requests, f"{s1.requests} vs {s4.requests}")

print("== 3. token 统计 ==")
s = run("normal", 1, 4)
check("统计到 token", s.total_tokens > 0, str(s.total_tokens))
check("prompt 计入", s.prompt_tokens > 0, str(s.prompt_tokens))
check("无失败", s.failed == 0, f"failed={s.failed} last={s.last_error}")
check("无估算 token（mock 有 usage）", s.estimated_tokens == 0, str(s.estimated_tokens))

print("== 4. 停止打断在途请求 ==")
cfg = engine.EngineConfig(
    base_url=BASE, api_key="sk-test", model="gpt-5-codex",
    endpoint=BASE + "/slow/v1/responses", mode="normal", concurrency=3,
    protocol="openai_responses", stream=True,
)
eng = engine.BurnEngine(cfg)
eng.start()
time.sleep(1.0)
t0 = time.perf_counter()
eng.stop(join=True, timeout=5)
dt = time.perf_counter() - t0
print(f"        停止耗时 {dt:.2f}s")
check("停止 2 秒内完成", dt < 2.0, f"{dt:.2f}s")
check("worker 全部退出", not eng.has_live_workers(), str([t.is_alive() for t in eng._threads]))

print("== 5. 四协议引擎 ==")
for pkey, model, ep in [
    ("openai_chat", "gpt-5-codex", BASE + "/v1/chat/completions"),
    ("anthropic", "claude-sonnet-4-5", BASE + "/v1/messages"),
]:
    s = run("normal", 1, 3, protocol=pkey, endpoint=ep)
    check(f"{pkey} 引擎可用", s.ok > 0 and s.total_tokens > 0,
          f"ok={s.ok} failed={s.failed} last={s.last_error}")

print("== 6. 会话长度增长 ==")
from tokenburner import personas  # noqa: E402
import random  # noqa: E402

sm = personas.SessionManager("human", seed=1)
rng = random.Random(3)
lens = []
for i in range(8):
    m = sm.messages(0, rng)
    lens.append(sum(len(x["content"]) for x in m))
print(f"        每轮内容长度 {lens}")
check("上下文逐轮增长", lens[-1] > lens[0] * 3, str(lens))
check("多轮消息数递增", lens == sorted(lens), str(lens))

print("== 7. 机器模式 ==")
sm2 = personas.SessionManager("machine", seed=2)
m = sm2.messages(0, rng)
check("机器模式 2 条消息", len(m) == 2, str(len(m)))
check("机器模式含批次编号", "批次编号" in m[-1]["content"], m[-1]["content"][:60])

print()
print(f"通过 {passes} 项，失败 {len(fails)} 项")
if fails:
    for f in fails:
        print("  ! " + f)
    raise SystemExit(1)