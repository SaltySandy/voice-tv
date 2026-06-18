"""Tests for closest-match channel confirmation flow."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.store import load_config
from voice.confirmation import confirmation_prompt, parse_confirmation
from voice.listener import RecordedCommand, VoiceListener, VoiceStatus
from voice.matcher import match_channel


class TestConfirmationParsing(unittest.TestCase):
    def test_yes_phrases(self) -> None:
        for phrase in (
            "yes",
            "yeah",
            "yep",
            "yup",
            "correct",
            "sure",
            "ok",
            "okay",
            "affirmative",
            "that's right",
            "thats right",
            "please",
            "do it",
            "go ahead",
        ):
            with self.subTest(phrase=phrase):
                self.assertIs(parse_confirmation(phrase), True)

    def test_no_phrases(self) -> None:
        for phrase in (
            "no",
            "nope",
            "nah",
            "wrong",
            "cancel",
            "negative",
            "never mind",
            "nevermind",
            "not that",
        ):
            with self.subTest(phrase=phrase):
                self.assertIs(parse_confirmation(phrase), False)

    def test_trailing_yes_no(self) -> None:
        self.assertIs(parse_confirmation("oh yes"), True)
        self.assertIs(parse_confirmation("oh no"), False)

    def test_unclear_or_empty(self) -> None:
        self.assertIsNone(parse_confirmation(""))
        self.assertIsNone(parse_confirmation("   "))
        self.assertIsNone(parse_confirmation("maybe later"))
        self.assertIsNone(parse_confirmation("what"))

    def test_prompt_includes_channel_name(self) -> None:
        self.assertEqual(confirmation_prompt("CNN"), "Did you mean CNN?")
        self.assertEqual(confirmation_prompt("RAI News"), "Did you mean RAI News?")


class TestVoiceListenerConfirmation(unittest.TestCase):
    def setUp(self) -> None:
        self.status = VoiceStatus()
        self.listener = VoiceListener(self.status)
        self.listener._models_ready.set()
        self.config = load_config()
        self.recorded = RecordedCommand(chunks=[np.zeros(1600, dtype=np.float32)])

    def test_direct_match_skips_confirmation(self) -> None:
        with patch.object(self.listener, "_transcribe", return_value="cnn"):
            with patch.object(self.listener, "_ask_channel_confirmation") as confirm:
                self.listener._process_recorded_command(self.recorded)

        confirm.assert_not_called()
        self.assertFalse(self.listener._action_queue.empty())
        job = self.listener._action_queue.get_nowait()
        self.assertEqual(job.label, "CNN")

    def test_no_match_skips_confirmation(self) -> None:
        with patch.object(self.listener, "_transcribe", return_value="xyzzy plugh"):
            with patch.object(self.listener, "_ask_channel_confirmation") as confirm:
                self.listener._process_recorded_command(self.recorded)

        confirm.assert_not_called()
        self.assertTrue(self.listener._action_queue.empty())
        self.assertIn("Unrecognized", self.status.last_error)

    def test_fallback_match_calls_confirmation_with_channel(self) -> None:
        fallback = match_channel(
            "see en en",
            self.config["channels"],
            threshold=101,
            closest_threshold=50,
        )
        self.assertIsNotNone(fallback)
        assert fallback is not None
        self.assertTrue(fallback.fallback)

        with patch.object(self.listener, "_transcribe", return_value="see en en"):
            with patch("voice.listener.match_channel", return_value=fallback):
                with patch.object(self.listener, "_ask_channel_confirmation", return_value=True) as confirm:
                    self.listener._process_recorded_command(self.recorded)

        confirm.assert_called_once()
        args = confirm.call_args[0]
        self.assertEqual(args[1]["name"], "CNN")
        self.assertEqual(args[2], "see en en")

    def test_fallback_accepted_launches_channel(self) -> None:
        fallback = match_channel(
            "rye news",
            self.config["channels"],
            threshold=101,
            closest_threshold=50,
        )
        self.assertIsNotNone(fallback)
        assert fallback is not None

        with patch.object(self.listener, "_transcribe", return_value="rye news"):
            with patch("voice.listener.match_channel", return_value=fallback):
                with patch.object(self.listener, "_ask_channel_confirmation", return_value=True):
                    self.listener._process_recorded_command(self.recorded)

        job = self.listener._action_queue.get_nowait()
        self.assertEqual(job.label, "RAI News")

    def test_fallback_declined_does_not_launch(self) -> None:
        fallback = match_channel(
            "see en en",
            self.config["channels"],
            threshold=101,
            closest_threshold=50,
        )
        self.assertIsNotNone(fallback)

        with patch.object(self.listener, "_transcribe", return_value="see en en"):
            with patch("voice.listener.match_channel", return_value=fallback):
                with patch.object(self.listener, "_ask_channel_confirmation", return_value=False):
                    self.listener._process_recorded_command(self.recorded)

        self.assertTrue(self.listener._action_queue.empty())
        self.assertIn("Declined", self.status.last_error)

    def test_ask_channel_confirmation_yes(self) -> None:
        channel = {"name": "CNN", "url": "https://example.com"}
        with patch("voice.listener.speak") as speak:
            with patch.object(self.listener, "_record_audio_seconds", return_value=b"\x00\x00"):
                with patch.object(self.listener, "_transcribe", return_value="yes"):
                    accepted = self.listener._ask_channel_confirmation(self.config, channel, "see en en")

        self.assertTrue(accepted)
        speak.assert_any_call("Did you mean CNN?")
        self.assertEqual(self.status.last_heard, "yes")

    def test_ask_channel_confirmation_no(self) -> None:
        channel = {"name": "CNN", "url": "https://example.com"}
        with patch("voice.listener.speak") as speak:
            with patch.object(self.listener, "_record_audio_seconds", return_value=b"\x00\x00"):
                with patch.object(self.listener, "_transcribe", return_value="no"):
                    accepted = self.listener._ask_channel_confirmation(self.config, channel, "see en en")

        self.assertFalse(accepted)
        speak.assert_called_once_with("Did you mean CNN?")

    def test_ask_channel_confirmation_unclear_declines(self) -> None:
        channel = {"name": "CNN", "url": "https://example.com"}
        with patch("voice.listener.speak") as speak:
            with patch.object(self.listener, "_record_audio_seconds", return_value=b"\x00\x00"):
                with patch.object(self.listener, "_transcribe", return_value="hmm"):
                    accepted = self.listener._ask_channel_confirmation(self.config, channel, "see en en")

        self.assertFalse(accepted)
        speak.assert_any_call("Did you mean CNN?")
        speak.assert_any_call("okay")

    def test_ask_channel_confirmation_sets_pending_status(self) -> None:
        channel = {"name": "RAI News", "url": "https://example.com"}
        pending_while_asking = ""

        def capture_pending_on_speak(_text: str) -> None:
            nonlocal pending_while_asking
            pending_while_asking = self.status.snapshot()["pending_confirmation"]

        with patch("voice.listener.speak", side_effect=capture_pending_on_speak):
            with patch.object(self.listener, "_record_audio_seconds", return_value=b"\x00\x00"):
                with patch.object(self.listener, "_transcribe", return_value="yes"):
                    self.listener._ask_channel_confirmation(self.config, channel, "rye news")

        self.assertEqual(pending_while_asking, "RAI News")
        self.assertEqual(self.status.pending_confirmation, "")

    def test_status_snapshot_exposes_pending_confirmation(self) -> None:
        self.status.update(pending_confirmation="CNN", state="awaiting_confirmation")
        snapshot = self.status.snapshot()
        self.assertEqual(snapshot["pending_confirmation"], "CNN")
        self.assertEqual(snapshot["state"], "awaiting_confirmation")


if __name__ == "__main__":
    unittest.main(verbosity=2)
