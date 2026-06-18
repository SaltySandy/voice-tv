"""Run the app with auto-restart on code changes."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dev.reloader import run_with_reload

if __name__ == "__main__":
    raise SystemExit(run_with_reload())
