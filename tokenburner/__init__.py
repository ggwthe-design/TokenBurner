# -*- coding: utf-8 -*-
"""TokenBurner 包入口。"""
from .config import Settings, load_settings, save_settings, CONFIG_PATH  # noqa: F401
from .modes import MODES, MODE_BY_KEY, PERSONAS  # noqa: F401
from .headers_presets import PRESETS, PRESET_BY_KEY  # noqa: F401

__version__ = "1.1.0"
