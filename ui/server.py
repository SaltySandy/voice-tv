import threading
import webbrowser

from flask import Flask, jsonify, render_template, request

from app_paths import resource_path
from config.store import load_config, reset_config, save_config
from launcher.browser import launch_stream
from launcher.stream_executor import run_stream_action
from launcher.window_manager import prepare_new_stream
from launcher.window_state import snapshot as window_snapshot
from ui.admin_auth import admin_auth_error, admin_authorized
from voice.command_log import command_log
from voice.listener import VoiceStatus


def _ui_bind() -> tuple[str, int]:
    config = load_config()
    host = str(config.get("ui_host", "127.0.0.1"))
    port = int(config.get("ui_port", 8765))
    return host, port


def create_app(status: VoiceStatus, voice_listener) -> Flask:
    app = Flask(__name__, template_folder=str(resource_path("ui", "templates")))
    app.config["status"] = status
    app.config["voice_listener"] = voice_listener

    def require_admin():
        if not admin_authorized(request):
            return admin_auth_error()
        return None

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/admin")
    def admin_page():
        denied = require_admin()
        if denied:
            return denied
        return render_template("admin.html")

    @app.get("/api/config")
    def get_config():
        return jsonify(load_config())

    @app.put("/api/config")
    def update_config():
        payload = request.get_json(force=True)
        save_config(payload)
        return jsonify({"ok": True})

    @app.post("/api/config/reset")
    def reset():
        config = reset_config()
        return jsonify(config)

    @app.get("/api/status")
    def get_status():
        return jsonify(app.config["status"].snapshot())

    @app.post("/api/channels/<int:index>/test")
    def test_channel(index: int):
        config = load_config()
        channels = config.get("channels", [])
        if index < 0 or index >= len(channels):
            return jsonify({"ok": False, "error": "Channel not found"}), 404
        channel = channels[index]
        launch_stream(channel["url"], config.get("browser", "auto"), label=channel["name"])
        return jsonify({"ok": True, "channel": channel["name"]})

    @app.post("/api/listening/start")
    def start_listening():
        app.config["voice_listener"].start()
        return jsonify({"ok": True})

    @app.post("/api/listening/stop")
    def stop_listening():
        app.config["voice_listener"].stop()
        return jsonify({"ok": True})

    @app.get("/api/admin/overview")
    def admin_overview():
        denied = require_admin()
        if denied:
            return denied
        config = load_config()
        limit = int(config.get("admin_command_preview", 100))
        return jsonify(
            {
                "status": app.config["status"].snapshot(),
                "windows": window_snapshot(),
                "commands": command_log(
                    int(config.get("command_log_max_entries", 500))
                ).recent(limit),
                "settings": {
                    "ui_host": config.get("ui_host", "127.0.0.1"),
                    "ui_port": int(config.get("ui_port", 8765)),
                    "auth_required": bool(str(config.get("admin_token", "")).strip()),
                },
            }
        )

    @app.get("/api/admin/commands")
    def admin_commands():
        denied = require_admin()
        if denied:
            return denied
        config = load_config()
        limit = int(request.args.get("limit", config.get("admin_command_preview", 100)))
        return jsonify(
            {
                "commands": command_log(
                    int(config.get("command_log_max_entries", 500))
                ).recent(limit),
            }
        )

    @app.post("/api/admin/commands/clear")
    def admin_clear_commands():
        denied = require_admin()
        if denied:
            return denied
        command_log().clear()
        return jsonify({"ok": True})

    @app.post("/api/admin/streams/close")
    def admin_close_streams():
        denied = require_admin()
        if denied:
            return denied

        def close_action() -> str:
            prepare_new_stream()
            return "closed"

        run_stream_action("admin:close", close_action, timeout=60)
        return jsonify({"ok": True})

    @app.post("/api/admin/listening/start")
    def admin_start_listening():
        denied = require_admin()
        if denied:
            return denied
        app.config["voice_listener"].start()
        return jsonify({"ok": True})

    @app.post("/api/admin/listening/stop")
    def admin_stop_listening():
        denied = require_admin()
        if denied:
            return denied
        app.config["voice_listener"].stop()
        return jsonify({"ok": True})

    return app


def start_ui_server(status: VoiceStatus, voice_listener) -> threading.Thread:
    app = create_app(status, voice_listener)
    host, port = _ui_bind()

    def run():
        app.run(host=host, port=port, debug=False, use_reloader=False)

    thread = threading.Thread(target=run, name="ui-server", daemon=True)
    thread.start()
    return thread


def open_config_page() -> None:
    host, port = _ui_bind()
    webbrowser.open(f"http://{host if host != '0.0.0.0' else '127.0.0.1'}:{port}/")


def open_admin_page() -> None:
    host, port = _ui_bind()
    webbrowser.open(f"http://{host if host != '0.0.0.0' else '127.0.0.1'}:{port}/admin")
