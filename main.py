import sys
import threading

from PIL import Image, ImageDraw
import pystray

from app_paths import configure_runtime_environment
from config.store import load_config
from launcher.fox_world_cup import open_login_setup
from launcher.italy_route import disconnect_proton_italy
from launcher.rai_stream import open_rai_login_setup
from launcher.window_manager import prepare_new_stream
from ui.server import open_config_page, start_ui_server
from voice.listener import VoiceListener, VoiceStatus


def create_icon() -> Image.Image:
    image = Image.new("RGB", (64, 64), color=(37, 99, 235))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((10, 18, 54, 46), radius=6, fill=(255, 255, 255))
    draw.polygon([(22, 48), (32, 36), (42, 48)], fill=(255, 255, 255))
    return image


def main() -> None:
    configure_runtime_environment()
    status = VoiceStatus()
    listener = VoiceListener(status)
    start_ui_server(status, listener)

    def on_configure(icon, item):
        open_config_page()

    def on_admin(icon, item):
        from ui.server import open_admin_page

        open_admin_page()

    def on_start(icon, item):
        listener.start()

    def on_stop(icon, item):
        listener.stop()

    def on_fox_login(icon, item):
        threading.Thread(target=open_login_setup, daemon=True).start()

    def on_rai_login(icon, item):
        threading.Thread(target=open_rai_login_setup, daemon=True).start()

    def on_quit(icon, item):
        listener.stop()
        prepare_new_stream()
        disconnect_proton_italy(load_config())
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("Configure channels", on_configure, default=True),
        pystray.MenuItem("Admin dashboard", on_admin),
        pystray.MenuItem("Set up Fox login", on_fox_login),
        pystray.MenuItem("Set up Rai Play login", on_rai_login),
        pystray.MenuItem("Start listening", on_start),
        pystray.MenuItem("Stop listening", on_stop),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", on_quit),
    )

    icon = pystray.Icon(
        "stream-voice-launcher",
        create_icon(),
        "Stream Voice Launcher",
        menu,
    )

    def refresh_tooltip():
        while icon.visible:
            snapshot = status.snapshot()
            config = load_config()
            wake_word = config.get("wake_word_model", "hey_jarvis")
            if snapshot["listening"]:
                text = f"Listening for {wake_word}"
                if snapshot["last_match"]:
                    text += f" | Last: {snapshot['last_match']}"
            elif snapshot["last_error"]:
                text = snapshot["last_error"]
            else:
                text = "Stream Voice Launcher (stopped)"
            icon.title = text
            threading.Event().wait(1.5)

    threading.Thread(target=refresh_tooltip, daemon=True).start()
    listener.start()
    icon.run()


if __name__ == "__main__":
    if "--reload" in sys.argv or "--dev" in sys.argv:
        from dev.reloader import run_with_reload

        raise SystemExit(run_with_reload())
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
