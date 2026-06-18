from ctypes import POINTER, cast

from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume


def _endpoint():
    speakers = AudioUtilities.GetSpeakers()
    interface = speakers.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(interface, POINTER(IAudioEndpointVolume))


def get_volume_percent() -> int:
    volume = _endpoint()
    scalar = volume.GetMasterVolumeLevelScalar()
    return int(round(scalar * 100))


def set_volume_percent(level: int) -> int:
    level = max(0, min(100, level))
    volume = _endpoint()
    volume.SetMasterVolumeLevelScalar(level / 100.0, None)
    if volume.GetMute():
        volume.SetMute(0, None)
    return level


def adjust_volume(delta: int) -> int:
    current = get_volume_percent()
    return set_volume_percent(current + delta)


def mute() -> None:
    _endpoint().SetMute(1, None)


def unmute() -> None:
    _endpoint().SetMute(0, None)


def is_muted() -> bool:
    return bool(_endpoint().GetMute())


def execute_volume_action(action: str, level: int | None = None, step: int = 10) -> str:
    if action == "up":
        new_level = adjust_volume(step)
        return f"Volume {new_level}%"
    if action == "down":
        new_level = adjust_volume(-step)
        return f"Volume {new_level}%"
    if action == "mute":
        mute()
        return "Muted"
    if action == "unmute":
        unmute()
        new_level = get_volume_percent()
        return f"Unmuted ({new_level}%)"
    if action == "set" and level is not None:
        new_level = set_volume_percent(level)
        return f"Volume {new_level}%"
    raise ValueError(f"Unknown volume action: {action}")
