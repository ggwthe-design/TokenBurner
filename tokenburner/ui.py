# -*- coding: utf-8 -*-
"""主窗口。使用 tkinter + ttk，自带深色主题，无第三方 GUI 依赖。"""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk
from typing import Any

from . import __version__, api, config, headers_presets, modes, protocols
from .engine import BurnEngine, EngineConfig

BG = "#12151c"
PANEL = "#1a1f29"
PANEL2 = "#222836"
FG = "#e6e9ef"
MUTED = "#8b93a7"
ACCENT = "#4c8dff"
OK = "#3ddc84"
WARN = "#ffb340"
DANGER = "#ff5c5c"
BORDER = "#2c3444"


def _fmt_int(n) -> str:
    return f"{int(n):,}"


def _fmt_duration(sec: float) -> str:
    sec = int(max(0, sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def apply_theme(root: tk.Tk):
    root.configure(bg=BG)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure(".", background=BG, foreground=FG, fieldbackground=PANEL2,
                    bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER)
    style.configure("TFrame", background=BG)
    style.configure("Panel.TFrame", background=PANEL)
    style.configure("TLabel", background=BG, foreground=FG, font=("Microsoft YaHei UI", 10))
    style.configure("Panel.TLabel", background=PANEL, foreground=FG, font=("Microsoft YaHei UI", 10))
    style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=("Microsoft YaHei UI", 9))
    style.configure("PanelMuted.TLabel", background=PANEL, foreground=MUTED, font=("Microsoft YaHei UI", 9))
    style.configure("Title.TLabel", background=BG, foreground=FG, font=("Microsoft YaHei UI", 16, "bold"))
    style.configure("Sub.TLabel", background=BG, foreground=MUTED, font=("Microsoft YaHei UI", 10))
    style.configure("Stat.TLabel", background=PANEL, foreground=FG, font=("Consolas", 18, "bold"))
    style.configure("StatName.TLabel", background=PANEL, foreground=MUTED, font=("Microsoft YaHei UI", 9))
    style.configure("TEntry", fieldbackground=PANEL2, foreground=FG, insertcolor=FG, padding=6)
    style.configure("TCombobox", fieldbackground=PANEL2, background=PANEL2, foreground=FG,
                    arrowcolor=FG, padding=5)
    style.map("TCombobox", fieldbackground=[("readonly", PANEL2)],
              selectbackground=[("readonly", PANEL2)], selectforeground=[("readonly", FG)])
    style.configure("TButton", background=PANEL2, foreground=FG, padding=(14, 7), borderwidth=1)
    style.map("TButton", background=[("active", "#2e3850"), ("disabled", "#1b202b")],
              foreground=[("disabled", "#4d5464")])
    style.configure("Accent.TButton", background=ACCENT, foreground="#ffffff", padding=(18, 9),
                    font=("Microsoft YaHei UI", 10, "bold"))
    style.map("Accent.TButton", background=[("active", "#3d78e0"), ("disabled", "#2b3346")],
              foreground=[("disabled", "#5b6478")])
    style.configure("Danger.TButton", background="#3a1f22", foreground=DANGER, padding=(18, 9),
                    font=("Microsoft YaHei UI", 10, "bold"))
    style.configure("Stop.TButton", background=DANGER, foreground="#ffffff", padding=(18, 9),
                    font=("Microsoft YaHei UI", 10, "bold"))
    style.configure("TSpinbox", fieldbackground=PANEL2, foreground=FG, arrowcolor=FG, padding=5)
    style.configure("TCheckbutton", background=BG, foreground=FG)
    style.configure("Panel.TCheckbutton", background=PANEL, foreground=FG)
    style.configure("Panel.TRadiobutton", background=PANEL, foreground=FG)
    style.configure("TRadiobutton", background=BG, foreground=FG)
    style.configure("TNotebook", background=BG, borderwidth=0)
    style.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(16, 8))
    style.map("TNotebook.Tab", background=[("selected", PANEL2)], foreground=[("selected", FG)])
    style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=FG,
                    rowheight=26, borderwidth=0, font=("Microsoft YaHei UI", 9))
    style.configure("Treeview.Heading", background=PANEL2, foreground=MUTED,
                    font=("Microsoft YaHei UI", 9, "bold"), borderwidth=0)
    style.map("Treeview", background=[("selected", "#2d4a7a")], foreground=[("selected", "#ffffff")])
    style.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=PANEL2, borderwidth=0)


class ModeCard(tk.Frame):
    """三选一的模式卡片。"""

    def __init__(self, parent, spec: modes.ModeSpec, var: tk.StringVar, command, wrap=190):
        super().__init__(parent, bg=PANEL, highlightthickness=1, highlightbackground=BORDER,
                         highlightcolor=BORDER, bd=0, padx=12, pady=10, cursor="hand2")
        self.spec = spec
        self.var = var
        self.command = command
        self.color = DANGER if spec.danger else ACCENT
        self.dot = tk.Canvas(self, width=14, height=14, bg=PANEL, highlightthickness=0)
        self.dot.grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, 8), pady=2)
        self.title = tk.Label(self, text=spec.label, bg=PANEL, fg=FG,
                              font=("Microsoft YaHei UI", 11, "bold"), anchor="w")
        self.title.grid(row=0, column=1, sticky="w")
        self.desc = tk.Label(self, text=spec.blurb, bg=PANEL, fg=MUTED, justify="left",
                             anchor="w", wraplength=wrap, font=("Microsoft YaHei UI", 8))
        self.desc.grid(row=1, column=1, sticky="w", pady=(2, 0))
        for w in (self, self.title, self.desc, self.dot):
            w.bind("<Button-1>", self._click)
        self.refresh()

    def _click(self, _evt=None):
        self.var.set(self.spec.key)
        self.command()

    def refresh(self):
        active = self.var.get() == self.spec.key
        bg = "#232c40" if active else PANEL
        border = self.color if active else BORDER
        self.configure(bg=bg, highlightbackground=border)
        for w in (self.title, self.desc, self.dot):
            w.configure(bg=bg)
        self.dot.delete("dot")
        fill = self.color if active else bg
        outline = self.color if active else MUTED
        self.dot.create_oval(3, 3, 12, 12, fill=fill, outline=outline)


class TokenBurnerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.settings = config.load_settings()
        self._queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.engine: BurnEngine | None = None
        self.models: list[dict] = []
        self.model_root = ""
        self.test_result: api.TestResult | None = None
        self._building = False
        self._turbo_ack = False
        self._pending_test_token = None
        self._pending_fetch_token = None
        self._stopping = False
        self._was_live = False

        root.title(f"TokenBurner 流水器  v{__version__}")
        root.update_idletasks()
        try:
            self._scale = max(1.0, min(3.0, float(root.tk.call("tk", "scaling")) / 1.3333))
        except Exception:
            self._scale = 1.0
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        k = self._scale
        # 预留标题栏与任务栏，避免窗口比屏幕还高导致底部被裁掉
        win_w = min(int(1180 * k), max(900, sw - int(60 * k)))
        win_h = min(int(980 * k), max(640, sh - int(115 * k)))
        pos_x = max(0, (sw - win_w) // 2)
        pos_y = max(0, (sh - win_h) // 2 - int(70 * k))
        root.geometry(f"{win_w}x{win_h}+{pos_x}+{pos_y}")
        root.minsize(min(win_w, int(1100 * k)), min(win_h, int(720 * k)))
        apply_theme(root)
        self._build()
        self._load_settings()
        self._refresh_start_state()
        root.protocol("WM_DELETE_WINDOW", self._on_close)
        root.after(120, self._drain_queue)
        root.after(500, self._tick_stats)

    # ------------------------------------------------------------ 布局
    def _build(self):
        outer = ttk.Frame(self.root, padding=(18, 14, 18, 12))
        outer.pack(fill="both", expand=True)

        head = ttk.Frame(outer)
        head.pack(fill="x", pady=(0, 12))
        ttk.Label(head, text="TokenBurner 流水器", style="Title.TLabel").pack(side="left")
        ttk.Label(head, text="  并发消耗测试工具 · 仅用于你自己的账号额度",
                  style="Sub.TLabel").pack(side="left", pady=(6, 0))
        self.badge = tk.Label(head, text="● 未连接", bg=BG, fg=MUTED, font=("Microsoft YaHei UI", 10))
        self.badge.pack(side="right", pady=(6, 0))

        body = ttk.Frame(outer)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=0, minsize=int(430 * self._scale))
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew")

        self._build_connection(left)
        self._build_modes(left)
        self._build_headers(left)
        self._build_persona(left)
        self._build_right(right)

        foot = ttk.Frame(outer)
        foot.pack(fill="x", pady=(10, 0))
        ttk.Label(foot, text=f"配置保存在 {config.CONFIG_PATH}", style="Muted.TLabel").pack(side="left")
        self.clock = ttk.Label(foot, text="", style="Muted.TLabel")
        self.clock.pack(side="right")

    def _section(self, parent, title: str, hint: str = "") -> ttk.Frame:
        box = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=BORDER, bd=0)
        box.pack(fill="x", pady=(0, 10))
        inner = ttk.Frame(box, style="Panel.TFrame", padding=(14, 8))
        inner.pack(fill="x")
        row = ttk.Frame(inner, style="Panel.TFrame")
        row.pack(fill="x")
        ttk.Label(row, text=title, style="Panel.TLabel",
                  font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
        if hint:
            ttk.Label(row, text=hint, style="PanelMuted.TLabel").pack(side="right")
        return inner

    # ------------------------------------------------------------ 连接区
    def _build_connection(self, parent):
        inner = self._section(parent, "1. 连接", "填入地址与密钥后拉取模型")
        ttk.Label(inner, text="API 请求地址", style="PanelMuted.TLabel").pack(anchor="w", pady=(6, 3))
        self.var_url = tk.StringVar()
        row = ttk.Frame(inner, style="Panel.TFrame")
        row.pack(fill="x")
        ttk.Entry(row, textvariable=self.var_url).pack(side="left", fill="x", expand=True)
        ttk.Label(inner, text="API Key", style="PanelMuted.TLabel").pack(anchor="w", pady=(9, 3))
        row2 = ttk.Frame(inner, style="Panel.TFrame")
        row2.pack(fill="x")
        self.var_key = tk.StringVar()
        self.entry_key = ttk.Entry(row2, textvariable=self.var_key, show="•")
        self.entry_key.pack(side="left", fill="x", expand=True)
        self.var_show_key = tk.BooleanVar(value=False)
        ttk.Checkbutton(row2, text="显示", variable=self.var_show_key,
                        command=self._toggle_key, style="Panel.TCheckbutton").pack(side="left", padx=(8, 0))

        row3 = ttk.Frame(inner, style="Panel.TFrame")
        row3.pack(fill="x", pady=(11, 0))
        self.btn_fetch = ttk.Button(row3, text="拉取模型", command=self._on_fetch_models)
        self.btn_fetch.pack(side="left")
        self.fetch_state = tk.Label(row3, text="", bg=PANEL, fg=MUTED, font=("Microsoft YaHei UI", 9))
        self.fetch_state.pack(side="left", padx=(10, 0))

        ttk.Label(inner, text="选择模型（只能选拉取到的）", style="PanelMuted.TLabel").pack(anchor="w", pady=(11, 3))
        self.var_model = tk.StringVar()
        self.cmb_model = ttk.Combobox(inner, textvariable=self.var_model, state="disabled", values=[])
        self.cmb_model.pack(fill="x")
        self.cmb_model.bind("<<ComboboxSelected>>", lambda e: self._on_model_selected())

        ttk.Label(inner, text="接口协议（决定请求格式）", style="PanelMuted.TLabel").pack(anchor="w", pady=(9, 3))
        self.var_protocol = tk.StringVar(value="自动识别（推荐）")
        self.cmb_protocol = ttk.Combobox(inner, textvariable=self.var_protocol, state="readonly",
                                         values=[label for _, label in protocols.PROTOCOL_OPTIONS])
        self.cmb_protocol.pack(fill="x")
        self.cmb_protocol.bind("<<ComboboxSelected>>", lambda e: self._on_protocol_changed())
        self.var_url.trace_add("write", lambda *a: self._invalidate_test("请求地址已变更，请重新测试"))
        self.var_key.trace_add("write", lambda *a: self._invalidate_test("密钥已变更，请重新测试"))

        row4 = ttk.Frame(inner, style="Panel.TFrame")
        row4.pack(fill="x", pady=(11, 0))
        self.btn_test = ttk.Button(row4, text="连接测试", command=self._on_test)
        self.btn_test.pack(side="left")
        self.test_state = tk.Label(row4, text="尚未测试", bg=PANEL, fg=MUTED,
                                   font=("Microsoft YaHei UI", 9), anchor="w", justify="left")
        self.test_state.pack(side="left", padx=(10, 0), fill="x", expand=True)

    def _toggle_key(self):
        self.entry_key.configure(show="" if self.var_show_key.get() else "•")

    # ------------------------------------------------------------ 模式区
    def _build_modes(self, parent):
        inner = self._section(parent, "2. 消耗模式", "三档速度")
        self.var_mode = tk.StringVar(value=self.settings.mode)
        grid = ttk.Frame(inner, style="Panel.TFrame")
        grid.pack(fill="x", pady=(8, 6))
        self.mode_cards: list[ModeCard] = []
        for i, spec in enumerate(modes.MODES):
            card = ModeCard(grid, spec, self.var_mode, self._on_mode_click,
                            wrap=int(190 * self._scale))
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 6, 0))
            grid.columnconfigure(i, weight=1)
            self.mode_cards.append(card)

        row = ttk.Frame(inner, style="Panel.TFrame")
        row.pack(fill="x", pady=(4, 0))
        ttk.Label(row, text="并发数", style="PanelMuted.TLabel").pack(side="left")
        self.var_conc = tk.IntVar(value=self.settings.concurrency)
        self.spin_conc = ttk.Spinbox(row, from_=1, to=99, width=5, textvariable=self.var_conc)
        self.spin_conc.pack(side="left", padx=(8, 6))
        ttk.Label(row, text="1–99，默认 1", style="PanelMuted.TLabel").pack(side="left")
        self.lbl_conc_hint = ttk.Label(row, text="", style="PanelMuted.TLabel")
        self.lbl_conc_hint.pack(side="right")
        self.var_conc.trace_add("write", lambda *a: self._on_conc_changed())

    # ------------------------------------------------------------ 请求头
    def _build_headers(self, parent):
        inner = self._section(parent, "3. Agent 请求头", "只放行特定客户端的站点需要这层指纹")
        self.var_header = tk.StringVar(value=self.settings.header_preset)
        self.cmb_header = ttk.Combobox(inner, textvariable=self.var_header, state="readonly",
                                       values=[p.label for p in headers_presets.PRESETS])
        self.cmb_header.pack(fill="x", pady=(7, 0))
        self.header_hint = tk.Label(inner, text="", bg=PANEL, fg=MUTED, justify="left", anchor="w",
                                    wraplength=int(380 * self._scale), font=("Microsoft YaHei UI", 8))
        self.header_hint.bind("<Configure>", lambda e: self.header_hint.configure(
            wraplength=max(120, e.width - 4)))
        self.header_hint.pack(fill="x", pady=(6, 0))
        self.cmb_header.bind("<<ComboboxSelected>>", lambda e: self._on_header_changed())
        row = ttk.Frame(inner, style="Panel.TFrame")
        row.pack(fill="x", pady=(7, 0))
        self.var_custom = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text="附加自定义请求头", variable=self.var_custom,
                        command=self._toggle_custom, style="Panel.TCheckbutton").pack(side="left")
        self.entry_custom = ttk.Entry(inner, state="disabled")
        self._custom_tip = ttk.Label(inner, text="格式 Name: Value，每行一个", style="PanelMuted.TLabel")
        self.entry_custom.configure(foreground=MUTED)
        self.entry_custom.bind("<KeyRelease>", lambda e: self._invalidate_test("请求头已变更，请重新测试"))


    def _toggle_custom(self):
        on = self.var_custom.get()
        if on:
            self.entry_custom.configure(state="normal")
            self.entry_custom.pack(fill="x", pady=(5, 0))
            self._custom_tip.pack(anchor="w", pady=(2, 0))
            if not self.entry_custom.get().strip():
                self.entry_custom.insert(0, "X-Title: TokenBurner")
        else:
            self.entry_custom.pack_forget()
            self._custom_tip.pack_forget()
            self.entry_custom.delete(0, "end")
        self._invalidate_test("请求头已变更，请重新测试")

    # ------------------------------------------------------------ 拟人/机器
    def _build_persona(self, parent):
        inner = self._section(parent, "4. 消耗内容", "决定每次请求发什么")
        self.var_persona = tk.StringVar(value=self.settings.persona)
        row = ttk.Frame(inner, style="Panel.TFrame")
        row.pack(fill="x", pady=(5, 0))
        for key, label in modes.PERSONAS:
            short = ("拟人模式 · 多轮会话，上下文越聊越长"
                     if key == "human" else "机器模式 · 批量重复任务")
            ttk.Radiobutton(row, text=short, value=key, variable=self.var_persona,
                            style="Panel.TRadiobutton").pack(side="left", padx=(0, 16))

    # ------------------------------------------------------------ 右侧统计
    def _build_right(self, parent):
        right = ttk.Frame(parent)
        right.pack(fill="both", expand=True)

        stats = tk.Frame(right, bg=PANEL, highlightthickness=1, highlightbackground=BORDER, bd=0)
        stats.pack(fill="x", pady=(0, 12))
        grid = tk.Frame(stats, bg=PANEL, padx=14, pady=14)
        grid.pack(fill="x")
        self.stat_labels: dict[str, tk.Label] = {}
        defs = [
            ("total_tokens", "累计 Token", 0), ("requests", "请求数", 1), ("rpm", "RPM", 2),
            ("tps", "Token/秒", 3), ("ok", "成功", 0), ("failed", "失败", 1),
            ("inflight", "在途", 2), ("elapsed", "运行时长", 3),
        ]
        for i, (k, name, col) in enumerate(defs):
            r = 0 if i < 4 else 2
            cell = tk.Frame(grid, bg=PANEL)
            cell.grid(row=r, column=col, sticky="nsew", padx=(0, 12), pady=(0 if r == 0 else 12, 0))
            grid.columnconfigure(col, weight=1)
            tk.Label(cell, text=name, bg=PANEL, fg=MUTED, font=("Microsoft YaHei UI", 9)).pack(anchor="w")
            lab = tk.Label(cell, text="0", bg=PANEL, fg=FG, font=("Microsoft YaHei UI", 20, "bold"))
            lab.pack(anchor="w")
            self.stat_labels[k] = lab

        self.lbl_est = tk.Label(stats, text="", bg=PANEL, fg=WARN, anchor="w", justify="left",
                                 font=("Microsoft YaHei UI", 9), wraplength=340)
        self.lbl_est.pack(fill="x", padx=14, pady=(0, 11))
        self.lbl_est.bind("<Configure>", lambda e: self.lbl_est.configure(wraplength=max(200, e.width - 4)))

        self.lbl_last = tk.Label(right, text="最近状态：待机", bg=BG, fg=MUTED, anchor="w", justify="left",
                                 font=("Microsoft YaHei UI", 9), wraplength=340)
        self.lbl_last.pack(fill="x", pady=(0, 8))
        self.lbl_last.bind("<Configure>", lambda e: self.lbl_last.configure(wraplength=max(200, e.width - 4)))

        logbox = tk.Frame(right, bg=PANEL, highlightthickness=1, highlightbackground=BORDER, bd=0)
        logbox.pack(fill="both", expand=True)
        head = tk.Frame(logbox, bg=PANEL)
        head.pack(fill="x", padx=14, pady=(10, 6))
        tk.Label(head, text="运行日志", bg=PANEL, fg=FG, font=("Microsoft YaHei UI", 10, "bold")).pack(side="left")
        ttk.Button(head, text="清空", command=self._clear_log).pack(side="right")
        self.log = tk.Text(logbox, bg="#0e1117", fg="#c9d1e0", insertbackground=FG, relief="flat",
                           font=("Consolas", 9), wrap="word", padx=10, pady=8, height=8,
                           state="disabled")
        self.log.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.log.tag_configure("ok", foreground=OK)
        self.log.tag_configure("err", foreground=DANGER)
        self.log.tag_configure("warn", foreground=WARN)
        self.log.tag_configure("dim", foreground=MUTED)
        self.log.tag_configure("info", foreground=FG)

        ctrl = tk.Frame(right, bg=PANEL, highlightthickness=1, highlightbackground=BORDER, bd=0)
        ctrl.pack(fill="x", pady=(12, 0))
        inner = ttk.Frame(ctrl, style="Panel.TFrame", padding=(14, 12))
        inner.pack(fill="x")
        self.btn_start = ttk.Button(inner, text="启动消耗", style="Accent.TButton", command=self._on_start)
        self.btn_start.pack(side="left")
        self.btn_stop = ttk.Button(inner, text="停止", style="Stop.TButton", command=self._on_stop, state="disabled")
        self.btn_stop.pack(side="left", padx=(10, 0))
        self.lbl_gate = tk.Label(inner, text="需先完成连接测试", bg=PANEL, fg=MUTED, font=("Microsoft YaHei UI", 9))
        self.lbl_gate.pack(side="left", padx=(14, 0))

    # ------------------------------------------------------------ 设置读写
    def _load_settings(self):
        s = self.settings
        self.var_url.set(s.base_url)
        self.var_key.set(s.api_key)
        self.var_mode.set(s.mode if s.mode in modes.MODE_BY_KEY else "normal")
        self.var_conc.set(max(1, min(99, int(s.concurrency or 1))))
        self.var_persona.set(s.persona if s.persona in dict(modes.PERSONAS) else "human")
        proto_key = s.protocol if s.protocol in protocols.PROTOCOL_BY_KEY else "auto"
        self.var_protocol.set(protocols.PROTOCOL_LABELS.get(proto_key, "自动识别（推荐）"))
        label = headers_presets.PRESET_BY_KEY.get(s.header_preset, headers_presets.PRESETS[0]).label
        self.var_header.set(label)
        self._on_header_changed()
        for c in self.mode_cards:
            c.refresh()
        self._on_mode_click(silent=True)
        self._on_conc_changed()
        self._update_estimate()

    def _selected_preset(self) -> headers_presets.HeaderPreset:
        label = self.var_header.get()
        for p in headers_presets.PRESETS:
            if p.label == label:
                return p
        return headers_presets.PRESETS[0]

    def _custom_headers(self) -> dict[str, str]:
        if not self.var_custom.get():
            return {}
        out: dict[str, str] = {}
        raw = self.entry_custom.get()
        for line in raw.replace("\\n", "\n").splitlines():
            line = line.strip()
            if not line or ":" not in line:
                continue
            k, v = line.split(":", 1)
            k, v = k.strip(), v.strip()
            if k:
                out[k] = v
        return out

    # ------------------------------------------------------------ 事件
    def _on_mode_click(self, silent: bool = False):
        spec = modes.MODE_BY_KEY.get(self.var_mode.get(), modes.MODES[1])
        if spec.danger and not silent:
            if self._turbo_warning():
                self._turbo_ack = True
            else:
                self.var_mode.set("normal")
                self._turbo_ack = False
                spec = modes.MODE_BY_KEY["normal"]
        elif spec.key != "turbo":
            self._turbo_ack = False
        for card in self.mode_cards:
            card.refresh()
        self._update_estimate()
        self._refresh_start_state()

    def _update_estimate(self):
        if not hasattr(self, "lbl_est"):
            return
        spec = modes.MODE_BY_KEY.get(self.var_mode.get(), modes.MODES[1])
        try:
            c = max(1, min(99, int(self.var_conc.get() or 1)))
        except Exception:
            c = 1
        interval = modes.effective_interval(spec, c)
        rpm = 60.0 / max(interval, 0.01) * c
        per_req = spec.default_max_tokens
        tok_per_min = rpm * per_req
        self.lbl_est.configure(
            text=f"理论上限：约 {tok_per_min:,.0f} token/分钟 · {tok_per_min * 60:,.0f} token/小时。"
                 f"按每次输出上限 {per_req} token 估算，实际以服务端返回与计费为准。"
        )

    def _turbo_warning(self) -> bool:
        """模态警告窗口。返回 True 表示用户确认继续使用飞速模式。"""
        try:
            conc = max(1, min(99, int(self.var_conc.get() or 1)))
        except Exception:
            conc = 1
        spec = modes.MODE_BY_KEY["turbo"]
        rpm = 60.0 / max(modes.effective_interval(spec, conc), 0.01) * conc
        result = {"ok": False}

        top = tk.Toplevel(self.root)
        top.title("警告 · 飞速模式")
        top.configure(bg=BG)
        top.resizable(False, False)
        top.transient(self.root)
        top.grab_set()
        k = self._scale
        w, h = int(700 * k), int(430 * k)
        x = self.root.winfo_rootx() + (self.root.winfo_width() - w) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - h) // 3
        top.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
        head = tk.Frame(top, bg="#2a1518", height=64)
        head.pack(fill="x")
        head.pack_propagate(False)
        tk.Label(head, text="⚠  飞速模式会极快地消耗余额", bg="#2a1518", fg=DANGER,
                 font=("Microsoft YaHei UI", 13, "bold")).pack(side="left", padx=20)
        body = tk.Frame(top, bg=BG, padx=22, pady=18)
        body.pack(fill="both", expand=True)
        txt = (
            "该模式把每个并发的请求间隔压到约 0.15 秒，单次输出上限提升到 8192 token。\n"
            f"当前并发为 {conc}，预计每分钟约发出 {rpm:,.0f} 次请求，账单增长会远超你的预期。\n\n"
            "请确认这是你自己账号的额度，并且你清楚可能产生的费用。"
        )
        tk.Label(body, text=txt, bg=BG, fg=FG, justify="left", anchor="w",
                 wraplength=int(640 * k), font=("Microsoft YaHei UI", 10)).pack(anchor="w", fill="x")
        row = tk.Frame(body, bg=BG)
        row.pack(side="bottom", fill="x", pady=(16, 0))

        def confirm():
            result["ok"] = True
            top.destroy()

        def cancel():
            result["ok"] = False
            top.destroy()

        ttk.Button(row, text="取消，换回一般模式", command=cancel).pack(side="right", padx=(10, 0))
        ttk.Button(row, text="我明白风险，继续", style="Danger.TButton",
                   command=confirm).pack(side="right", padx=(0, 10))
        top.protocol("WM_DELETE_WINDOW", cancel)
        top.lift()
        top.focus_force()
        top.wait_window()
        return result["ok"]

    def _on_conc_changed(self):
        raw = self.var_conc.get()
        try:
            v = int(raw)
        except Exception:
            v = 1
        if v < 1:
            v = 1
        if v > 99:
            v = 99
            self.var_conc.set(99)
        spec = modes.MODE_BY_KEY.get(self.var_mode.get(), modes.MODES[1])
        interval = modes.effective_interval(spec, v)
        rpm = int(60.0 / max(interval, 0.01) * v)
        self.lbl_conc_hint.configure(text=f"约 {rpm} 请求/分钟")
        self._update_estimate()

    def _selected_protocol_key(self) -> str:
        label = self.var_protocol.get()
        for key, text in protocols.PROTOCOL_OPTIONS:
            if text == label:
                return key
        return "auto"

    def _on_protocol_changed(self):
        self._invalidate_test("协议已变更，请重新测试")

    def _on_header_changed(self):
        p = self._selected_preset()
        self.header_hint.configure(text=p.blurb)
        self._invalidate_test("请求头已变更，请重新测试")

    def _on_model_selected(self):
        self._invalidate_test("模型已变更，请重新测试")

    def _on_fetch_models(self):
        if self._building:
            return
        url = self.var_url.get().strip()
        key = self.var_key.get().strip()
        if not url or not key:
            messagebox.showwarning("缺少信息", "请先填入 API 请求地址和 API Key。")
            return
        self._building = True
        self.btn_fetch.configure(state="disabled", text="拉取中…")
        self.fetch_state.configure(text="正在请求 /models …", fg=MUTED)
        self._log("info", f"开始拉取模型：{url}")
        # 界面变量只能在主线程读取，先取好再进后台
        preset_key, hdrs = headers_presets.resolve_headers(
            self._selected_preset().key, self.var_model.get().strip())
        hdrs.update(self._custom_headers())
        proto = self._selected_protocol_key()
        token = (url, key, preset_key, proto)
        self._pending_fetch_token = token

        def work():
            res = api.fetch_models(url, key, hdrs, protocol=proto)
            self._queue.put(("models", (res, token)))

        threading.Thread(target=work, daemon=True).start()

    def _apply_models(self, res: api.ModelFetchResult, token=None):
        if token is not None and token != self._pending_fetch_token:
            self._building = False
            self.btn_fetch.configure(state="normal", text="拉取模型")
            self._log("dim", "旧的模型拉取结果已丢弃（参数已变更）")
            return
        self._pending_fetch_token = None
        self._building = False
        self.btn_fetch.configure(state="normal", text="拉取模型")
        if res.error or not res.models:
            self.fetch_state.configure(text="拉取失败", fg=DANGER)
            self._log("err", f"拉取模型失败：{res.error}")
            messagebox.showerror("拉取失败", res.error or "没有拿到任何模型")
            return
        self.models = res.models
        self.model_root = res.root
        ids = [m["id"] for m in res.models]
        self.cmb_model.configure(values=ids, state="readonly")
        if self.var_model.get() not in ids:
            if self.var_model.get().strip():
                self.var_model.set("")
                self._invalidate_test("模型不在新列表中，请重新选择并测试")
            else:
                self.var_model.set("")
        proto_label = protocols.PROTOCOL_LABELS.get(res.protocol, res.protocol)
        self.fetch_state.configure(text=f"已获取 {len(ids)} 个模型 · {proto_label}", fg=OK)
        self._log("ok", f"成功获取 {len(ids)} 个模型（{proto_label} · 根地址 {res.root}）")
        for m in res.models[:40]:
            self._log("dim", f"  · {m['id']}  {m['display'] if m['display'] != m['id'] else ''}")
        if len(res.models) > 40:
            self._log("dim", f"  … 其余 {len(res.models) - 40} 个已省略")
        self._refresh_start_state()

    def _on_test(self):
        if self._building:
            return
        url = self.var_url.get().strip()
        key = self.var_key.get().strip()
        model = self.var_model.get().strip()
        if not (url and key and model):
            messagebox.showwarning("缺少信息", "请先完成地址、密钥、模型三项。")
            return
        self._building = True
        self.btn_test.configure(state="disabled", text="测试中…")
        self.test_state.configure(text="正在握手…", fg=MUTED)
        self._log("info", f"连接测试：model={model}")
        preset_key, hdrs = headers_presets.resolve_headers(
            self._selected_preset().key, model)
        hdrs.update(self._custom_headers())
        proto = self._selected_protocol_key()
        token = (url, key, model, preset_key, proto)
        self._pending_test_token = token

        def work():
            res = api.connection_test(url, key, model, hdrs, protocol=proto)
            self._queue.put(("test", (res, token)))

        threading.Thread(target=work, daemon=True).start()

    def _apply_test(self, res: api.TestResult, token=None):
        if token is not None and token != self._pending_test_token:
            self._building = False
            self.btn_test.configure(state="normal", text="连接测试")
            self._log("dim", "旧的连接测试结果已丢弃（参数已变更）")
            return
        self._pending_test_token = None
        self._building = False
        self.btn_test.configure(state="normal", text="连接测试")
        self.test_result = res
        if res.ok:
            self.test_state.configure(text=res.detail, fg=OK)
            self.badge.configure(text="● 连接正常", fg=OK)
            self._log("ok", f"连接测试通过：{res.detail}")
        else:
            self.test_state.configure(text=res.detail[:120], fg=DANGER)
            self.badge.configure(text="● 连接失败", fg=DANGER)
            self._log("err", f"连接测试失败：{res.detail}")
        self._refresh_start_state()

    def _refresh_start_state(self):
        if not hasattr(self, "btn_start"):
            return
        ready = bool(self.test_result and self.test_result.ok)
        active = self.engine is not None and self.engine.is_running()
        live = self.engine is not None and self.engine.has_live_workers()
        running = active or live
        if running:
            self.btn_start.configure(state="disabled")
            self.btn_stop.configure(state="normal" if active else "disabled")
            if active:
                self.lbl_gate.configure(text="运行中", fg=ACCENT)
            else:
                self.lbl_gate.configure(text="正在停止，等待在途请求…", fg=WARN)
        else:
            self.btn_start.configure(state="normal" if ready else "disabled")
            self.btn_stop.configure(state="disabled")
            self.lbl_gate.configure(
                text="就绪，可以启动" if ready else "需先完成连接测试",
                fg=OK if ready else MUTED,
            )

    def _invalidate_test(self, reason: str):
        had = self.test_result is not None
        self.test_result = None
        self._pending_test_token = None
        if had:
            if hasattr(self, "test_state"):
                self.test_state.configure(text=reason, fg=WARN)
            if hasattr(self, "badge"):
                self.badge.configure(text="● 未连接", fg=MUTED)
        self._refresh_start_state()

    def _collect_settings(self) -> config.Settings:
        s = config.Settings()
        s.base_url = self.var_url.get().strip()
        s.api_key = self.var_key.get().strip()
        s.model = self.var_model.get().strip()
        s.mode = self.var_mode.get()
        try:
            conc = int(self.var_conc.get() or 1)
        except Exception:
            conc = 1
        s.concurrency = max(1, min(99, conc))
        s.header_preset = self._selected_preset().key
        s.persona = self.var_persona.get()
        s.protocol = self._selected_protocol_key()
        s.custom_headers = self._custom_headers()
        return s

    def _on_start(self):
        if not (self.test_result and self.test_result.ok):
            messagebox.showwarning("还不能启动", "请先通过连接测试。")
            return
        if self.engine is not None and self.engine.has_live_workers():
            messagebox.showwarning("请稍候", "上一轮请求仍在收尾，等状态变为「就绪」后再启动。")
            return
        s = self._collect_settings()
        if not s.model:
            messagebox.showwarning("缺少模型", "请先拉取并选择一个模型，再完成连接测试。")
            return
        if s.mode == "turbo" and not self._turbo_ack:
            if not self._turbo_warning():
                self.var_mode.set("normal")
                self._turbo_ack = False
                self._on_mode_click(silent=True)
                return
            self._turbo_ack = True
        preset_key, headers = headers_presets.resolve_headers(s.header_preset, s.model)
        headers.update(s.custom_headers)
        header_label = headers_presets.PRESET_BY_KEY.get(preset_key).label if preset_key in headers_presets.PRESET_BY_KEY else preset_key
        endpoint = self.test_result.endpoint
        protocol = self.test_result.protocol or s.protocol
        cfg = EngineConfig(
            base_url=s.base_url, api_key=s.api_key, model=s.model, endpoint=endpoint,
            mode=s.mode, concurrency=s.concurrency, persona=s.persona,
            headers=headers, header_label=header_label, protocol=protocol,
            stream=bool(self.test_result.stream_ok),
            timeout=180,
        )
        try:
            config.save_settings(s)
        except Exception as e:
            self._log("warn", f"配置保存失败：{e}")
        self.engine = BurnEngine(cfg, on_event=self._engine_event)
        self.engine.start()
        self._was_live = True
        spec = modes.MODE_BY_KEY[s.mode]
        self._log("warn", f"启动 · {spec.label} · 并发 {s.concurrency} · 模型 {s.model}")
        self._log("dim", f"协议 {protocols.PROTOCOL_LABELS.get(protocol, protocol)} · "
                          f"端点 {endpoint} · 请求头 {header_label}")
        self._reset_stats()
        self._refresh_start_state()

    def _on_stop(self):
        if self.engine:
            self.engine.stop()
            s = self.engine.snapshot()
            self._log("warn", f"已停止 · 共 {s.requests} 次请求 · {_fmt_int(s.total_tokens)} token")
        self._refresh_start_state()

    # ------------------------------------------------------------ 引擎事件
    def _engine_event(self, kind: str, payload):
        self._queue.put(("engine", (kind, payload)))

    def _handle_engine(self, kind: str, payload):
        if kind == "result":
            if payload["ok"]:
                self._log("ok", f"{payload['label']} {payload['status']} {payload['latency']}ms "
                                f"+{payload['tokens']} tok")
            else:
                self._log("err", f"{payload['label']} {payload.get('status') or '---'} {payload['error']}")
        elif kind == "fatal":
            self._log("err", f"致命错误，已停止：{payload.get('error')}")
            self.badge.configure(text="● 已停止", fg=DANGER)
            self.engine.stop()
            self._refresh_start_state()
        elif kind == "info":
            self._log("warn", (payload or {}).get("text", ""))
        elif kind == "started":
            self.badge.configure(text="● 运行中", fg=ACCENT)
        elif kind == "stopped":
            self.badge.configure(text="● 已停止", fg=MUTED)

    # ------------------------------------------------------------ 队列与统计
    def _drain_queue(self):
        try:
            while True:
                kind, payload = self._queue.get_nowait()
                if kind == "models":
                    res, token = payload
                    self._apply_models(res, token)
                elif kind == "test":
                    res, token = payload
                    self._apply_test(res, token)
                elif kind == "engine":
                    self._handle_engine(*payload)
        except queue.Empty:
            pass
        self.root.after(120, self._drain_queue)

    def _reset_stats(self):
        for k in self.stat_labels:
            self.stat_labels[k].configure(text="0")

    def _tick_stats(self):
        now = datetime.now().strftime("%H:%M:%S")
        self.clock.configure(text=now)
        if self.engine:
            s = self.engine.snapshot()
            self.stat_labels["total_tokens"].configure(text=_fmt_int(s.total_tokens))
            self.stat_labels["requests"].configure(text=_fmt_int(s.requests))
            self.stat_labels["rpm"].configure(text=f"{s.rpm:.0f}")
            self.stat_labels["tps"].configure(text=f"{s.tokens_per_sec:.1f}")
            self.stat_labels["ok"].configure(text=_fmt_int(s.ok), fg=OK if s.ok else MUTED)
            self.stat_labels["failed"].configure(text=_fmt_int(s.failed), fg=DANGER if s.failed else MUTED)
            self.stat_labels["inflight"].configure(text=str(s.inflight), fg=ACCENT if s.inflight else MUTED)
            self.stat_labels["elapsed"].configure(text=_fmt_duration(s.elapsed))
            if s.estimated_tokens:
                self.lbl_est.configure(
                    text=(f"统计中包含约 {_fmt_int(s.estimated_tokens)} token 为本地估算"
                         "（服务端未返回 usage），实际计费以服务端为准。"),
                    fg=WARN)
            if s.last_error:
                self.lbl_last.configure(text=f"最近状态：{s.last_error[:110]}", fg=DANGER)
            elif s.requests:
                msgs = " · ".join(f"{k} ×{v}" for k, v in list(s.error_counts.items())[:3]) or "无错误"
                self.lbl_last.configure(text=f"最近状态：正常 · 错误统计 {msgs}", fg=MUTED)
            live = self.engine.has_live_workers()
            if live:
                self._was_live = True
            elif self._was_live:
                if s.running:
                    self.engine.stop()
                self._was_live = False
                self._refresh_start_state()
        self.root.after(700, self._tick_stats)

    # ------------------------------------------------------------ 日志
    def _log(self, tag: str, text: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self.log.configure(state="normal")
        self.log.insert("end", f"[{ts}] ", ("dim",))
        self.log.insert("end", text + "\n", (tag,))
        self.log.see("end")
        self.log.configure(state="disabled")

    def _clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def _on_close(self):
        if self.engine and self.engine.is_running():
            if not messagebox.askyesno("仍在运行", "消耗任务还在运行，确定要退出吗？"):
                return
            self.engine.stop()
        try:
            config.save_settings(self._collect_settings())
        except Exception:
            pass
        self.root.destroy()


def main():
    root = tk.Tk()
    TokenBurnerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
