# -*- coding: utf-8 -*-
"""运行模式与消耗策略定义。"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModeSpec:
    key: str
    label: str
    blurb: str
    base_interval: float          # 每个 worker 两次请求之间的基础间隔（秒）
    default_max_tokens: int
    danger: bool = False


MODES: tuple[ModeSpec, ...] = (
    ModeSpec(
        key="slow",
        label="慢速消耗",
        blurb="每个并发约 6 秒一次，输出上限 256 token，平缓消耗。",
        base_interval=6.0,
        default_max_tokens=256,
    ),
    ModeSpec(
        key="normal",
        label="一般模式",
        blurb="每个并发约 1.5 秒一次，输出上限 1024 token，常规速度。",
        base_interval=1.5,
        default_max_tokens=1024,
    ),
    ModeSpec(
        key="turbo",
        label="飞速模式",
        blurb="每个并发约 0.15 秒一次，输出上限 8192 token，余额掉得非常快。",
        base_interval=0.15,
        default_max_tokens=8192,
        danger=True,
    ),
)

MODE_BY_KEY = {m.key: m for m in MODES}


# 并发越高，单 worker 的间隔略微拉长，避免瞬间把本地连接打爆
def effective_interval(spec: ModeSpec, concurrency: int) -> float:
    c = max(1, int(concurrency))
    # 1 并发时取基础值；并发越大，单 worker 间隔按 0.55 * log2(c) 放大，封顶 4 倍
    factor = 1.0 + 0.55 * (c.bit_length() - 1)
    return spec.base_interval * min(factor, 4.0)


PERSONAS: tuple[tuple[str, str], ...] = (
    ("human", "拟人模式 · 模拟真人写代码、问方案、改 bug"),
    ("machine", "机器模式 · 大量重复结构化任务、批量翻译、生成数据"),
)

PERSONA_BY_KEY = dict(PERSONAS)
