"""Integration tests for CNN -> RAI command flow (no mic/browser)."""

import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.store import load_config
from launcher import stream_executor
from launcher.browser_session import LaunchCancelled
from voice.listener import ActionJob, RecordedCommand, VoiceListener, VoiceStatus
from voice.matcher import match_channel


class TestCnnRaiMatching(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_config()

    def test_cnn_match(self) -> None:
        result = match_channel("cnn", self.config["channels"], threshold=70)
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.channel["name"], "CNN")

    def test_rai_aliases(self) -> None:
        for phrase in ("rai news", "rai uno", "rye news", "rainews"):
            with self.subTest(phrase=phrase):
                result = match_channel(phrase, self.config["channels"], threshold=70)
                self.assertIsNotNone(result, f"expected match for {phrase!r}")
                assert result is not None
                self.assertIn("RAI", result.channel["name"])


class TestCnnThenRaiPipeline(unittest.TestCase):
    def test_rai_submitted_while_cnn_running(self) -> None:
        status = VoiceStatus()
        listener = VoiceListener(status)
        listener._models_ready.set()
        config = load_config()
        submitted: list[str] = []
        cnn_started = threading.Event()
        release_cnn = threading.Event()

        def fake_submit(label, action, on_success=None, on_error=None):
            submitted.append(label)
            if label == "channel:CNN":

                def runner() -> None:
                    cnn_started.set()
                    release_cnn.wait(timeout=5)
                    on_success("CNN")

                threading.Thread(target=runner, daemon=True).start()
                return 1
            on_success(action())
            return 2

        with patch("voice.listener.submit_stream_action", side_effect=fake_submit):
            listener._action_thread = threading.Thread(
                target=listener._run_action_loop,
                name="voice-action-test",
                daemon=True,
            )
            listener._action_thread.start()

            listener._enqueue_action(
                ActionJob(
                    label="CNN",
                    run=lambda: listener._handle_channel_launch(
                        config, {"name": "CNN", "url": "https://example.com"}
                    ),
                )
            )
            self.assertTrue(cnn_started.wait(timeout=2), "CNN launch never started")

            with patch.object(listener, "_transcribe", return_value="rai news"):
                listener._process_recorded_command(
                    RecordedCommand(chunks=[np.zeros(8000, dtype=np.float32)])
                )

            deadline = time.monotonic() + 2
            while time.monotonic() < deadline and "channel:RAI News" not in submitted:
                time.sleep(0.05)

            self.assertEqual(status.last_match, "RAI News")
            self.assertIn("channel:RAI News", submitted)
            release_cnn.set()


class TestStreamExecutorSwitch(unittest.TestCase):
    def setUp(self) -> None:
        stream_executor.reset_for_tests()

    def test_new_channel_cancels_pending_sync_job(self) -> None:
        first_started = threading.Event()
        release_first = threading.Event()
        first_error: list[Exception] = []
        second_result: list[str] = []

        with patch("launcher.window_manager.prepare_new_stream"):
            def slow_first() -> str:
                first_started.set()
                started_gen = stream_executor.current_generation()
                while stream_executor.current_generation() == started_gen:
                    if release_first.wait(timeout=0.1):
                        return "first"
                raise LaunchCancelled("superseded")

            def fast_second() -> str:
                return "second"

            def run_first() -> None:
                try:
                    stream_executor.run_stream_action("first", slow_first, timeout=5)
                except Exception as exc:
                    first_error.append(exc)

            first_thread = threading.Thread(target=run_first, daemon=True)
            first_thread.start()
            self.assertTrue(first_started.wait(timeout=2))

            second_result.append(
                stream_executor.run_stream_action("second", fast_second, timeout=5)
            )
            self.assertEqual(second_result[0], "second")

            release_first.set()
            first_thread.join(timeout=2)
            self.assertIsInstance(first_error[0], RuntimeError)


class TestStreamExecutor(unittest.TestCase):
    def setUp(self) -> None:
        stream_executor.reset_for_tests()

    def test_runs_on_worker_thread(self) -> None:
        from launcher.stream_executor import run_stream_action

        holder: dict[str, str] = {}

        def action() -> str:
            holder["thread"] = threading.current_thread().name
            return "ok"

        with patch("launcher.window_manager.prepare_new_stream"):
            result = run_stream_action("test", action, timeout=5)
        self.assertEqual(result, "ok")
        self.assertEqual(holder["thread"], "stream-executor")


if __name__ == "__main__":
    unittest.main(verbosity=2)
