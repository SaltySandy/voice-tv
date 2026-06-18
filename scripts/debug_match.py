import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.store import load_config
from voice.matcher import find_closest_channel, match_channel, _score_channel_phrase, _channel_phrase_entries

config = load_config()
channels = config["channels"]
heard = "right"

lines = [f"=== scores for {heard!r} ==="]
scores = []
for ch in channels:
    for phrase, exact_only in _channel_phrase_entries(ch):
        s = _score_channel_phrase(heard, phrase, exact_only)
        scores.append((s, ch["name"], phrase))
for s, name, phrase in sorted(scores, reverse=True)[:12]:
    lines.append(f"{s:5.1f}  {name:15}  via {phrase!r}")

r = match_channel(heard, channels, threshold=70, closest_threshold=60)
lines.append(f"match_channel: {r}")
Path(__file__).parent.parent.joinpath("match-debug.txt").write_text("\n".join(lines), encoding="utf-8")
