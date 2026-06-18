import subprocess
import sys
import threading
from pathlib import Path

from launcher.window_manager import prepare_new_stream

_lock = threading.Lock()
_current_process: subprocess.Popen | None = None
_current_pid: int | None = None
_current_label: str = ""
_current_url: str = ""


def _edge_paths() -> list[Path]:
    return [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    ]


def _chrome_paths() -> list[Path]:
    local = Path.home() / "AppData" / "Local"
    return [
        local / "Google" / "Chrome" / "Application" / "chrome.exe",
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
        Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    ]


def _first_existing(paths: list[Path]) -> Path | None:
    for path in paths:
        if path.exists():
            return path
    return None


def resolve_browser(preference: str = "auto") -> Path:
    if preference == "edge":
        browser = _first_existing(_edge_paths())
        if browser:
            return browser
        raise FileNotFoundError("Microsoft Edge was not found.")

    if preference == "chrome":
        browser = _first_existing(_chrome_paths())
        if browser:
            return browser
        raise FileNotFoundError("Google Chrome was not found.")

    browser = _first_existing(_edge_paths()) or _first_existing(_chrome_paths())
    if browser:
        return browser
    raise FileNotFoundError("No supported browser found. Install Edge or Chrome.")


def _kill_process_tree(pid: int | None) -> None:
    if pid is None:
        return
    if sys.platform == "win32":
        kwargs = {"check": False, "capture_output": True}
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], **kwargs)
        return
    try:
        import os
        import signal

        os.killpg(os.getpgid(pid), signal.SIGTERM)
    except Exception:
        pass


def close_current() -> None:
    global _current_process, _current_pid, _current_label, _current_url
    with _lock:
        proc = _current_process
        pid = _current_pid
        _current_process = None
        _current_pid = None
        _current_label = ""
        _current_url = ""

    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass

    _kill_process_tree(pid)


def launch_stream(url: str, browser_preference: str = "auto", label: str = "") -> None:
    prepare_new_stream()
    browser = resolve_browser(browser_preference)

    popen_kwargs: dict = {}
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)

    command = [str(browser), f"--app={url}", "--start-fullscreen", "--new-window"]
    process = subprocess.Popen(command, **popen_kwargs)

    display_label = label or url
    with _lock:
        global _current_process, _current_pid, _current_label, _current_url
        _current_process = process
        _current_pid = process.pid
        _current_label = display_label
        _current_url = url

    from launcher.window_state import set_active

    set_active("app", display_label, detail=url, pid=process.pid)


def active_app_window() -> dict | None:
    with _lock:
        proc = _current_process
        pid = _current_pid
        label = _current_label
        url = _current_url
    if proc is None or proc.poll() is not None:
        return None
    return {
        "kind": "app",
        "label": label or url or "App stream",
        "detail": url,
        "pid": pid,
    }
