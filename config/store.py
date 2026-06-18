import json
import shutil
from copy import deepcopy
from pathlib import Path

from app_paths import app_dir, resource_path, user_path

CONFIG_PATH = user_path("config.json")
DEFAULTS_PATH = resource_path("config", "defaults.json")
LEGACY_CONFIG_PATH = app_dir() / "config.json"


def _load_defaults() -> dict:
    with DEFAULTS_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def _migrate_legacy_config() -> None:
    if CONFIG_PATH.exists() or not LEGACY_CONFIG_PATH.exists():
        return
    shutil.copy2(LEGACY_CONFIG_PATH, CONFIG_PATH)


def load_config() -> dict:
    _migrate_legacy_config()
    if not CONFIG_PATH.exists():
        save_config(_load_defaults())
        return deepcopy(_load_defaults())

    with CONFIG_PATH.open(encoding="utf-8") as handle:
        config = json.load(handle)

    defaults = _load_defaults()
    merged = {**defaults, **config}
    merged["channels"] = config.get("channels", defaults["channels"])
    return merged


def save_config(config: dict) -> None:
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CONFIG_PATH.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2)


def reset_config() -> dict:
    defaults = _load_defaults()
    save_config(defaults)
    return deepcopy(defaults)
