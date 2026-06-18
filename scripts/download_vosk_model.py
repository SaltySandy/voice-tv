import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from voice.vosk_model import ensure_vosk_model

if __name__ == "__main__":
    path = ensure_vosk_model(ROOT)
    print(f"Vosk model ready at: {path}")
