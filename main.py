# -*- coding: utf-8 -*-
"""TokenBurner 启动入口。"""
import ctypes
import sys


def _enable_dpi() -> None:
    """Windows 高分屏 DPI 感知，避免界面发糊。必须在创建 Tk 窗口之前调用。"""
    if not sys.platform.startswith("win"):
        return
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def main() -> int:
    _enable_dpi()
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    from tokenburner.ui import main as ui_main
    ui_main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())