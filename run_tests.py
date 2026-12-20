# -*- coding: utf-8 -*-
"""一键跑全部回归：自动拉起 mock 服务，按顺序执行三组测试，最后关闭。"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 18888
BASE = f"http://127.0.0.1:{PORT}"


def wait_server(timeout=20.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            with urllib.request.urlopen(BASE + "/v1/models", timeout=1) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.2)
    return False


def port_busy() -> bool:
    try:
        with urllib.request.urlopen(BASE + "/v1/models", timeout=0.5) as r:
            return r.status == 200
    except Exception:
        return False


def main() -> int:
    server = None
    if not port_busy():
        server = subprocess.Popen(
            [sys.executable, os.path.join(HERE, "work", "mock_server.py"), str(PORT)],
            cwd=HERE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        if not wait_server():
            print("mock 服务启动失败", flush=True)
            server.kill()
            return 2
        print(f"mock 已启动: {BASE}", flush=True)
    else:
        print(f"复用已在运行的 mock: {BASE}", flush=True)

    failed = 0
    suites = ["work/test_protocols.py", "work/test_engine.py", "work/test_ui.py"]
    try:
        for name in suites:
            print("\n" + "=" * 62, flush=True)
            print("RUN", name, flush=True)
            print("=" * 62, flush=True)
            r = subprocess.run([sys.executable, name], cwd=HERE)
            if r.returncode != 0:
                failed += 1
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=5)
            except Exception:
                server.kill()
            print("\nmock 已关闭", flush=True)

    print("\n" + "=" * 62, flush=True)
    if failed:
        print(f"结果：{len(suites) - failed}/{len(suites)} 组通过，{failed} 组失败", flush=True)
        return 1
    print(f"结果：{len(suites)}/{len(suites)} 组全部通过", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
