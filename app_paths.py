"""Resolve bundle and writable paths for dev runs and PyInstaller builds."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def bundle_dir() -> Path:
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent


def app_dir() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def ensure_app_dirs() -> None:
    for name in ("models", "browser-profile", "browser-profile-rai", "config", "logs"):
        (app_dir() / name).mkdir(parents=True, exist_ok=True)


def resource_path(*parts: str) -> Path:
    return bundle_dir().joinpath(*parts)


def user_path(*parts: str) -> Path:
    return app_dir().joinpath(*parts)


def configure_runtime_environment() -> None:
    ensure_app_dirs()
    if is_frozen():
        os.chdir(app_dir())
