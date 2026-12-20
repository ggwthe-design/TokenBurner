# -*- coding: utf-8 -*-
"""UI 全流程回归测试（直接驱动 Tk 对象，不点鼠标）。"""
from __future__ import annotations

import sys
import time
import tkinter as tk

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, ".")

from tokenburner import api, config, protocols, ui  # noqa: E402

BASE = "http://127.0.0.1:18888"
KEY = "sk-test"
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


def pump(app, seconds=1.0):
    end = time.time() + seconds
    while time.time() < end:
        app.root.update()
        time.sleep(0.02)


# 清掉测试配置，避免污染
import shutil, os  # noqa: E402
cfg_path = config.CONFIG_PATH
backup = None
if cfg_path.is_file():
    backup = cfg_path.read_text(encoding="utf-8")
    os.remove(cfg_path)

root = tk.Tk()
app = ui.TokenBurnerApp(root)
pump(app, 0.3)

print("== 1. 初始状态 ==")
check("窗口标题含版本", "TokenBurner" in root.title(), root.title())
check("启动按钮默认禁用", str(app.btn_start["state"]) == "disabled", str(app.btn_start["state"]))
check("协议下拉默认自动", app.var_protocol.get() == "自动识别（推荐）", app.var_protocol.get())
check("模型下拉初始禁用", str(app.cmb_model["state"]) == "disabled", str(app.cmb_model["state"]))

print("== 2. 拉取模型 ==")
app.var_url.set(BASE)
app.var_key.set(KEY)
app._on_fetch_models()
for _ in range(100):
    pump(app, 0.1)
    if not app._building:
        break
check("拉取后模型可选", str(app.cmb_model["state"]) == "readonly", str(app.cmb_model["state"]))
check("拉到 4 个模型", len(app.models) == 4, str(len(app.models)))
check("提示含协议名", "Responses" in app.fetch_state["text"], app.fetch_state["text"])
print(f"        fetch_state={app.fetch_state['text']}")

print("== 3. 选模型 + 测试 ==")
app.var_model.set("gpt-5-codex")
app._on_model_selected()
check("选模型后仍需测试", app.test_result is None, str(app.test_result))
check("选模型后启动仍禁用", str(app.btn_start["state"]) == "disabled", str(app.btn_start["state"]))

app._on_test()
for _ in range(150):
    pump(app, 0.1)
    if not app._building:
        break
check("测试成功", bool(app.test_result and app.test_result.ok), str(app.test_result and app.test_result.detail))
check("测试记录协议", app.test_result.protocol == "openai_responses", app.test_result.protocol)
check("测试验证了流式", app.test_result.stream_ok, str(app.test_result.stream_ok))
check("测试后启动可点", str(app.btn_start["state"]) == "normal", str(app.btn_start["state"]))
print(f"        detail={app.test_state['text']}")

print("== 4. 变更失效 ==")
app.var_protocol.set("OpenAI Chat")
app._on_protocol_changed()
check("改协议后测试失效", app.test_result is None, str(app.test_result))
check("改协议后启动禁用", str(app.btn_start["state"]) == "disabled", str(app.btn_start["state"]))

app.var_protocol.set("自动识别（推荐）")
app.var_model.set("claude-sonnet-4-5")
app._on_model_selected()
app._on_test()
for _ in range(150):
    pump(app, 0.1)
    if not app._building:
        break
check("Claude 模型自动走 Anthropic", app.test_result and app.test_result.protocol == "anthropic",
      str(app.test_result and app.test_result.protocol))

print("== 5. 飞速模式警告 ==")
app.var_mode.set("normal")
app._on_mode_click(silent=True)
app._turbo_ack = False
# 模拟用户点"取消"
calls = {"n": 0}
orig = app._turbo_warning


def fake_cancel():
    calls["n"] += 1
    return False


app._turbo_warning = fake_cancel
app.var_mode.set("turbo")
app._on_mode_click()
check("取消后退回一般模式", app.var_mode.get() == "normal", app.var_mode.get())
check("取消后未确认", app._turbo_ack is False, str(app._turbo_ack))
check("确实弹了警告", calls["n"] == 1, str(calls))

# 模拟用户点"确认"
def fake_confirm():
    calls["n"] += 1
    return True


app._turbo_warning = fake_confirm
app.var_mode.set("turbo")
app._on_mode_click()
check("确认后保留飞速", app.var_mode.get() == "turbo", app.var_mode.get())
check("确认后标记已确认", app._turbo_ack is True, str(app._turbo_ack))
app._turbo_warning = orig

print("== 6. 启动消耗 ==")
app.var_mode.set("turbo")
app._on_mode_click(silent=True)
app._turbo_ack = True
app._on_start()
check("启动后引擎运行", app.engine is not None and app.engine.is_running(), str(app.engine))
check("启动后按钮禁用", str(app.btn_start["state"]) == "disabled", str(app.btn_start["state"]))
pump(app, 2.5)
s = app.engine.snapshot()
check("有成功请求", s.ok > 0, f"ok={s.ok} failed={s.failed} {s.last_error}")
check("统计到 token", s.total_tokens > 0, str(s.total_tokens))
print(f"        运行中 ok={s.ok} tok={s.total_tokens} rpm={s.rpm:.0f}")

print("== 7. 停止 ==")
t0 = time.perf_counter()
app._on_stop()
for _ in range(100):
    pump(app, 0.1)
    if not app.engine.has_live_workers():
        break
dt = time.perf_counter() - t0
check("停止后 worker 退出", not app.engine.has_live_workers(), f"{dt:.2f}s")
check("停止后启动恢复可用", str(app.btn_start["state"]) == "normal", str(app.btn_start["state"]))
print(f"        停止耗时 {dt:.2f}s")

print("== 8. 模式估算文案 ==")
for mode in ("slow", "normal", "turbo"):
    app.var_mode.set(mode)
    app._on_mode_click(silent=True)
    txt = app.lbl_est["text"]
    check(f"{mode} 有估算文本", "token/分钟" in txt, txt[:40])

print("== 9. 设置持久化 ==")
app.var_conc.set(7)
app.var_persona.set("machine")
s = app._collect_settings()
check("并发写入设置", s.concurrency == 7, str(s.concurrency))
check("协议写入设置", s.protocol == "auto" or s.protocol in protocols.PROTOCOL_BY_KEY, s.protocol)
check("内容模式写入", s.persona == "machine", s.persona)

root.destroy()

# 恢复配置
if backup is not None:
    config.CONFIG_PATH.write_text(backup, encoding="utf-8")
elif cfg_path.is_file():
    os.remove(cfg_path)

print()
print(f"通过 {passes} 项，失败 {len(fails)} 项")
if fails:
    for f in fails:
        print("  ! " + f)
    raise SystemExit(1)