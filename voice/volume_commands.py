import re
from dataclasses import dataclass

from rapidfuzz import fuzz

DEFAULT_VOLUME_PHRASES = {
    "up": ["volume up", "turn up", "louder", "increase volume", "raise volume"],
    "down": ["volume down", "turn down", "quieter", "lower volume", "decrease volume", "soften"],
    "mute": ["mute", "silence", "turn off sound"],
    "unmute": ["unmute", "turn on sound", "sound on"],
}


@dataclass
class VolumeCommand:
    action: str
    level: int | None
    label: str


def _best_phrase_score(heard: str, phrase: str) -> float:
    return max(fuzz.partial_ratio(heard, phrase), fuzz.token_set_ratio(heard, phrase))


def match_volume_command(text: str, config: dict | None = None) -> VolumeCommand | None:
    heard = text.strip().lower()
    if not heard:
        return None

    config = config or {}
    threshold = int(config.get("volume_match_threshold", 75))
    phrases = config.get("volume_commands", DEFAULT_VOLUME_PHRASES)

    level_match = re.search(r"(?:set )?volume(?: to)? (\d{1,3})(?:\s*percent)?", heard)
    if level_match:
        level = int(level_match.group(1))
        if 0 <= level <= 100:
            return VolumeCommand("set", level, f"Volume {level}%")

    if heard in phrases.get("unmute", []) or any(
        phrase in heard for phrase in ("unmute", "turn on sound", "sound on")
    ):
        return VolumeCommand("unmute", None, "Unmute")

    if heard in phrases.get("mute", []) or heard == "mute" or heard.startswith("mute "):
        return VolumeCommand("mute", None, "Mute")

    best_action = None
    best_score = 0.0
    best_label = ""

    for action, action_phrases in phrases.items():
        for phrase in action_phrases:
            score = _best_phrase_score(heard, phrase)
            if score > best_score:
                best_score = score
                best_action = action
                best_label = phrase.title()

    if best_action is None or best_score < threshold:
        return None

    if len(heard) < 6 and "volume" not in heard and heard not in {"mute", "unmute"}:
        return None

    if best_action == "up":
        return VolumeCommand("up", None, "Volume up")
    if best_action == "down":
        return VolumeCommand("down", None, "Volume down")
    if best_action == "mute":
        return VolumeCommand("mute", None, "Mute")
    if best_action == "unmute":
        return VolumeCommand("unmute", None, "Unmute")

    return None
