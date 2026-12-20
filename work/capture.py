# -*- coding: utf-8 -*-
"""抓主窗口与警告窗截图。"""
import ctypes
import os
import sys
import threading
import time
import tkinter as tk

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, ".")

from tokenburner import config, ui  # noqa: E402

OUT = os.path.abspath("screenshots")
os.makedirs(OUT, exist_ok=True)

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

try:
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        user32.SetProcessDPIAware()


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class BIH(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32),
                ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
                ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
                ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
                ("biClrImportant", ctypes.c_uint32)]


class BI(ctypes.Structure):
    _fields_ = [("bmiHeader", BIH), ("bmiColors", ctypes.c_uint32 * 3)]


def capture(hwnd, path):
    rect = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    w, h = rect.right - rect.left, rect.bottom - rect.top
    if w <= 0 or h <= 0:
        return False
    hdc = user32.GetWindowDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mdc, bmp)
    ok = user32.PrintWindow(hwnd, mdc, 2)
    if not ok:
        gdi32.DeleteObject(bmp); gdi32.DeleteDC(mdc); user32.ReleaseDC(hwnd, hdc)
        return False
    bi = BI()
    bi.bmiHeader.biSize = ctypes.sizeof(BIH)
    bi.bmiHeader.biWidth = w
    bi.bmiHeader.biHeight = -h
    bi.bmiHeader.biPlanes = 1
    bi.bmiHeader.biBitCount = 32
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    gdi32.DeleteObject(bmp); gdi32.DeleteDC(mdc); user32.ReleaseDC(hwnd, hdc)
    from PIL import Image
    img = Image.frombuffer("RGBA", (w, h), buf.raw, "raw", "BGRA", 0, 1).convert("RGB")
    img.save(path)
    return True


def pump(root, seconds):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.02)


cfg_path = config.CONFIG_PATH
backup = cfg_path.read_text(encoding="utf-8") if cfg_path.is_file() else None

root = tk.Tk()
app = ui.TokenBurnerApp(root)
app.var_url.set("https://api.example.com")
app.var_key.set("sk-••••••••••••••••••••")
app.cmb_model.configure(values=["gpt-5-codex", "claude-sonnet-4-5", "gemini-2.5-pro"], state="readonly")
app.var_model.set("gpt-5-codex")
app.var_conc.set(4)
app._on_conc_changed()
app._on_mode_click(silent=True)
app.test_result = type("T", (), {"ok": True, "endpoint": "https://api.example.com/v1/responses",
                                "protocol": "openai_responses", "stream_ok": True,
                                "detail": "连接成功 · OpenAI Responses · 312 ms"})()
app.test_state.configure(text="连接成功 · OpenAI Responses · 312 ms", fg="#3ddc84")
app.badge.configure(text="● 连接正常", fg="#3ddc84")
app.fetch_state.configure(text="已获取 26 个模型 · OpenAI Responses", fg="#3ddc84")
app._refresh_start_state()
pump(root, 1.0)
root.attributes("-topmost", True)
pump(root, 0.4)
hwnd = user32.GetAncestor(int(root.winfo_id()), 2) or int(root.winfo_id())
print("main capture", capture(hwnd, os.path.join(OUT, "主界面.png")), flush=True)
root.attributes("-topmost", False)


def worker():
    time.sleep(0.8)
    for _ in range(40):
        h = user32.FindWindowW(None, "警告 · 飞速模式")
        if h:
            time.sleep(0.4)
            ok = capture(h, os.path.join(OUT, "飞速模式警告.png"))
            print("warning capture", ok, flush=True)
            # WM_CLOSE，等同用户点取消
            user32.PostMessageW(h, 0x0010, 0, 0)
            return
        time.sleep(0.1)
    print("warning not found", flush=True)


th = threading.Thread(target=worker, daemon=True)
th.start()
app.var_mode.set("turbo")
res = app._turbo_warning()
th.join(3)
print("warning result", res, flush=True)

# 截一张带协议下拉的主界面当前状态
pump(root, 0.3)
root.destroy()
if backup is not None:
    cfg_path.write_text(backup, encoding="utf-8")
elif cfg_path.is_file():
    os.remove(cfg_path)

from PIL import Image  # noqa: E402
for name in ("主界面.png", "飞速模式警告.png"):
    fp = os.path.join(OUT, name)
    if os.path.isfile(fp):
        im = Image.open(fp)
        print(name, im.size, os.path.getsize(fp), flush=True)