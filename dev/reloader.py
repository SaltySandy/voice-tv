"""Development reloader: restart the app when Python source files change."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

WATCH_DIRS = ("voice", "launcher", "ui", "config", "dev")
WATCH_FILES = ("main.py",)
IGNORE_DIR_NAMES = {
    ".venv",
    "__pycache__",
    ".git",
    "models",
    "browser-profile",
    "browser-profile-rai",
    "scripts",
}
POLL_SECONDS = 1.0
DEBOUNCE_SECONDS = 0.4
STOP_TIMEOUT_SECONDS = 8


def _iter_source_files() -> list[Path]:
    files: list[Path] = []
    for name in WATCH_FILES:
        path = ROOT / name
        if path.is_file():
            files.append(path)
    for directory in WATCH_DIRS:
        root = ROOT / directory
        if not root.is_dir():
            continue
        for path in root.rglob("*.py"):
            if any(part in IGNORE_DIR_NAMES for part in path.parts):
                continue
            files.append(path)
    return sorted(set(files))


def _snapshot_mtimes(files: list[Path]) -> dict[str, float]:
    snapshot: dict[str, float] = {}
    for path in files:
        try:
            snapshot[str(path)] = path.stat().st_mtime
        except FileNotFoundError:
            continue
    return snapshot


def _changed_paths(baseline: dict[str, float], current: dict[str, float]) -> list[str]:
    changed: list[str] = []
    for path, mtime in current.items():
        if baseline.get(path) != mtime:
            changed.append(path)
    for path in baseline:
        if path not in current:
            changed.append(path)
    return sorted(set(changed))


def _stop_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=STOP_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def _start_process() -> subprocess.Popen[bytes]:
    print("Starting stream-voice-launcher...", flush=True)
    return subprocess.Popen(
        [sys.executable, str(ROOT / "main.py")],
        cwd=ROOT,
    )


def run_with_reload() -> int:
    files = _iter_source_files()
    if not files:
        print("No Python files found to watch.", file=sys.stderr)
        return 1

    print(f"Dev reload watching {len(files)} Python files under {ROOT}", flush=True)
    print("Press Ctrl+C to stop.", flush=True)

    child: subprocess.Popen[bytes] | None = None
    baseline = _snapshot_mtimes(files)

    try:
        while True:
            if child is None or child.poll() is not None:
                if child is not None and child.returncode not in (0, None):
                    print(f"Process exited with code {child.returncode}, restarting...", flush=True)
                child = _start_process()
                baseline = _snapshot_mtimes(files)

            time.sleep(POLL_SECONDS)

            files = _iter_source_files()
            current = _snapshot_mtimes(files)
            if current == baseline:
                continue

            time.sleep(DEBOUNCE_SECONDS)
            files = _iter_source_files()
            current = _snapshot_mtimes(files)
            if current == baseline:
                continue

            changed = _changed_paths(baseline, current)
            print("Code change detected:", flush=True)
            for path in changed[:8]:
                print(f"  {path}", flush=True)
            if len(changed) > 8:
                print(f"  ... and {len(changed) - 8} more", flush=True)

            if child is not None:
                print("Restarting...", flush=True)
                _stop_process(child)
                child = None
            baseline = current
    except KeyboardInterrupt:
        print("\nStopping dev reload...", flush=True)
        if child is not None:
            _stop_process(child)
        return 0


if __name__ == "__main__":
    raise SystemExit(run_with_reload())
