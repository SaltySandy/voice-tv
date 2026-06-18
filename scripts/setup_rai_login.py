import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from launcher.rai_stream import open_rai_login_setup

if __name__ == "__main__":
    open_rai_login_setup()
