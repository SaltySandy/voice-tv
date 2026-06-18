"""Build a Windows executable with PyInstaller."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT / "dist" / "StreamVoiceLauncher"
SPEC_PATH = ROOT / "StreamVoiceLauncher.spec"


def run(command: list[str]) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=ROOT, check=True)


def ensure_vosk_model() -> None:
    model_dir = ROOT / "models" / "vosk-model-small-en-us-0.15"
    if model_dir.is_dir():
        print(f"Using bundled Vosk model at {model_dir}", flush=True)
        return
    print("Vosk model not found; downloading before build...", flush=True)
    run([sys.executable, str(ROOT / "scripts" / "download_vosk_model.py")])


def ensure_pyinstaller() -> None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        run([sys.executable, "-m", "pip", "install", "pyinstaller"])


def copy_runtime_files() -> None:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    readme = ROOT / "README.md"
    if readme.exists():
        shutil.copy2(readme, DIST_DIR / "README.txt")

    launcher_bat = DIST_DIR / "Start Stream Voice Launcher.bat"
    launcher_bat.write_text(
        "@echo off\r\n"
        "cd /d \"%~dp0\"\r\n"
        "start \"\" \"StreamVoiceLauncher.exe\"\r\n",
        encoding="utf-8",
    )

    notes = DIST_DIR / "SETUP.txt"
    notes.write_text(
        "\r\n".join(
            [
                "Stream Voice Launcher",
                "=====================",
                "",
                "1. Run StreamVoiceLauncher.exe (or the Start batch file).",
                "2. A tray icon appears; double-click Configure channels to edit settings.",
                "3. config.json is created next to the exe on first run.",
                "4. Logs are written to logs\\voice-pipeline.log",
                "",
                "Requirements:",
                "- Microphone access",
                "- Microsoft Edge or Google Chrome installed",
                "- For RAI channels: Italy VPN route configured in config.json",
                "",
                "First launch may download wake-word models (~few MB).",
            ]
        ),
        encoding="utf-8",
    )


def main() -> int:
    ensure_pyinstaller()
    ensure_vosk_model()
    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", str(SPEC_PATH)])
    copy_runtime_files()
    print(f"\nBuild complete: {DIST_DIR}", flush=True)
    print(f"Run: {DIST_DIR / 'StreamVoiceLauncher.exe'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
