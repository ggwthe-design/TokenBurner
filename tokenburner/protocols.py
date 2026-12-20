# -*- coding: utf-8 -*-
"""协议适配层。

把"线格式"（请求体长什么样、响应怎么解析）从 HTTP 传输里拆出来。
新增一家协议只需要再写一个 ProtocolAdapter 子类，不用碰引擎和 UI。

四种协议：
  openai_responses  OpenAI Responses API
  openai_chat       OpenAI Chat Completions
  anthropic         Anthropic Messages
  gemini            Google Gemini generateContent
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Iterable
from urllib.parse import quote


# ---------------------------------------------------------------- 通用工具

_SKIP_HEADERS = {"content-length", "host", "connection", "transfer-encoding"}


def merge_headers(base: dict[str, str], extra: dict[str, str] | None) -> dict[str, str]:
    h = dict(base)
    for k, v in (extra or {}).items():
        if not k or v is None:
            continue
        if k.strip().lower() in _SKIP_HEADERS:
            continue
        h[str(k)] = str(v)
    return h


def estimate_tokens(text: str) -> int:
    """粗略估算 token 数：CJK 约 1.5 字/token，其余约 4 字符/token。"""
    if not text:
        return 0
    cjk = 0
    for ch in text:
        o = ord(ch)
        if 0x4E00 <= o <= 0x9FFF or 0x3000 <= o <= 0x303F or 0xFF00 <= o <= 0xFFEF:
            cjk += 1
    other = max(0, len(text) - cjk)
    return max(1, int(round(cjk / 1.5 + other / 4.0)))


def estimate_messages_tokens(messages: Iterable[dict]) -> int:
    total = 0
    for m in messages or []:
        c = m.get("content")
        if isinstance(c, str):
            total += estimate_tokens(c)
        elif isinstance(c, list):
            for p in c:
                if isinstance(p, dict) and isinstance(p.get("text"), str):
                    total += estimate_tokens(p["text"])
        total += 4
    return total


def _as_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out = []
        for p in content:
            if isinstance(p, str):
                out.append(p)
            elif isinstance(p, dict):
                if isinstance(p.get("text"), str):
                    out.append(p["text"])
                elif p.get("type") == "text" and isinstance(p.get("content"), str):
                    out.append(p["content"])
        return "".join(out)
    return ""


def parse_usage(data: Any) -> tuple[int, int, int]:
    if not isinstance(data, dict):
        return 0, 0, 0
    u = data.get("usage") or {}
    if not isinstance(u, dict):
        u = {}
    p = u.get("input_tokens") or u.get("prompt_tokens") or 0
    c = u.get("output_tokens") or u.get("completion_tokens") or 0
    t = u.get("total_tokens") or 0
    try:
        p, c, t = int(p), int(c), int(t)
    except Exception:
        return 0, 0, 0
    if not t:
        t = p + c
    return p, c, t


# ---------------------------------------------------------------- 请求/流状态

@dataclass
class PreparedRequest:
    url: str
    payload: dict
    headers: dict[str, str]


@dataclass
class StreamState:
    parts: list[str] = field(default_factory=list)
    prompt: int = 0
    completion: int = 0
    total: int = 0
    final: dict = field(default_factory=dict)
    done: bool = False
    any_data: bool = False

    def text(self) -> str:
        return "".join(self.parts)

    def usage(self) -> tuple[int, int, int]:
        p, c, t = self.prompt, self.completion, self.total
        if not t:
            t = p + c
        return p, c, t

    def add_usage(self, p: int, c: int, t: int) -> None:
        if p:
            self.prompt = p
        if c:
            self.completion = c
        if t:
            self.total = t


# ---------------------------------------------------------------- 基类

class ProtocolAdapter:
    key = ""
    label = ""
    supports_stream = True
    model_list_path = "/models"

    # ---- 认证
    def auth_headers(self, api_key: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {(api_key or '').strip()}",
            "Content-Type": "application/json",
        }

    # ---- 请求
    def build(
        self,
        root: str,
        api_key: str,
        model: str,
        messages: list[dict],
        max_tokens: int,
        stream: bool,
        extra_headers: dict[str, str] | None = None,
        variant: str = "",
    ) -> PreparedRequest:
        raise NotImplementedError

    def url_for(self, root: str, model: str, stream: bool) -> str:
        raise NotImplementedError

    # ---- 非流式
    def extract_text(self, data: dict) -> str:
        raise NotImplementedError

    def extract_usage(self, data: dict) -> tuple[int, int, int]:
        return parse_usage(data)

    # ---- 流式
    def new_state(self) -> StreamState:
        return StreamState()

    def feed_line(self, line: str, st: StreamState) -> None:
        raise NotImplementedError

    def finalize(self, st: StreamState) -> None:
        """流结束后补一次兜底。"""
        if st.final and not st.text():
            txt = self.extract_text(st.final)
            if txt:
                st.parts.append(txt)
        if not st.total:
            p, c, t = self.extract_usage(st.final) if st.final else (0, 0, 0)
            st.add_usage(p, c, t)


def _sse_payload(line: str) -> dict | None:
    """从一行 SSE / NDJSON 里取出 JSON 对象。"""
    line = (line or "").strip()
    if not line:
        return None
    if line.startswith("data:"):
        line = line[5:].strip()
    elif line.startswith("event:") or line.startswith(":"):
        return None
    if not line or line == "[DONE]":
        return None
    if not line.startswith("{"):
        return None
    try:
        obj = json.loads(line)
    except Exception:
        return None
    return obj if isinstance(obj, dict) else None


# ---------------------------------------------------------------- OpenAI Responses

class OpenAIResponsesAdapter(ProtocolAdapter):
    key = "openai_responses"
    label = "OpenAI Responses"

    def url_for(self, root: str, model: str, stream: bool) -> str:
        return root.rstrip("/") + "/responses"

    def build(self, root, api_key, model, messages, max_tokens, stream, extra_headers=None, variant=""):
        payload: dict[str, Any] = {
            "model": model,
            "input": messages,
            "max_output_tokens": max(1, int(max_tokens)),
            "store": False,
        }
        if stream:
            payload["stream"] = True
        headers = merge_headers(self.auth_headers(api_key), extra_headers)
        if stream:
            headers.setdefault("Accept", "text/event-stream")
        return PreparedRequest(self.url_for(root, model, stream), payload, headers)

    def extract_text(self, data: dict) -> str:
        if not isinstance(data, dict):
            return ""
        if isinstance(data.get("output_text"), str):
            return data["output_text"]
        out = data.get("output")
        if isinstance(out, list):
            parts = []
            for item in out:
                if not isinstance(item, dict):
                    continue
                for c in item.get("content") or []:
                    if isinstance(c, dict) and c.get("type") in ("output_text", "text") and isinstance(c.get("text"), str):
                        parts.append(c["text"])
            if parts:
                return "".join(parts)
        return ""

    def extract_usage(self, data: dict) -> tuple[int, int, int]:
        if not isinstance(data, dict):
            return 0, 0, 0
        u = data.get("usage") or {}
        if not isinstance(u, dict):
            return 0, 0, 0
        p = int(u.get("input_tokens") or u.get("prompt_tokens") or 0)
        c = int(u.get("output_tokens") or u.get("completion_tokens") or 0)
        t = int(u.get("total_tokens") or (p + c))
        return p, c, t

    def feed_line(self, line: str, st: StreamState) -> None:
        evt = _sse_payload(line)
        if not evt:
            return
        st.any_data = True
        etype = evt.get("type", "")
        if etype == "response.output_text.delta" and isinstance(evt.get("delta"), str):
            st.parts.append(evt["delta"])
        elif etype == "response.output_text.done" and not st.parts and isinstance(evt.get("text"), str):
            st.parts.append(evt["text"])
        elif etype in ("response.completed", "response.failed", "response.incomplete"):
            final = evt.get("response") or evt
            if isinstance(final, dict):
                st.final = final
            st.done = True
        elif etype == "error":
            st.final = evt
            st.done = True


# ---------------------------------------------------------------- OpenAI Chat

_REASONING_PREFIXES = ("o1", "o3", "o4", "gpt-5", "gpt5")


class OpenAIChatAdapter(ProtocolAdapter):
    key = "openai_chat"
    label = "OpenAI Chat"

    @staticmethod
    def _token_field(model: str) -> str:
        m = (model or "").lower()
        if any(m.startswith(p) for p in _REASONING_PREFIXES):
            return "max_completion_tokens"
        return "max_tokens"

    def url_for(self, root: str, model: str, stream: bool) -> str:
        return root.rstrip("/") + "/chat/completions"

    def build(self, root, api_key, model, messages, max_tokens, stream, extra_headers=None, variant=""):
        field = self._token_field(model)
        if variant == "alt":
            field = "max_tokens" if field == "max_completion_tokens" else "max_completion_tokens"
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            field: max(1, int(max_tokens)),
        }
        if stream:
            payload["stream"] = True
            payload["stream_options"] = {"include_usage": True}
        headers = merge_headers(self.auth_headers(api_key), extra_headers)
        if stream:
            headers.setdefault("Accept", "text/event-stream")
        return PreparedRequest(self.url_for(root, model, stream), payload, headers)

    def extract_text(self, data: dict) -> str:
        if not isinstance(data, dict):
            return ""
        choices = data.get("choices")
        if isinstance(choices, list) and choices:
            first = choices[0] or {}
            msg = first.get("message") or {}
            txt = _as_text(msg.get("content"))
            if txt:
                return txt
            txt = _as_text(first.get("text"))
            if txt:
                return txt
        return ""

    def feed_line(self, line: str, st: StreamState) -> None:
        evt = _sse_payload(line)
        if not evt:
            return
        st.any_data = True
        p, c, t = self.extract_usage(evt)
        if p or c or t:
            st.add_usage(p, c, t)
        choices = evt.get("choices")
        if isinstance(choices, list) and choices:
            ch = choices[0] or {}
            delta = ch.get("delta") or {}
            txt = _as_text(delta.get("content"))
            if not txt:
                txt = _as_text(ch.get("text"))
            if txt:
                st.parts.append(txt)
            if ch.get("finish_reason"):
                st.done = True
        if evt.get("error"):
            st.final = evt
            st.done = True


# ---------------------------------------------------------------- Anthropic

class AnthropicAdapter(ProtocolAdapter):
    key = "anthropic"
    label = "Anthropic Messages"
    model_list_path = "/models"

    def auth_headers(self, api_key: str) -> dict[str, str]:
        return {
            "x-api-key": (api_key or "").strip(),
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

    def url_for(self, root: str, model: str, stream: bool) -> str:
        return root.rstrip("/") + "/messages"

    def build(self, root, api_key, model, messages, max_tokens, stream, extra_headers=None, variant=""):
        system_parts: list[str] = []
        conv: list[dict] = []
        for m in messages:
            role = m.get("role")
            content = _as_text(m.get("content"))
            if role == "system":
                if content:
                    system_parts.append(content)
                continue
            if role not in ("user", "assistant"):
                role = "user"
            if conv and conv[-1]["role"] == role:
                conv[-1]["content"] += "\n\n" + content
            else:
                conv.append({"role": role, "content": content})
        if not conv:
            conv = [{"role": "user", "content": ""}]
        payload: dict[str, Any] = {
            "model": model,
            "max_tokens": max(1, int(max_tokens)),
            "messages": conv,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)
        if stream:
            payload["stream"] = True
        headers = merge_headers(self.auth_headers(api_key), extra_headers)
        if stream:
            headers.setdefault("Accept", "text/event-stream")
        return PreparedRequest(self.url_for(root, model, stream), payload, headers)

    def extract_text(self, data: dict) -> str:
        if not isinstance(data, dict):
            return ""
        parts = []
        for c in data.get("content") or []:
            if isinstance(c, dict) and c.get("type") == "text" and isinstance(c.get("text"), str):
                parts.append(c["text"])
        return "".join(parts)

    def extract_usage(self, data: dict) -> tuple[int, int, int]:
        if not isinstance(data, dict):
            return 0, 0, 0
        u = data.get("usage") or {}
        if not isinstance(u, dict):
            return 0, 0, 0
        p = int(u.get("input_tokens") or 0)
        c = int(u.get("output_tokens") or 0)
        extra = int(u.get("cache_read_input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0)
        return p + extra, c, p + extra + c

    def feed_line(self, line: str, st: StreamState) -> None:
        evt = _sse_payload(line)
        if not evt:
            return
        st.any_data = True
        etype = evt.get("type", "")
        if etype == "message_start":
            msg = evt.get("message") or {}
            p, c, t = self.extract_usage(msg)
            st.add_usage(p, c, t)
        elif etype == "content_block_delta":
            delta = evt.get("delta") or {}
            if delta.get("type") == "text_delta" and isinstance(delta.get("text"), str):
                st.parts.append(delta["text"])
        elif etype == "message_delta":
            u = evt.get("usage") or {}
            if isinstance(u, dict):
                c = int(u.get("output_tokens") or 0)
                if c:
                    st.completion = c
                    st.total = st.prompt + c if st.prompt else 0
        elif etype == "message_stop":
            st.done = True
        elif etype == "error":
            st.final = evt
            st.done = True


# ---------------------------------------------------------------- Gemini

class GeminiAdapter(ProtocolAdapter):
    key = "gemini"
    label = "Gemini generateContent"
    model_list_path = "/models"

    def auth_headers(self, api_key: str) -> dict[str, str]:
        return {
            "x-goog-api-key": (api_key or "").strip(),
            "Content-Type": "application/json",
        }

    @staticmethod
    def clean_model(model: str) -> str:
        m = (model or "").strip()
        if m.startswith("models/"):
            m = m[len("models/"):]
        return m

    def url_for(self, root: str, model: str, stream: bool) -> str:
        m = quote(self.clean_model(model), safe="")
        action = "streamGenerateContent?alt=sse" if stream else "generateContent"
        return root.rstrip("/") + f"/models/{m}:{action}"

    def build(self, root, api_key, model, messages, max_tokens, stream, extra_headers=None, variant=""):
        system_parts: list[str] = []
        contents: list[dict] = []
        for m in messages:
            role = m.get("role")
            text = _as_text(m.get("content"))
            if role == "system":
                if text:
                    system_parts.append(text)
                continue
            grole = "model" if role == "assistant" else "user"
            if contents and contents[-1]["role"] == grole:
                contents[-1]["parts"].append({"text": text})
            else:
                contents.append({"role": grole, "parts": [{"text": text}]})
        if not contents:
            contents = [{"role": "user", "parts": [{"text": ""}]}]
        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {"maxOutputTokens": max(1, int(max_tokens))},
        }
        if system_parts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
        headers = merge_headers(self.auth_headers(api_key), extra_headers)
        if stream:
            headers.setdefault("Accept", "text/event-stream")
        return PreparedRequest(self.url_for(root, model, stream), payload, headers)

    @staticmethod
    def _parts_text(data: dict) -> str:
        out = []
        for cand in data.get("candidates") or []:
            if not isinstance(cand, dict):
                continue
            content = cand.get("content") or {}
            for p in content.get("parts") or []:
                if isinstance(p, dict) and isinstance(p.get("text"), str):
                    out.append(p["text"])
        return "".join(out)

    def extract_text(self, data: dict) -> str:
        return self._parts_text(data) if isinstance(data, dict) else ""

    def extract_usage(self, data: dict) -> tuple[int, int, int]:
        if not isinstance(data, dict):
            return 0, 0, 0
        u = data.get("usageMetadata") or {}
        if not isinstance(u, dict):
            return 0, 0, 0
        p = int(u.get("promptTokenCount") or 0)
        c = int(u.get("candidatesTokenCount") or 0)
        t = int(u.get("totalTokenCount") or (p + c))
        return p, c, t

    def feed_line(self, line: str, st: StreamState) -> None:
        evt = _sse_payload(line)
        if not evt:
            return
        st.any_data = True
        txt = self._parts_text(evt)
        if txt:
            st.parts.append(txt)
        p, c, t = self.extract_usage(evt)
        if p or c or t:
            st.add_usage(p, c, t)
        for cand in evt.get("candidates") or []:
            if isinstance(cand, dict) and cand.get("finishReason"):
                st.done = True


# ---------------------------------------------------------------- 注册表

PROTOCOLS: tuple[ProtocolAdapter, ...] = (
    OpenAIResponsesAdapter(),
    OpenAIChatAdapter(),
    AnthropicAdapter(),
    GeminiAdapter(),
)

PROTOCOL_BY_KEY = {p.key: p for p in PROTOCOLS}

PROTOCOL_OPTIONS: tuple[tuple[str, str], ...] = (
    ("auto", "自动识别（推荐）"),
    ("openai_responses", "OpenAI Responses"),
    ("openai_chat", "OpenAI Chat"),
    ("anthropic", "Anthropic Messages"),
    ("gemini", "Gemini generateContent"),
)

PROTOCOL_LABELS = dict(PROTOCOL_OPTIONS)


def get_adapter(key: str) -> ProtocolAdapter:
    return PROTOCOL_BY_KEY.get((key or "").strip()) or OpenAIResponsesAdapter()


def auto_protocol_for_model(model: str, base_url: str = "") -> str:
    m = (model or "").lower()
    b = (base_url or "").lower()
    if "claude" in m or "anthropic" in m or "sonnet" in m or "opus" in m or "haiku" in m:
        return "anthropic"
    if "gemini" in m or "gemma" in m:
        return "gemini"
    if "generativelanguage.googleapis.com" in b:
        return "gemini"
    if "anthropic.com" in b:
        return "anthropic"
    return "openai_responses"


def protocol_order(protocol: str, model: str, base_url: str = "") -> list[str]:
    """返回要尝试的协议顺序。auto 时按模型名猜一个，再留兜底。"""
    key = (protocol or "auto").strip()
    if key != "auto":
        return [key] if key in PROTOCOL_BY_KEY else ["openai_responses"]
    first = auto_protocol_for_model(model, base_url)
    order = [first]
    for k in ("openai_responses", "openai_chat"):
        if k not in order:
            order.append(k)
    if first in ("anthropic", "gemini"):
        for k in ("anthropic", "gemini"):
            if k not in order:
                order.append(k)
    return order


def normalize_base(url: str) -> str:
    u = (url or "").strip().rstrip("/")
    if not u:
        raise ValueError("接口地址为空")
    if not (u.startswith("http://") or u.startswith("https://")):
        u = "https://" + u
    return u


def candidate_roots(base: str, protocol: str) -> list[str]:
    """按协议给出可能的根地址。"""
    b = normalize_base(base)
    roots = [b]
    if protocol == "gemini":
        if not b.endswith("/v1beta"):
            roots.append(b + "/v1beta")
        if not b.endswith("/v1"):
            roots.append(b + "/v1")
    else:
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