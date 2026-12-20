# -*- coding: utf-8 -*-
"""Agent 请求头预设。不同中转站只放行特定客户端指纹，这些预设用来满足那层校验。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class HeaderPreset:
    key: str
    label: str
    blurb: str
    headers: dict[str, str] = field(default_factory=dict)


# 说明：User-Agent 的具体版本号按需自己改，这里给的是各家中转站常见的可放行形态。
PRESETS: tuple[HeaderPreset, ...] = (
    HeaderPreset(
        key="auto",
        label="自动匹配（推荐）",
        blurb="根据所选模型的厂商自动挑选请求头，OpenAI 系列走 codex_cli_rs，Claude 走 Anthropic 客户端，Gemini 走 Google 客户端。",
    ),
    HeaderPreset(
        key="none",
        label="不带额外请求头",
        blurb="只发 Authorization 和 Content-Type，适合自建网关或没有客户端限制的服务。",
    ),
    HeaderPreset(
        key="codex",
        label="Codex CLI",
        blurb="User-Agent: codex_cli_rs/0.179.0，originator: codex_cli_rs，附带 Responses 实验标记。",
        headers={
            "User-Agent": "codex_cli_rs/0.179.0 (Windows 11) vscode/1.0.0",
            "originator": "codex_cli_rs",
            "OpenAI-Beta": "responses=experimental",
            "Accept": "text/event-stream",
        },
    ),
    HeaderPreset(
        key="codex_minimal",
        label="Codex CLI（最简指纹）",
        blurb="只靠 User-Agent 里的 codex_cli_rs/版本号 通过校验，其余头全部省略。",
        headers={"User-Agent": "codex_cli_rs/0.179.0"},
    ),
    HeaderPreset(
        key="claude_code",
        label="Claude Code",
        blurb="anthropic 官方 CLI 风格，含 x-app、anthropic-version 与 SDK 标识。",
        headers={
            "User-Agent": "claude-cli/2.0.0 (external, cli)",
            "x-app": "cli",
            "anthropic-version": "2023-06-01",
            "anthropic-dangerous-direct-browser-access": "true",
            "Accept": "application/json",
        },
    ),
    HeaderPreset(
        key="gemini_cli",
        label="Gemini CLI",
        blurb="Google Gemini CLI 风格，含 X-Goog-Api-Client 与客户端标识。",
        headers={
            "User-Agent": "GeminiCLI/0.20.0 (Windows; x86_64)",
            "X-Goog-Api-Client": "gl-python/3.12.10",
            "Accept": "application/json",
        },
    ),
    HeaderPreset(
        key="cursor",
        label="Cursor",
        blurb="Cursor 编辑器风格。",
        headers={
            "User-Agent": "Cursor/1.7.0 (Windows 11; x86_64)",
            "x-cursor-client-version": "1.7.0",
        },
    ),
    HeaderPreset(
        key="cline",
        label="Cline",
        blurb="Cline VS Code 插件风格。",
        headers={
            "User-Agent": "Cline/3.30.0 (Windows 11)",
            "HTTP-Referer": "https://cline.bot",
            "X-Title": "Cline",
        },
    ),
    HeaderPreset(
        key="roo_code",
        label="Roo Code",
        blurb="Roo Code 插件风格。",
        headers={
            "User-Agent": "Roo-Code/3.25.0",
            "X-Title": "Roo Code",
        },
    ),
    HeaderPreset(
        key="aider",
        label="Aider",
        blurb="Aider 命令行编程助手风格。",
        headers={
            "User-Agent": "aider/0.85.0",
            "X-Title": "Aider",
        },
    ),
    HeaderPreset(
        key="openai_sdk",
        label="OpenAI Python SDK",
        blurb="标准 openai-python 客户端指纹，没有客户端白名单的站点最稳。",
        headers={
            "User-Agent": "OpenAI/Python 1.60.0",
            "X-Stainless-Lang": "python",
            "X-Stainless-Package-Version": "1.60.0",
            "Accept": "application/json",
        },
    ),
)

PRESET_BY_KEY = {p.key: p for p in PRESETS}


def auto_preset_for_model(model: str) -> str:
    m = (model or "").lower()
    if "claude" in m or "anthropic" in m or "sonnet" in m or "opus" in m or "haiku" in m:
        return "claude_code"
    if "gemini" in m or "gemma" in m:
        return "gemini_cli"
    if "gpt" in m or "codex" in m or m.startswith("o1") or m.startswith("o3") or m.startswith("o4"):
        return "codex"
    return "openai_sdk"


def resolve_headers(preset_key: str, model: str, extra: dict[str, str] | None = None) -> tuple[str, dict[str, str]]:
    """返回 (实际使用的预设 key, 请求头)。"""
    key = preset_key
    if key == "auto":
        key = auto_preset_for_model(model)
    preset = PRESET_BY_KEY.get(key) or PRESET_BY_KEY["openai_sdk"]
    headers = dict(preset.headers)
    if extra:
        headers.update({k: v for k, v in extra.items() if k and v is not None})
    return key, headers
