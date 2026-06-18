"""Tests for voice command log and window state."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from launcher.window_state import clear_active, set_active, snapshot
from voice.command_log import CommandLog


class TestCommandLog(unittest.TestCase):
    def test_record_and_recent(self) -> None:
        log = CommandLog(max_entries=10)
        with patch.object(log, "_append_to_disk"):
            log.clear()
            log.record("cnn", "channel:CNN", "queued", "score=100")
            log.record("volume up", "volume", "executed", "Volume up")
        recent = log.recent(limit=5)
        self.assertEqual(len(recent), 2)
        self.assertEqual(recent[-1]["heard"], "volume up")
        self.assertEqual(recent[-1]["outcome"], "executed")


class TestWindowState(unittest.TestCase):
    def test_snapshot_tracks_active_stream(self) -> None:
        clear_active()
        set_active("app", "CNN", detail="https://example.com", pid=12345)
        windows = snapshot()
        self.assertEqual(len(windows), 1)
        self.assertEqual(windows[0]["label"], "CNN")
        clear_active()
        with patch("launcher.browser.active_app_window", return_value=None):
            with patch("launcher.fox_world_cup.active_fox_window", return_value=None):
                with patch("launcher.rai_stream.active_rai_window", return_value=None):
                    self.assertEqual(snapshot(), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
