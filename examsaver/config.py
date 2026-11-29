from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

APP_NAME = "Examsaver"
APP_VERSION = "3.0.0"

FROZEN = bool(getattr(sys, "frozen", False))
ROOT = (
    Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    if FROZEN
    else Path(__file__).resolve().parent.parent
)


def _default_data_dir() -> Path:
    override = os.environ.get("EXAMSAVER_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    if not FROZEN:
        return (ROOT / "data").resolve()
    home = Path.home()
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
        return (base / APP_NAME).resolve()
    if sys.platform == "darwin":
        return (home / "Library" / "Application Support" / APP_NAME).resolve()
    base = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
    return (base / "examsaver").resolve()


DATA_DIR = _default_data_dir()
ASSETS_DIR = DATA_DIR / "assets"
UPLOADS_DIR = DATA_DIR / "uploads"
DB_PATH = DATA_DIR / "examsaver.sqlite3"
WEB_DIST = ROOT / "web" / "dist"

DEFAULT_SETTINGS: dict[str, Any] = {
    "llm_base_url": "https://api.deepseek.com/v1",
    "llm_model": "deepseek-chat",
    "llm_api_key": "",
    "vision_base_url": "",
    "vision_model": "",
    "vision_api_key": "",
    "images_enabled": True,
    "image_count": 4,
    "wikimedia_enabled": True,
    "openverse_enabled": True,
    "pexels_api_key": "",
    "unsplash_access_key": "",
    "pixabay_api_key": "",
    "request_timeout": 60,
    "context_chars": 48000,
    "server_port": 5000,
    "web_search_enabled": False,
    "searxng_url": "",
    "mock_llm": False,
}

SECRET_SETTING_KEYS = {
    "llm_api_key",
    "vision_api_key",
    "pexels_api_key",
    "unsplash_access_key",
    "pixabay_api_key",
}

BOOLEAN_SETTING_KEYS = {
    "images_enabled",
    "web_search_enabled",
    "wikimedia_enabled",
    "openverse_enabled",
    "mock_llm",
}

INTEGER_SETTING_KEYS = {"image_count", "request_timeout", "context_chars", "server_port"}


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


def encode_setting(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def decode_setting(raw: str, default: Any) -> Any:
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return default
    if isinstance(default, bool) and not isinstance(value, bool):
        return default
    if isinstance(default, int) and not isinstance(value, bool) and not isinstance(value, int):
        return default
    return value


def normalize_setting(key: str, value: Any) -> Any:
    if key in BOOLEAN_SETTING_KEYS:
        return bool(value)
    if key in INTEGER_SETTING_KEYS:
        try:
            number = int(value)
        except (TypeError, ValueError):
            return DEFAULT_SETTINGS.get(key)
        if key == "image_count":
            return max(1, min(6, number))
        if key == "request_timeout":
            return max(10, min(600, number))
        if key == "context_chars":
            return max(4000, min(200000, number))
        if key == "server_port":
            return max(1024, min(65535, number))
        return number
    if isinstance(value, str):
        return value.strip()
    return value
