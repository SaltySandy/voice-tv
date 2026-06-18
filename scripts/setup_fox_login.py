import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from launcher.fox_world_cup import open_login_setup

if __name__ == "__main__":
    open_login_setup()
