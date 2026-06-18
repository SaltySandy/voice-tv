"""Tests for switching channels without deadlocking browser close."""

import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from launcher import fox_world_cup, rai_stream, stream_executor
from launcher.browser_session import LaunchCancelled


class TestCloseWhileLaunching(unittest.TestCase):
    def test_fox_close_while_team_match_running(self) -> None:
        gate = threading.Event()
        release = threading.Event()

        def slow_goto(*args, **kwargs):
            gate.set()
            release.wait(timeout=5)
            raise LaunchCancelled("stream launch cancelled")

        context = MagicMock()
        page = MagicMock()

        with patch.object(fox_world_cup, "_ensure_context", return_value=context):
            with patch.object(fox_world_cup, "_active_page", return_value=page):
                with patch.object(page, "goto", side_effect=slow_goto):
                    with patch("launcher.fox_world_cup.prepare_new_stream"):
                        worker = threading.Thread(
                            target=lambda: fox_world_cup.open_team_match({}, "England"),
                            daemon=True,
                        )
                        worker.start()
                        self.assertTrue(gate.wait(timeout=2), "launch never reached navigation")

                        close_done = threading.Event()

                        def close_worker() -> None:
                            fox_world_cup.close_browser()
                            close_done.set()

                        threading.Thread(target=close_worker, daemon=True).start()
                        self.assertTrue(
                            close_done.wait(timeout=2),
                            "close_browser blocked while team match was running",
                        )
                        release.set()
                        worker.join(timeout=2)

    def test_rai_close_while_navigation_running(self) -> None:
        gate = threading.Event()
        release = threading.Event()

        def slow_goto(*args, **kwargs):
            gate.set()
            release.wait(timeout=5)
            raise LaunchCancelled("stream launch cancelled")

        context = MagicMock()
        page = MagicMock()

        with patch.object(rai_stream, "_ensure_context", return_value=context):
            with patch.object(rai_stream, "_active_page", return_value=page):
                with patch.object(page, "goto", side_effect=slow_goto):
                    with patch.object(rai_stream, "_start_playback"):
                        with patch("launcher.rai_stream.prepare_new_stream"):
                            with patch("launcher.rai_stream.ensure_italy_route"):
                                worker = threading.Thread(
                                    target=lambda: rai_stream.open_rai_channel(
                                        {},
                                        {"name": "RAI News", "url": "https://example.com"},
                                    ),
                                    daemon=True,
                                )
                                worker.start()
                                self.assertTrue(gate.wait(timeout=2))

                                close_done = threading.Event()

                                def close_worker() -> None:
                                    rai_stream.close_rai_browser()
                                    close_done.set()

                                threading.Thread(target=close_worker, daemon=True).start()
                                self.assertTrue(close_done.wait(timeout=2))
                                release.set()
                                worker.join(timeout=2)


class TestStreamExecutorSwitchAfterCloseFix(unittest.TestCase):
    def setUp(self) -> None:
        stream_executor.reset_for_tests()

    def test_submit_from_foreign_thread_does_not_raise(self) -> None:
        done = threading.Event()
        errors: list[Exception] = []

        def voice_action_submit() -> None:
            try:
                stream_executor.submit_stream_action(
                    "team:England",
                    lambda: "ok",
                    on_success=lambda _result: done.set(),
                    on_error=lambda exc: errors.append(exc),
                )
            except Exception as exc:
                errors.append(exc)

        with patch("launcher.window_manager.prepare_new_stream"):
            threading.Thread(target=voice_action_submit, name="voice-action-test", daemon=True).start()
            self.assertTrue(done.wait(timeout=3), "submit from foreign thread did not complete")
        self.assertEqual(errors, [])

    def test_new_stream_closes_previous(self) -> None:
        closes: list[str] = []

        def track_close() -> None:
            closes.append("closed")

        with patch("launcher.window_manager.prepare_new_stream", side_effect=track_close):
            stream_executor.run_stream_action("first", lambda: "one", timeout=5)
            stream_executor.run_stream_action("second", lambda: "two", timeout=5)

        self.assertEqual(len(closes), 2)

    def test_second_job_runs_after_first_interrupted(self) -> None:
        first_started = threading.Event()
        release_first = threading.Event()
        results: list[str] = []

        with patch("launcher.window_manager.prepare_new_stream"):
            def slow_first() -> str:
                first_started.set()
                started_gen = stream_executor.current_generation()
                while stream_executor.current_generation() == started_gen:
                    if release_first.wait(timeout=0.1):
                        return "first"
                raise LaunchCancelled("superseded")

            def run_first() -> None:
                try:
                    stream_executor.run_stream_action("first", slow_first, timeout=5)
                except Exception:
                    pass

            threading.Thread(target=run_first, daemon=True).start()
            self.assertTrue(first_started.wait(timeout=2))

            results.append(
                stream_executor.run_stream_action("second", lambda: "second", timeout=5)
            )
            self.assertEqual(results[0], "second")
            release_first.set()


if __name__ == "__main__":
    unittest.main(verbosity=2)
