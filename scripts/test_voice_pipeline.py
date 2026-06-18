"""Voice pipeline unit tests (no microphone or browser required)."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.store import load_config
from launcher.fox_world_cup import _is_live_or_upcoming
from voice.listener import ActionJob, RecordedCommand, VoiceListener, VoiceStatus, chunks_to_pcm_bytes
from voice.matcher import find_closest_channel, match_channel
from voice.volume_commands import match_volume_command
from voice.world_cup_teams import parse_team_watch_command


class TestChunksToPcmBytes(unittest.TestCase):
    def test_empty_chunks(self) -> None:
        self.assertEqual(chunks_to_pcm_bytes([], 16000), b"")

    def test_truncates_to_target(self) -> None:
        chunks = [np.zeros(1000, dtype=np.float32)]
        pcm = chunks_to_pcm_bytes(chunks, 500)
        self.assertEqual(len(pcm), 500 * 2)


class TestChannelMatching(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_config()

    def test_matches_cnn(self) -> None:
        result = match_channel("cnn", self.config["channels"], threshold=70)
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.channel["name"], "CNN")

    def test_matches_rai_alias(self) -> None:
        result = match_channel("rai news", self.config["channels"], threshold=70)
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.channel["name"], "RAI News")

    def test_rejects_gibberish(self) -> None:
        closest = find_closest_channel("xyzzy plugh", self.config["channels"])
        self.assertIsNotNone(closest)
        result = match_channel(
            "xyzzy plugh",
            self.config["channels"],
            threshold=70,
            closest_threshold=55,
        )
        self.assertIsNone(result)

    def test_direct_match_not_marked_fallback(self) -> None:
        result = match_channel("cnn", self.config["channels"], threshold=70, closest_threshold=55)
        self.assertIsNotNone(result)
        assert result is not None
        self.assertFalse(result.fallback)

    def test_phonetic_mishearings_match_rai(self) -> None:
        for heard in ("right", "ray", "write"):
            result = match_channel(
                heard,
                self.config["channels"],
                threshold=70,
                closest_threshold=50,
            )
            self.assertIsNotNone(result, heard)
            assert result is not None
            self.assertEqual(result.channel["name"], "RAI News", heard)

    def test_low_confidence_still_matches_with_confirmation(self) -> None:
        result = match_channel(
            "wrong",
            self.config["channels"],
            threshold=70,
            closest_threshold=50,
        )
        self.assertIsNotNone(result)
        assert result is not None
        self.assertTrue(result.fallback)

    def test_closest_match_fallback(self) -> None:
        result = match_channel(
            "see en en",
            self.config["channels"],
            threshold=101,
            closest_threshold=50,
        )
        self.assertIsNotNone(result)
        assert result is not None
        self.assertTrue(result.fallback)
        self.assertEqual(result.channel["name"], "CNN")


class TestVolumeCommands(unittest.TestCase):
    def setUp(self) -> None:
        self.config = load_config()

    def test_volume_up(self) -> None:
        cmd = match_volume_command("turn up the volume", self.config)
        self.assertIsNotNone(cmd)
        assert cmd is not None
        self.assertEqual(cmd.action, "up")

    def test_set_level(self) -> None:
        cmd = match_volume_command("set volume to 40", self.config)
        self.assertIsNotNone(cmd)
        assert cmd is not None
        self.assertEqual(cmd.action, "set")
        self.assertEqual(cmd.level, 40)

    def test_short_words_do_not_trigger_volume(self) -> None:
        cmd = match_volume_command("then", self.config)
        self.assertIsNone(cmd)
        cmd = match_volume_command("the", self.config)
        self.assertIsNone(cmd)


class TestTeamWatchParsing(unittest.TestCase):
    def test_watch_england(self) -> None:
        self.assertEqual(parse_team_watch_command("watch england"), "England")

    def test_show_england_game(self) -> None:
        self.assertEqual(parse_team_watch_command("show me the england game"), "England")


class TestFoxScheduleHeuristics(unittest.TestCase):
    def test_upcoming_row(self) -> None:
        row = "ENG\nVS\nCRO\n8:00PM\nDallas Stadium, Dallas\nENG -145"
        self.assertTrue(_is_live_or_upcoming(row))

    def test_finished_row(self) -> None:
        row = "ENG\nVS\nCRO\n2-1\nDallas Stadium, Dallas"
        self.assertFalse(_is_live_or_upcoming(row))


class TestVoiceListenerThreading(unittest.TestCase):
    def test_action_queue_replaces_pending_launch(self) -> None:
        listener = VoiceListener(VoiceStatus())
        seen: list[str] = []

        listener._enqueue_action(ActionJob(label="first", run=lambda: seen.append("first")))
        listener._enqueue_action(ActionJob(label="second", run=lambda: seen.append("second")))

        self.assertEqual(listener._action_queue.qsize(), 1)
        job = listener._action_queue.get_nowait()
        self.assertEqual(job.label, "second")

    def test_command_processing_enqueues_channel_action(self) -> None:
        status = VoiceStatus()
        listener = VoiceListener(status)
        listener._models_ready.set()

        with patch.object(listener, "_transcribe", return_value="cnn"):
            listener._process_recorded_command(RecordedCommand(chunks=[np.zeros(1600, dtype=np.float32)]))

        self.assertEqual(status.last_heard, "cnn")
        self.assertFalse(listener._action_queue.empty())
        job = listener._action_queue.get_nowait()
        self.assertEqual(job.label, "CNN")

    def test_listen_loop_never_calls_launch_directly(self) -> None:
        source = Path(ROOT / "voice" / "listener.py").read_text(encoding="utf-8")
        listen_body = source.split("def _listen_stream_once", 1)[1].split("\n    def ", 1)[0]
        self.assertNotIn("launch_channel", listen_body)
        self.assertNotIn("_handle_channel_launch", listen_body)
        self.assertNotIn("run_stream_action", listen_body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
