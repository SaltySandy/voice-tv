"""Persistent in-memory and on-disk log of voice commands and outcomes."""

from __future__ import annotations

import json
import threading
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from app_paths import user_path

HISTORY_PATH = user_path("logs", "command-history.jsonl")
DEFAULT_MAX_ENTRIES = 500


@dataclass
class CommandEntry:
    timestamp: str
    heard: str
    action: str
    outcome: str
    detail: str = ""

    @classmethod
    def create(
        cls,
        heard: str,
        action: str,
        outcome: str,
        detail: str = "",
    ) -> CommandEntry:
        return cls(
            timestamp=datetime.now(timezone.utc).isoformat(),
            heard=heard,
            action=action,
            outcome=outcome,
            detail=detail,
        )


class CommandLog:
    def __init__(self, max_entries: int = DEFAULT_MAX_ENTRIES) -> None:
        self._max_entries = max(50, max_entries)
        self._entries: deque[CommandEntry] = deque(maxlen=self._max_entries)
        self._lock = threading.Lock()
        self._load_recent()

    def _load_recent(self) -> None:
        if not HISTORY_PATH.exists():
            return
        try:
            lines = HISTORY_PATH.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return
        for line in lines[-self._max_entries :]:
            line = line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
                self._entries.append(CommandEntry(**payload))
            except (json.JSONDecodeError, TypeError):
                continue

    def record(
        self,
        heard: str,
        action: str,
        outcome: str,
        detail: str = "",
    ) -> CommandEntry:
        entry = CommandEntry.create(heard, action, outcome, detail)
        with self._lock:
            self._entries.append(entry)
            self._append_to_disk(entry)
        return entry

    def _append_to_disk(self, entry: CommandEntry) -> None:
        HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
        with HISTORY_PATH.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(asdict(entry), ensure_ascii=False) + "\n")

    def recent(self, limit: int = 100) -> list[dict]:
        with self._lock:
            items = list(self._entries)
        if limit <= 0:
            return [asdict(item) for item in items]
        return [asdict(item) for item in items[-limit:]]

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
        if HISTORY_PATH.exists():
            HISTORY_PATH.unlink(missing_ok=True)


_log: CommandLog | None = None


def command_log(max_entries: int | None = None) -> CommandLog:
    global _log
    if _log is None:
        _log = CommandLog(max_entries or DEFAULT_MAX_ENTRIES)
    return _log
