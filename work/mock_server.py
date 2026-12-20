# -*- coding: utf-8 -*-
"""四协议 mock 服务，用于回归测试。

路径：
  /v1/models                         OpenAI 风格模型列表
  /v1/responses                      非流式 / SSE
  /v1/chat/completions               SSE（默认） / 非流式
  /v1/messages                       Anthropic 非流式 / SSE
  /v1beta/models/{m}:generateContent Gemini 非流式
  /v1beta/models/{m}:streamGenerateContent Gemini SSE
特殊：
  /bad/models     401
  /slow/v1/responses 慢速流，用于测试中断
  /noacl/v1/responses 403 client_not_allowed
"""
from __future__ import annotations

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 18888
LONG_STREAM = 40


def sse(obj) -> bytes:
    return ("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    # -------------------------------------------------------- 工具
    def _json(self, code: int, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _sse_start(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()

    def _chunk(self, obj):
        try:
            self.wfile.write(sse(obj))
            self.wfile.flush()
        except Exception:
            raise

    # -------------------------------------------------------- GET
    def do_GET(self):
        path = self.path.split("?")[0]
        if path.endswith("/models"):
            if path.startswith("/bad/"):
                self._json(401, {"error": {"message": "invalid key"}})
                return
            self._json(200, {"data": [
                {"id": "gpt-5-codex", "owned_by": "openai"},
                {"id": "claude-sonnet-4-5", "owned_by": "anthropic"},
                {"id": "gemini-2.5-pro", "owned_by": "google"},
                {"id": "models/gemini-2.5-flash", "owned_by": "google"},
            ]})
            return
        self._json(404, {"error": "not found"})

    # -------------------------------------------------------- POST
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        try:
            body = json.loads(raw)
        except Exception:
            body = {}
        path = self.path.split("?")[0]

        if path.startswith("/noacl/"):
            self._json(403, {"error": "client_not_allowed"})
            return
        if "/slow/" in path:
            self._slow_responses(body)
            return

        if path.endswith("/responses"):
            self._responses(body)
        elif path.endswith("/chat/completions"):
            self._chat(body)
        elif path.endswith("/messages"):
            self._anthropic(body)
        elif ":streamgeneratecontent" in path.lower():
            self._gemini(body, stream=True)
        elif ":generatecontent" in path.lower():
            self._gemini(body, stream=False)
        else:
            self._json(404, {"error": "not found"})

    # -------------------------------------------------------- Responses
    def _responses(self, body):
        stream = bool(body.get("stream"))
        text = "OK，这是模拟回答。" * 3
        if not stream:
            self._json(200, {
                "id": "resp_1", "object": "response",
                "output": [{"type": "message", "role": "assistant",
                            "content": [{"type": "output_text", "text": text}]}],
                "usage": {"input_tokens": 120, "output_tokens": 45, "total_tokens": 165},
            })
            return
        self._sse_start()
        self._chunk({"type": "response.created", "response": {"id": "resp_1"}})
        for piece in ("OK，", "这是", "模拟回答。"):
            self._chunk({"type": "response.output_text.delta", "delta": piece})
        self._chunk({"type": "response.completed", "response": {
            "id": "resp_1", "status": "completed",
            "output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}],
            "usage": {"input_tokens": 120, "output_tokens": 45, "total_tokens": 165},
        }})

    def _slow_responses(self, body):
        self._sse_start()
        try:
            for i in range(LONG_STREAM):
                self._chunk({"type": "response.output_text.delta", "delta": f"第{i}段。"})
                time.sleep(0.25)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return
        self._chunk({"type": "response.completed", "response": {"usage": {"total_tokens": 999}}})

    # -------------------------------------------------------- Chat
    def _chat(self, body):
        stream = bool(body.get("stream"))
        text = "好的，这里是 Chat 的回答内容。"
        if not stream:
            self._json(200, {
                "id": "chatcmpl-1", "object": "chat.completion",
                "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                             "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 88, "completion_tokens": 21, "total_tokens": 109},
            })
            return
        self._sse_start()
        for piece in ("好的，", "这里是 ", "Chat 的", "回答内容。"):
            self._chunk({"id": "c1", "object": "chat.completion.chunk", "choices": [
                {"index": 0, "delta": {"content": piece}, "finish_reason": None}]})
        if body.get("stream_options", {}).get("include_usage"):
            self._chunk({"id": "c1", "choices": [],
                         "usage": {"prompt_tokens": 88, "completion_tokens": 21, "total_tokens": 109}})
        self._chunk({"id": "c1", "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
        self.wfile.write(b"data: [DONE]\n\n")

    # -------------------------------------------------------- Anthropic
    def _anthropic(self, body):
        if not self.headers.get("x-api-key"):
            self._json(401, {"type": "error", "error": {"message": "missing x-api-key"}})
            return
        if not self.headers.get("anthropic-version"):
            self._json(400, {"type": "error", "error": {"message": "missing anthropic-version"}})
            return
        if "system" in body and not isinstance(body.get("system"), str):
            self._json(400, {"type": "error", "error": {"message": "system 必须是顶层字符串"}})
            return
        for m in body.get("messages") or []:
            if m.get("role") == "system":
                self._json(400, {"type": "error", "error": {"message": "system 不能出现在 messages 里"}})
                return
        stream = bool(body.get("stream"))
        text = "这是 Claude 的模拟回答。"
        if not stream:
            self._json(200, {
                "id": "msg_1", "type": "message", "role": "assistant",
                "content": [{"type": "text", "text": text}],
                "usage": {"input_tokens": 70, "output_tokens": 18,
                          "cache_read_input_tokens": 30},
            })
            return
        self._sse_start()
        self._chunk({"type": "message_start", "message": {
            "id": "msg_1", "usage": {"input_tokens": 70, "output_tokens": 1,
                                     "cache_read_input_tokens": 30}}})
        self._chunk({"type": "content_block_start", "index": 0,
                     "content_block": {"type": "text", "text": ""}})
        for piece in ("这是 ", "Claude ", "的模拟回答。"):
            self._chunk({"type": "content_block_delta", "index": 0,
                         "delta": {"type": "text_delta", "text": piece}})
        self._chunk({"type": "content_block_stop", "index": 0})
        self._chunk({"type": "message_delta", "delta": {"stop_reason": "end_turn"},
                     "usage": {"output_tokens": 18}})
        self._chunk({"type": "message_stop"})

    # -------------------------------------------------------- Gemini
    def _gemini(self, body, stream: bool):
        if not self.headers.get("x-goog-api-key"):
            self._json(401, {"error": {"message": "missing key"}})
            return
        contents = body.get("contents")
        if not isinstance(contents, list) or not contents:
            self._json(400, {"error": {"message": "contents 必填"}})
            return
        text = "这是 Gemini 的模拟回答。"
        usage = {"promptTokenCount": 55, "candidatesTokenCount": 16, "totalTokenCount": 71}
        if not stream:
            self._json(200, {
                "candidates": [{"content": {"role": "model", "parts": [{"text": text}]},
                                "finishReason": "STOP"}],
                "usageMetadata": usage,
            })
            return
        self._sse_start()
        for piece in ("这是 ", "Gemini ", "的模拟回答。"):
            self._chunk({"candidates": [{"content": {"role": "model", "parts": [{"text": piece}]}}]})
        self._chunk({"candidates": [{"content": {"role": "model", "parts": [{"text": ""}]},
                                     "finishReason": "STOP"}], "usageMetadata": usage})


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    srv.daemon_threads = True
    print(f"mock listening on {PORT}", flush=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()