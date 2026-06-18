import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from app_paths import app_dir

ROOT = app_dir()

_lock = threading.Lock()
_tunnel_active = False
_active_tunnel_name: str | None = None


class ItalyRouteError(RuntimeError):
    pass


def route_settings(config: dict) -> dict:
    return config.get("italy_route", {})


def _wireguard_exe() -> Path:
    candidates = [
        Path(r"C:\Program Files\WireGuard\wireguard.exe"),
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "WireGuard" / "wireguard.exe",
    ]
    for path in candidates:
        if path.exists():
            return path
    raise ItalyRouteError(
        "WireGuard is not installed. Install from https://www.wireguard.com/install/ "
        "then run: python scripts/setup_proton.py"
    )


def _resolve_conf_path(config: dict) -> Path:
    route = route_settings(config)
    configured = route.get("wireguard_config", "config/proton-italy.conf")
    path = Path(configured)
    if not path.is_absolute():
        path = ROOT / path
    if not path.exists():
        raise ItalyRouteError(
            f"Proton WireGuard config not found at {path}. "
            "Download an Italy config from account.protonvpn.com and run: python scripts/setup_proton.py"
        )
    return path


def _tunnel_name(config: dict, conf_path: Path) -> str:
    route = route_settings(config)
    if route.get("wireguard_tunnel"):
        return route["wireguard_tunnel"]
    return conf_path.stem


def _run_wireguard(args: list[str]) -> None:
    kwargs = {"capture_output": True, "text": True}
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    result = subprocess.run([str(_wireguard_exe()), *args], **kwargs)
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise ItalyRouteError(detail or f"WireGuard failed: {args}")


def connect_proton_italy(config: dict) -> None:
    global _tunnel_active, _active_tunnel_name
    conf_path = _resolve_conf_path(config)
    tunnel = _tunnel_name(config, conf_path)

    with _lock:
        if _tunnel_active and _active_tunnel_name == tunnel:
            return

        if _tunnel_active and _active_tunnel_name:
            _run_wireguard(["/uninstalltunnelservice", _active_tunnel_name])

        _run_wireguard(["/installtunnelservice", str(conf_path)])
        settle = int(route_settings(config).get("settle_seconds", 3))
        if settle > 0:
            time.sleep(settle)
        _tunnel_active = True
        _active_tunnel_name = tunnel


def disconnect_proton_italy(config: dict | None = None) -> None:
    global _tunnel_active, _active_tunnel_name
    with _lock:
        if not _tunnel_active or not _active_tunnel_name:
            return
        _run_wireguard(["/uninstalltunnelservice", _active_tunnel_name])
        _tunnel_active = False
        _active_tunnel_name = None


def playwright_proxy(config: dict) -> dict | None:
    """Legacy proxy mode (not used with Proton)."""
    route = route_settings(config)
    if route.get("provider", "proton_wireguard") != "proxy":
        return None
    server = (
        route.get("proxy_server", "").strip()
        or os.environ.get("ITALY_PROXY_SERVER", "").strip()
    )
    if not server:
        return None
    proxy = {"server": server}
    username = route.get("proxy_username") or os.environ.get("ITALY_PROXY_USERNAME")
    password = route.get("proxy_password") or os.environ.get("ITALY_PROXY_PASSWORD")
    if username:
        proxy["username"] = username
        proxy["password"] = password or ""
    return proxy


def ensure_italy_route(config: dict) -> None:
    route = route_settings(config)
    provider = route.get("provider", "manual")
    if provider in ("manual", "none", "external"):
        return
    if provider == "proxy":
        if not playwright_proxy(config):
            raise ItalyRouteError("Italian proxy is not configured")
        return
    connect_proton_italy(config)


def is_italy_route_configured(config: dict) -> bool:
    route = route_settings(config)
    provider = route.get("provider", "manual")
    if provider in ("manual", "none", "external"):
        return True
    if provider == "proxy":
        return playwright_proxy(config) is not None
    try:
        _resolve_conf_path(config)
        _wireguard_exe()
        return True
    except ItalyRouteError:
        return False
