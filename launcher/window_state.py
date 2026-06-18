"""Track which stream windows are currently open."""

from __future__ import annotations

import threading
from dataclasses import asdict, dataclass
from datetime import datetime, timezone


@dataclass
class StreamWindow:
    kind: str
    label: str
    detail: str = ""
    pid: int | None = None
    opened_at: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


_lock = threading.Lock()
_active: StreamWindow | None = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def set_active(
    kind: str,
    label: str,
    detail: str = "",
    pid: int | None = None,
) -> None:
    global _active
    with _lock:
        _active = StreamWindow(
            kind=kind,
            label=label,
            detail=detail,
            pid=pid,
            opened_at=_now_iso(),
        )


def clear_active() -> None:
    global _active
    with _lock:
        _active = None


def snapshot() -> list[dict]:
    from launcher.browser import active_app_window
    from launcher.fox_world_cup import active_fox_window
    from launcher.rai_stream import active_rai_window

    windows: list[dict] = []
    live = [
        active_app_window(),
        active_fox_window(),
        active_rai_window(),
    ]
    for item in live:
        if item is not None:
            windows.append(item)

    with _lock:
        tracked = _active.to_dict() if _active is not None else None

    if not windows and tracked is not None:
        tracked = dict(tracked)
        tracked["live"] = False
        return [tracked]

    for item in windows:
        item["live"] = True
        if tracked is not None and tracked.get("label") == item.get("label"):
            item["opened_at"] = tracked.get("opened_at", item.get("opened_at", ""))
    return windows
