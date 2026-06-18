"""Admin dashboard API helpers."""

from __future__ import annotations

from flask import Request, jsonify

from config.store import load_config


def admin_settings() -> dict:
    config = load_config()
    return {
        "ui_host": config.get("ui_host", "127.0.0.1"),
        "ui_port": int(config.get("ui_port", 8765)),
        "admin_token": str(config.get("admin_token", "")).strip(),
    }


def _local_request(request: Request) -> bool:
    address = request.remote_addr or ""
    return address in {"127.0.0.1", "::1", "localhost"} or address.startswith("127.")


def request_token(request: Request) -> str:
    header = request.headers.get("Authorization", "").strip()
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return request.args.get("token", "").strip()


def admin_authorized(request: Request) -> bool:
    token = admin_settings()["admin_token"]
    if token:
        return request_token(request) == token
    return _local_request(request)


def admin_auth_error():
    return jsonify({"ok": False, "error": "Unauthorized"}), 401
