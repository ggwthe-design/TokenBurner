# -*- coding: utf-8 -*-
"""配置与持久化。配置写入 %APPDATA%/TokenBurner/config.json。"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Any

APP_NAME = "TokenBurner"
APP_DISPLAY = "TokenBurner 流水器"


def app_data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    d = Path(base) / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


CONFIG_PATH = app_data_dir() / "config.json"
LOG_DIR = app_data_dir()


@dataclass
class Settings:
    base_url: str = "https://api.xingchiapi.com"
    api_key: str = ""
    model: str = ""
    mode: str = "normal"
    concurrency: int = 1
    header_preset: str = "auto"
    persona: str = "human"
    protocol: str = "auto"
    custom_headers: dict[str, str] = field(default_factory=dict)
    total_request_timeout: int = 180
    save_log: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Settings":
        known = set(cls.__dataclass_fields__)
        clean = {k: v for k, v in (data or {}).items() if k in known}
        return cls(**clean)


def load_settings() -> Settings:
    try:
        if CONFIG_PATH.is_file():
            return Settings.from_dict(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    except Exception:
        pass
    return Settings()


def save_settings(s: Settings) -> None:
    CONFIG_PATH.write_text(json.dumps(s.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")