"""
Ashoka-10 Engine (A10) - Centralized Configuration Loader
Loads config/rubric.yaml, config/settings.yaml, config/channels.yaml, and config/youtube_policy.json.
"""

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
_pkg_config = PROJECT_ROOT / "config"
CONFIG_DIR = _pkg_config if _pkg_config.exists() else (Path.cwd() / "config")

load_dotenv(PROJECT_ROOT / ".env")


def _read_yaml(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Required configuration file not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"Configuration file must parse to a mapping: {path}")
    return data


def get_rubric_path() -> Path:
    override = os.getenv("A10_RUBRIC_PATH")
    if override:
        return resolve_path(override)
    return CONFIG_DIR / "rubric.yaml"


@lru_cache(maxsize=1)
def load_rubric() -> Dict[str, Any]:
    rubric = _read_yaml(get_rubric_path())
    dims = rubric.get("dimensions", [])
    total_weight = sum(int(d.get("weight", 0)) for d in dims)
    if total_weight != 100:
        raise ValueError(f"Rubric dimension weights must sum to 100, got {total_weight}")
    return rubric


@lru_cache(maxsize=1)
def load_settings() -> Dict[str, Any]:
    return _read_yaml(CONFIG_DIR / "settings.yaml")


@lru_cache(maxsize=1)
def load_channels() -> Dict[str, Any]:
    return _read_yaml(CONFIG_DIR / "channels.yaml")


@lru_cache(maxsize=1)
def load_youtube_policy() -> Dict[str, Any]:
    path = CONFIG_DIR / "youtube_policy.json"
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def load_user_config() -> Dict[str, Any]:
    """Single user-facing config (config/a10.yaml): channel, niche, style, defaults."""
    path = CONFIG_DIR / "a10.yaml"
    if not path.exists():
        return {}
    return _read_yaml(path)


def clear_config_cache() -> None:
    load_user_config.cache_clear()
    load_rubric.cache_clear()
    load_settings.cache_clear()
    load_channels.cache_clear()
    load_youtube_policy.cache_clear()


def resolve_path(relative_or_abs: str) -> Path:
    p = Path(relative_or_abs)
    return p if p.is_absolute() else (PROJECT_ROOT / p)


def get_db_path() -> Path:
    override = os.getenv("A10_DB_PATH")
    if override:
        return resolve_path(override)
    settings = load_settings()
    return resolve_path(settings["paths"]["db_path"])


def get_archive_dir() -> Path:
    override = os.getenv("A10_ARCHIVE_DIR")
    if override:
        return resolve_path(override)
    settings = load_settings()
    return resolve_path(settings["paths"]["archive_dir"])


def get_cache_dir() -> Path:
    override = os.getenv("A10_CACHE_DIR")
    if override:
        return resolve_path(override)
    settings = load_settings()
    return resolve_path(settings["paths"]["cache_dir"])


def get_default_workspace_id() -> str:
    return (os.getenv("A10_WORKSPACE_ID") or "default").strip() or "default"


def get_default_user_id() -> str:
    return (os.getenv("A10_USER_ID") or "owner").strip() or "owner"
