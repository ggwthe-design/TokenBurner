# -*- coding: utf-8 -*-
"""HTTP 传输层。

只负责"把请求发出去、把流读回来"，线格式交给 protocols.py 的适配器。
支持真流式读取、随时中断、连接复用、Retry-After。
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from typing import Any

import requests

from . import protocols


class ApiError(Exception):
    def __init__(self, message: str, status: int | None = None, body: str = ""):
        super().__init__(message)
        self.status = status
        self.body = body


@dataclass
class CallResult:
    ok: bool
    status: int | None = None
    latency_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    text: str = ""
    error: str = ""
    http_method: str = ""
    endpoint: str = ""
    protocol: str = ""
    estimated: bool = False
    retry_after: float = 0.0
    cancelled: bool = False
    first_byte_ms: int = 0


def normalize_base(url: str) -> str:
    u = (url or "").strip().rstrip("/")
    if not u:
        raise ApiError("接口地址为空")
    if not (u.startswith("http://") or u.startswith("https://")):
        u = "https://" + u
    return u


def candidate_roots(base: str) -> list[str]:
    """用户可能填 https://host、https://host/v1 或 https://host/api/v1。"""
    b = normalize_base(base)
    roots = [b]
    if not b.endswith("/v1"):
        roots.append(b + "/v1")
    if b.endswith("/v1"):
        roots.append(b[: -len("/v1")] + "/api/v1")
    seen, out = set(), []
    for r in roots:
        if r not in seen:
            seen.add(r)
            out.append(r)
    return out


_ENDPOINT_MARKERS = ("/responses", "/chat/completions", "/messages", ":generatecontent", ":streamgeneratecontent")


def is_endpoint(url: str) -> bool:
    low = (url or "").lower()
    return any(m in low for m in _ENDPOINT_MARKERS)


def root_from_endpoint(url: str) -> str:
    """从完整端点反推根地址。"""
    u = (url or "").split("?", 1)[0].rstrip("/")
    for suffix in ("/chat/completions", "/responses", "/messages"):
        if u.lower().endswith(suffix):
            return u[: -len(suffix)]
    low = u.lower()
    idx = low.find("/models/")
    if idx != -1:
        return u[:idx]
    return u


# ---------------------------------------------------------------- 传输与会话

class SessionPool:
    """每个线程一个 Session，复用 TCP 连接。"""

    def __init__(self) -> None:
        self._local = threading.local()

    def get(self) -> requests.Session:
        s = getattr(self._local, "session", None)
        if s is None:
            s = requests.Session()
            s.trust_env = False
            adapter = requests.adapters.HTTPAdapter(pool_connections=8, pool_maxsize=8, max_retries=0)
            s.mount("http://", adapter)
            s.mount("https://", adapter)
            self._local.session = s
        return s

    def close(self) -> None:
        s = getattr(self._local, "session", None)
        if s is not None:
            try:
                s.close()
            except Exception:
                pass
            self._local.session = None


SESSIONS = SessionPool()


class CancelToken:
    """可随时硬掐断在途请求。"""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._responses: set[Any] = set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def set(self) -> None:
        self._event.set()
        with self._lock:
            rs = list(self._responses)
            self._responses.clear()
        for r in rs:
            try:
                r.close()
            except Exception:
                pass

    def wait(self, timeout: float) -> bool:
        return self._event.wait(timeout)

    def register(self, r) -> None:
        with self._lock:
            self._responses.add(r)
        if self._event.is_set():
            try:
                r.close()
            except Exception:
                pass

    def unregister(self, r) -> None:
        with self._lock:
            self._responses.discard(r)


# ---------------------------------------------------------------- 模型列表

@dataclass
class ModelFetchResult:
    models: list[dict[str, Any]] = field(default_factory=list)
    root: str = ""
    endpoint: str = ""
    raw_count: int = 0
    error: str = ""
    protocol: str = ""
    tried: list[str] = field(default_factory=list)


def _pick_models(data: Any) -> list[Any] | None:
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        return None
    for k in ("data", "models"):
        v = data.get(k)
        if isinstance(v, list):
            return v
    return None


def _parse_models(items: list[Any], protocol: str) -> list[dict[str, Any]]:
    models: list[dict[str, Any]] = []
    for it in items:
        if isinstance(it, str):
            mid = it
            display = it
            owner = ""
        elif isinstance(it, dict):
            mid = it.get("id") or it.get("name") or it.get("model") or ""
            display = it.get("display_name") or it.get("displayName") or it.get("display") or mid
            owner = it.get("owned_by") or it.get("publisher") or ""
        else:
            continue
        mid = str(mid).strip()
        if not mid:
            continue
        if mid.startswith("models/"):
            mid = mid[len("models/"):]
        models.append({"id": mid, "display": str(display or mid), "owned_by": str(owner)})
    models.sort(key=lambda m: m["id"])
    return models


def fetch_models(
    base_url: str,
    api_key: str,
    extra_headers: dict[str, str] | None = None,
    timeout: int = 30,
    protocol: str = "auto",
) -> ModelFetchResult:
    tried: list[str] = []
    last_err = ""
    # 地址栏允许直接填完整端点（如 https://host/v1/responses）。拉模型必须回到根地址，
    # 否则会拼成 /v1/responses/models 这种不存在的路径。
    try:
        base_url = root_from_endpoint(normalize_base(base_url)) if is_endpoint(base_url) else base_url
    except ApiError:
        pass
    proto_order = protocols.protocol_order(protocol, "", base_url) if protocol == "auto" else [protocol]
    for pkey in proto_order:
        adapter = protocols.get_adapter(pkey)
        for root in protocols.candidate_roots(base_url, pkey):
            url = root.rstrip("/") + adapter.model_list_path
            tried.append(f"{pkey} {url}")
            try:
                r = SESSIONS.get().get(url, headers=adapter.auth_headers(api_key), timeout=(10, timeout))
            except Exception as e:  # noqa: BLE001
                last_err = f"{type(e).__name__}: {e}"
                continue
            if r.status_code != 200:
                last_err = f"HTTP {r.status_code} {r.text[:160]}"
                continue
            try:
                data = r.json()
            except Exception:
                last_err = "返回不是 JSON"
                continue
            items = _pick_models(data)
            if items is None:
                last_err = "响应里没有 data / models 数组"
                continue
            models = _parse_models(items, pkey)
            if not models:
                last_err = "模型列表为空"
                continue
            return ModelFetchResult(models=models, root=root, endpoint=url, raw_count=len(models),
                                    protocol=pkey, tried=tried)
    return ModelFetchResult(error=last_err or "拉取模型失败", tried=tried)


# ---------------------------------------------------------------- 调用

def _timeout(timeout: int) -> tuple[int, int]:
    try:
        t = max(5, int(timeout))
    except Exception:
        t = 180
    return (min(15, t), t)


def _read_json(r) -> Any:
    try:
        return r.json()
    except Exception:
        try:
            return json.loads(r.text)
        except Exception:
            return None


def call_once(
    base_or_endpoint: str,
    api_key: str,
    model: str,
    messages: list[dict],
    max_tokens: int,
    extra_headers: dict[str, str] | None = None,
    timeout: int = 180,
    stream: bool = False,
    protocol: str = "auto",
    cancel: CancelToken | None = None,
    variant: str = "",
) -> CallResult:
    """发一次请求。base_or_endpoint 可以是根地址，也可以是完整端点。"""
    pkey = protocol
    if pkey in ("", "auto"):
        pkey = protocols.auto_protocol_for_model(model, base_or_endpoint)
    adapter = protocols.get_adapter(pkey)
    t0 = time.perf_counter()
    url_arg = normalize_base(base_or_endpoint)
    if is_endpoint(url_arg):
        root, endpoint = root_from_endpoint(url_arg), url_arg
        req = adapter.build(root, api_key, model, messages, max_tokens, stream, extra_headers, variant)
        req.url = endpoint
    else:
        req = adapter.build(url_arg, api_key, model, messages, max_tokens, stream, extra_headers, variant)

    if cancel is not None and cancel.cancelled:
        return CallResult(False, None, 0, error="已取消", protocol=pkey, endpoint=req.url, cancelled=True)

    def _do(prepared: protocols.PreparedRequest) -> CallResult:
        first_byte = 0
        try:
            r = SESSIONS.get().post(prepared.url, headers=prepared.headers, json=prepared.payload,
                                    timeout=_timeout(timeout), stream=True)
        except requests.Timeout:
            return CallResult(False, None, int((time.perf_counter() - t0) * 1000), error="请求超时",
                              http_method="POST", endpoint=prepared.url, protocol=pkey)
        except Exception as e:  # noqa: BLE001
            if cancel is not None and cancel.cancelled:
                return CallResult(False, None, int((time.perf_counter() - t0) * 1000), error="已取消",
                                  http_method="POST", endpoint=prepared.url, protocol=pkey, cancelled=True)
            return CallResult(False, None, int((time.perf_counter() - t0) * 1000),
                              error=f"{type(e).__name__}: {e}", http_method="POST", endpoint=prepared.url, protocol=pkey)

        if cancel is not None:
            cancel.register(r)
        try:
            latency = int((time.perf_counter() - t0) * 1000)
            if r.status_code >= 400:
                try:
                    body = r.text[:600]
                except Exception:
                    body = ""
                ra = 0.0
                try:
                    ra = float(r.headers.get("Retry-After") or 0)
                except Exception:
                    ra = 0.0
                return CallResult(False, r.status_code, latency, error=_friendly(r.status_code, body),
                                  http_method="POST", endpoint=prepared.url, protocol=pkey, retry_after=ra)

            ctype = (r.headers.get("Content-Type") or "").lower()
            is_stream = stream and ("text/event-stream" in ctype or "application/x-ndjson" in ctype
                                    or "text/plain" in ctype)
            if is_stream:
                st = adapter.new_state()
                try:
                    for raw_line in r.iter_lines(decode_unicode=False):
                        if not first_byte:
                            first_byte = int((time.perf_counter() - t0) * 1000)
                        if cancel is not None and cancel.cancelled:
                            return CallResult(False, r.status_code, latency, error="已取消",
                                              http_method="POST", endpoint=prepared.url, protocol=pkey,
                                              cancelled=True, text=st.text())
                        if not raw_line:
                            continue
                        try:
                            line = raw_line.decode("utf-8", errors="replace")
                        except Exception:
                            continue
                        adapter.feed_line(line, st)
                except Exception as e:  # noqa: BLE001
                    if cancel is not None and cancel.cancelled:
                        return CallResult(False, r.status_code, latency, error="已取消",
                                          http_method="POST", endpoint=prepared.url, protocol=pkey,
                                          cancelled=True, text=st.text())
                    return CallResult(False, r.status_code, latency, error=f"流读取中断: {type(e).__name__}: {e}",
                                      http_method="POST", endpoint=prepared.url, protocol=pkey, text=st.text())
                adapter.finalize(st)
                text = st.text()
                p, c, t = st.usage()
                estimated = False
                if not t and text:
                    p = protocols.estimate_messages_tokens(messages)
                    c = protocols.estimate_tokens(text)
                    t = p + c
                    estimated = True
                if not text and not st.final and not st.any_data:
                    return CallResult(False, r.status_code, latency, error="流式响应为空",
                                      http_method="POST", endpoint=prepared.url, protocol=pkey)
                return CallResult(True, r.status_code, latency, p, c, t, text,
                                  http_method="POST", endpoint=prepared.url, protocol=pkey,
                                  estimated=estimated, first_byte_ms=first_byte)

            data = _read_json(r)
            if data is None:
                return CallResult(False, r.status_code, latency, error="响应不是 JSON",
                                  http_method="POST", endpoint=prepared.url, protocol=pkey)
            text = adapter.extract_text(data)
            p, c, t = adapter.extract_usage(data)
            estimated = False
            if not t and text:
                p = protocols.estimate_messages_tokens(messages)
                c = protocols.estimate_tokens(text)
                t = p + c
                estimated = True
            return CallResult(True, r.status_code, latency, p, c, t, text,
                              http_method="POST", endpoint=prepared.url, protocol=pkey,
                              estimated=estimated)
        finally:
            if cancel is not None:
                cancel.unregister(r)
            try:
                r.close()
            except Exception:
                pass

    res = _do(req)
    # 有的站点不认 stream_options，去掉再试一次
    if (not res.ok and res.status == 400 and stream and "stream_options" in (req.payload or {})
            and not (cancel is not None and cancel.cancelled)):
        payload = dict(req.payload)
        payload.pop("stream_options", None)
        alt = protocols.PreparedRequest(req.url, payload, req.headers)
        res = _do(alt)
    return res


def _friendly(status: int, body: str) -> str:
    low = body.lower()
    if "chat_completions_disabled" in low:
        return "站点停用了 chat/completions，请改用 Responses 接口"
    if "client_not_allowed" in low:
        return "客户端指纹被拒，请换一个 Agent 请求头预设"
    if "image generation is not enabled" in low:
        return "当前分组未开通图像生成"
    if "no access to model" in low or "model_not_found" in low or "does not have access" in low:
        return "当前 Key 没有该模型权限"
    if "insufficient" in low or "quota" in low or "balance" in low:
        return "余额或额度不足"
    if status == 401:
        return "密钥无效或已过期"
    if status == 402:
        return "余额不足"
    if status == 403:
        return "无权限，可能是分组未开通或客户端校验未通过"
    if status == 404:
        return "接口路径不存在，检查 URL 与协议选择"
    if status == 429:
        return "触发限流"
    return f"HTTP {status} {body[:200]}"


# ---------------------------------------------------------------- 连接测试

@dataclass
class TestResult:
    ok: bool
    detail: str
    endpoint: str = ""
    latency_ms: int = 0
    preset_key: str = ""
    protocol: str = ""
    root: str = ""
    stream_ok: bool = False
    fallback_model_field: bool = False


def connection_test(
    base_url: str,
    api_key: str,
    model: str,
    extra_headers: dict[str, str] | None = None,
    timeout: int = 60,
    protocol: str = "auto",
) -> TestResult:
    """按协议顺序逐个试，先非流式握手，再验证流式可用。返回第一个成功的组合。"""
    messages = [{"role": "user", "content": "Reply with exactly: OK"}]
    errors: list[str] = []
    for pkey in protocols.protocol_order(protocol, model, base_url):
        adapter = protocols.get_adapter(pkey)
        for root in protocols.candidate_roots(base_url, pkey):
            for variant in ("", "alt"):
                res = call_once(root, api_key, model, messages, 16, extra_headers,
                                timeout=timeout, stream=False, protocol=pkey, variant=variant)
                if res.status == 401:
                    return TestResult(False, "密钥无效或已过期", res.endpoint, res.latency_ms, protocol=pkey, root=root)
                if not res.ok:
                    errors.append(f"{adapter.label}: {res.error}")
                    if variant == "" and not _worth_retry(res):
                        break
                    continue
                if not (res.text or res.total_tokens):
                    errors.append(f"{adapter.label}: 返回成功但没有内容")
                    continue
                # 验证流式
                stream_res = call_once(root, api_key, model, messages, 16, extra_headers,
                                       timeout=timeout, stream=True, protocol=pkey, variant=variant)
                stream_ok = bool(stream_res.ok and (stream_res.text or stream_res.total_tokens))
                detail = f"连接成功 · {adapter.label} · {res.latency_ms} ms"
                if not stream_ok:
                    detail += "（流式不可用，将自动降级为非流式）"
                    errors.append(f"{adapter.label}: 流式 {stream_res.error}")
                return TestResult(True, detail, res.endpoint, res.latency_ms, protocol=pkey, root=root,
                                  stream_ok=stream_ok, fallback_model_field=(variant == "alt"))
                # noqa: unreachable
    uniq: list[str] = []
    for e in errors:
        if e not in uniq:
            uniq.append(e)
    return TestResult(False, " | ".join(uniq[:5]) or "连接失败")


def _worth_retry(res: CallResult) -> bool:
    """400 有可能是参数名不被支持，值得换一种写法再试。"""
    return res.status in (400, 422)