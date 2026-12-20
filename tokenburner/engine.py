# -*- coding: utf-8 -*-
"""并发消耗引擎。独立于 UI，便于用命令行直接压测。"""
from __future__ import annotations

import random
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from . import api, modes, personas


@dataclass
class EngineConfig:
    base_url: str
    api_key: str
    model: str
    endpoint: str                  # 完整 URL，例如 https://host/v1/responses
    mode: str = "normal"
    concurrency: int = 1
    persona: str = "human"
    headers: dict[str, str] = field(default_factory=dict)
    header_label: str = ""
    protocol: str = "auto"
    max_output_tokens: int = 0     # 0 用模式默认
    requests_per_second: float = 0.0  # 0 用模式默认
    timeout: int = 180
    stop_on_auth_error: bool = True
    stream: bool = True
    disable_on_stream_fail: bool = True


@dataclass
class Snapshot:
    started_at: float = 0.0
    requests: int = 0
    ok: int = 0
    failed: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_tokens: int = 0
    inflight: int = 0
    last_error: str = ""
    last_status: int | None = None
    last_latency_ms: int = 0
    error_counts: dict[str, int] = field(default_factory=dict)
    rpm: float = 0.0
    tokens_per_sec: float = 0.0
    running: bool = False

    @property
    def elapsed(self) -> float:
        return max(0.0, time.time() - self.started_at) if self.started_at else 0.0


class BurnEngine:
    def __init__(self, cfg: EngineConfig, on_event=None):
        self.cfg = cfg
        self.on_event = on_event or (lambda kind, payload: None)
        self._stop = threading.Event()
        self._cancel = api.CancelToken()
        self._threads: list[threading.Thread] = []
        self._lock = threading.Lock()
        self.snap = Snapshot()
        self._recent_tokens: deque[tuple[float, int]] = deque(maxlen=4096)
        self._recent_requests: deque[float] = deque(maxlen=4096)
        self._sessions = personas.SessionManager(cfg.persona, seed=int(time.time()))
        self._stream_enabled = bool(cfg.stream)
        self.fatal_error = ""

    # ------------------------------------------------------------ 生命周期
    def start(self) -> None:
        spec = modes.MODE_BY_KEY[self.cfg.mode]
        c = max(1, min(99, int(self.cfg.concurrency)))
        self.snap = Snapshot(started_at=time.time(), running=True)
        self._stop.clear()
        self._cancel = api.CancelToken()
        self.fatal_error = ""
        self._threads = []
        self._sessions = personas.SessionManager(self.cfg.persona, seed=int(time.time()) * 31)
        for i in range(c):
            t = threading.Thread(target=self._worker, args=(i, spec), name=f"burn-{i}", daemon=True)
            t.start()
            self._threads.append(t)
        self._monitor = threading.Thread(target=self._ticker, daemon=True)
        self._monitor.start()
        self.on_event("started", {"workers": c, "mode": spec.label})

    def stop(self, join: bool = False, timeout: float = 8.0) -> None:
        self._stop.set()
        self._cancel.set()
        if join:
            deadline = time.time() + timeout
            for t in self._threads:
                t.join(max(0.0, deadline - time.time()))
        self.snap.running = False
        self.on_event("stopped", self.snapshot())

    def is_running(self) -> bool:
        return bool(self.snap.running and any(t.is_alive() for t in self._threads))

    def has_live_workers(self) -> bool:
        """是否还有 worker 线程没退出（停止后在途请求可能仍在返回）。"""
        return any(t.is_alive() for t in self._threads)

    def wait(self, timeout: float | None = None) -> None:
        for t in self._threads:
            t.join(timeout)

    # ------------------------------------------------------------ 统计
    def snapshot(self) -> Snapshot:
        with self._lock:
            s = Snapshot(**{**self.snap.__dict__})
            s.error_counts = dict(self.snap.error_counts)
        return s

    def _record(self, res: api.CallResult, label: str) -> None:
        now = time.time()
        with self._lock:
            self.snap.requests += 1
            self._recent_requests.append(now)
            if res.ok:
                self.snap.ok += 1
                self.snap.prompt_tokens += res.prompt_tokens
                self.snap.completion_tokens += res.completion_tokens
                self.snap.total_tokens += res.total_tokens
                if res.estimated:
                    self.snap.estimated_tokens += res.total_tokens
                if res.total_tokens:
                    self._recent_tokens.append((now, res.total_tokens))
                self.snap.last_status = res.status
                self.snap.last_latency_ms = res.latency_ms
                self.snap.last_error = ""
            elif res.cancelled:
                # 主动停止不算失败
                pass
            else:
                self.snap.failed += 1
                key = self._classify(res)
                self.snap.error_counts[key] = self.snap.error_counts.get(key, 0) + 1
                self.snap.last_error = res.error or key
                self.snap.last_status = res.status
                self.snap.last_latency_ms = res.latency_ms
        self.on_event("result", {"ok": res.ok, "label": label, "status": res.status,
                                 "latency": res.latency_ms, "tokens": res.total_tokens,
                                 "prompt": res.prompt_tokens, "completion": res.completion_tokens,
                                 "estimated": res.estimated, "error": res.error,
                                 "endpoint": res.endpoint, "protocol": res.protocol,
                                 "cancelled": res.cancelled})

    @staticmethod
    def _classify(res: api.CallResult) -> str:
        err = (res.error or "").lower()
        if "客户端指纹" in err or res.status == 403:
            return "403 客户端/权限"
        if res.status == 401:
            return "401 密钥"
        if res.status == 402:
            return "402 余额"
        if res.status == 429:
            return "429 限流"
        if res.status == 400:
            return "400 请求错误"
        if res.status and 500 <= res.status <= 599:
            return f"{res.status} 上游错误"
        if "超时" in err:
            return "超时"
        if "空" in err:
            return "空响应"
        return "其他错误"

    def _ticker(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                now = time.time()
                while self._recent_requests and now - self._recent_requests[0] > 60:
                    self._recent_requests.popleft()
                while self._recent_tokens and now - self._recent_tokens[0][0] > 60:
                    self._recent_tokens.popleft()
                window = max(1.0, min(60.0, self.snap.elapsed))
                self.snap.rpm = len(self._recent_requests) * (60.0 / window)
                tok = sum(t for _, t in self._recent_tokens)
                self.snap.tokens_per_sec = tok / window
            self.on_event("tick", None)
            self._stop.wait(1.0)

    # ------------------------------------------------------------ 工作线程
    def _worker(self, idx: int, spec: modes.ModeSpec) -> None:
        rng = random.Random(0x5EED + idx * 7919 + int(time.time()))
        interval = modes.effective_interval(spec, self.cfg.concurrency)
        max_tokens = self.cfg.max_output_tokens or spec.default_max_tokens
        backoff = 0.0
        while not self._stop.is_set():
            if self.fatal_error:
                return
            with self._lock:
                self.snap.inflight += 1
            try:
                messages = self._sessions.messages(idx, rng)
                res = api.call_once(
                    self.cfg.endpoint, self.cfg.api_key, self.cfg.model, messages,
                    max_tokens, self.cfg.headers, timeout=self.cfg.timeout,
                    stream=self._stream_enabled, protocol=self.cfg.protocol, cancel=self._cancel,
                )
                if (not res.ok and not res.cancelled and self._stream_enabled
                        and self.cfg.disable_on_stream_fail and res.status in (400, 415, 422)):
                    with self._lock:
                        first = self._stream_enabled
                        self._stream_enabled = False
                    if first:
                        self.on_event("info", {"text": "站点不接受流式，已自动降级为非流式"})
                    res = api.call_once(
                        self.cfg.endpoint, self.cfg.api_key, self.cfg.model, messages,
                        max_tokens, self.cfg.headers, timeout=self.cfg.timeout,
                        stream=False, protocol=self.cfg.protocol, cancel=self._cancel,
                    )
                self._record(res, f"w{idx}")
                if res.cancelled or self._stop.is_set():
                    return
                if res.ok:
                    backoff = 0.0
                elif res.status in (401, 402):
                    if self.cfg.stop_on_auth_error:
                        with self._lock:
                            self.fatal_error = res.error or f"HTTP {res.status}"
                        self.on_event("fatal", {"role": "auth", "error": res.error, "status": res.status})
                        return
                else:
                    base = res.retry_after or (backoff if backoff else 1.0)
                    backoff = min(60.0, base * 2 if backoff else base)
            finally:
                with self._lock:
                    self.snap.inflight = max(0, self.snap.inflight - 1)
            if self._stop.is_set():
                return
            # 抖动 ±35%，避免所有 worker 同频
            jitter = interval * rng.uniform(0.65, 1.35)
            wait = jitter + backoff
            if self.cfg.requests_per_second:
                wait = max(wait, 1.0 / max(0.01, min(50.0, self.cfg.requests_per_second)))
            wait = min(wait, 120.0)
            if self._stop.wait(wait):
                return