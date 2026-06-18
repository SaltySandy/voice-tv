"""Shared helpers for interruptible browser sessions."""

import threading


class LaunchCancelled(RuntimeError):
    """Raised when a new stream action supersedes the current browser launch."""


class CancellableSession:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._close_requested = threading.Event()

    def begin_launch(self) -> None:
        self._close_requested.clear()

    def check_cancelled(self) -> None:
        if self._close_requested.is_set():
            raise LaunchCancelled("stream launch cancelled")

    def request_close(self) -> None:
        self._close_requested.set()

    def close_requested(self) -> bool:
        return self._close_requested.is_set()

    def lock(self) -> threading.RLock:
        return self._lock

    def reset_close_flag(self) -> None:
        self._close_requested.clear()
