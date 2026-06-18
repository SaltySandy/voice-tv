import json
import queue
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np
import sounddevice as sd
from openwakeword.model import Model
from openwakeword.utils import download_models
from vosk import KaldiRecognizer, Model as VoskModel

from config.store import CONFIG_PATH, load_config
from launcher.channels import launch_channel
from launcher.fox_world_cup import open_team_match
from launcher.stream_executor import submit_stream_action
from voice.confirmation import confirmation_prompt, parse_confirmation
from voice.matcher import match_channel
from voice.command_log import command_log
from voice.pipeline_log import pipeline_logger
from voice.speech import speak, speak_async
from voice.volume_commands import match_volume_command
from voice.volume_control import execute_volume_action
from voice.vosk_model import ensure_vosk_model
from voice.world_cup_teams import parse_team_watch_command

from app_paths import app_dir
SAMPLE_RATE = 16000
CHUNK_SAMPLES = 1280
LOG = pipeline_logger()


@dataclass
class VoiceStatus:
    listening: bool = False
    state: str = "idle"
    last_heard: str = ""
    last_match: str = ""
    last_error: str = ""
    pending_confirmation: str = ""
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def update(self, **kwargs) -> None:
        with self._lock:
            for key, value in kwargs.items():
                setattr(self, key, value)

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "listening": self.listening,
                "state": self.state,
                "last_heard": self.last_heard,
                "last_match": self.last_match,
                "last_error": self.last_error,
                "pending_confirmation": self.pending_confirmation,
            }


@dataclass
class RecordedCommand:
    chunks: list[np.ndarray]


@dataclass
class ActionJob:
    run: Callable[[], None]
    label: str


def _play_beep(success: bool = True) -> None:
    try:
        import winsound

        frequency = 880 if success else 440
        winsound.Beep(frequency, 120)
    except Exception:
        pass


def _ensure_wake_word_models(wake_word_model: str) -> None:
    download_models(model_names=[wake_word_model])


def chunks_to_pcm_bytes(chunks: list[np.ndarray], target_samples: int) -> bytes:
    if not chunks:
        return b""
    audio = np.concatenate(chunks)
    if len(audio) > target_samples:
        audio = audio[:target_samples]
    pcm = (audio * 32767).astype(np.int16)
    return pcm.tobytes()


class VoiceListener:
    def __init__(self, status: VoiceStatus):
        self.status = status
        self._stop_event = threading.Event()
        self._listen_thread: threading.Thread | None = None
        self._command_thread: threading.Thread | None = None
        self._action_thread: threading.Thread | None = None
        self._wake_model: Model | None = None
        self._loaded_wake_model: str | None = None
        self._vosk_model: VoskModel | None = None
        self._model_lock = threading.Lock()
        self._models_ready = threading.Event()
        self._config_cache: dict | None = None
        self._config_mtime: float = 0.0
        self._command_queue: queue.Queue[RecordedCommand] = queue.Queue(maxsize=8)
        self._action_queue: queue.Queue[ActionJob] = queue.Queue()
        self._action_pending = threading.Event()
        self._command_in_flight = threading.Event()

    def start(self) -> None:
        if self._listen_thread and self._listen_thread.is_alive():
            return
        self._stop_event.clear()
        self._command_thread = threading.Thread(
            target=self._run_command_loop,
            name="voice-command",
            daemon=True,
        )
        self._action_thread = threading.Thread(
            target=self._run_action_loop,
            name="voice-action",
            daemon=True,
        )
        self._listen_thread = threading.Thread(
            target=self._run_listen_loop,
            name="voice-listen",
            daemon=True,
        )
        self._command_thread.start()
        self._action_thread.start()
        self._listen_thread.start()
        LOG.info("=== voice session started ===")
        LOG.info("voice listener started")

    def stop(self) -> None:
        self._stop_event.set()
        self._action_pending.set()
        for thread in (self._listen_thread, self._command_thread, self._action_thread):
            if thread and thread.is_alive():
                thread.join(timeout=5)
        self.status.update(listening=False, state="stopped")
        LOG.info("voice listener stopped")

    def _get_config(self) -> dict:
        try:
            mtime = CONFIG_PATH.stat().st_mtime
        except FileNotFoundError:
            mtime = 0.0
        if self._config_cache is None or mtime != self._config_mtime:
            self._config_cache = load_config()
            self._config_mtime = mtime
        return self._config_cache

    def _ensure_models(self, wake_word_model: str) -> None:
        with self._model_lock:
            if self._wake_model is None or self._loaded_wake_model != wake_word_model:
                LOG.info("loading wake word model: %s", wake_word_model)
                _ensure_wake_word_models(wake_word_model)
                self._wake_model = Model(
                    wakeword_models=[wake_word_model],
                    inference_framework="onnx",
                )
                self._loaded_wake_model = wake_word_model

            if self._vosk_model is None:
                self.status.update(state="downloading_vosk_model")
                LOG.info("loading vosk model")
                model_path = ensure_vosk_model(app_dir())
                self._vosk_model = VoskModel(str(model_path))
        self._models_ready.set()

    def _transcribe(self, audio_bytes: bytes) -> str:
        if not self._models_ready.wait(timeout=120):
            LOG.error("timed out waiting for speech models")
            return ""
        with self._model_lock:
            if self._vosk_model is None:
                return ""
            recognizer = KaldiRecognizer(self._vosk_model, SAMPLE_RATE)
        recognizer.SetWords(False)
        recognizer.AcceptWaveform(audio_bytes)
        result = json.loads(recognizer.FinalResult())
        return result.get("text", "").strip().lower()

    def _normalize_heard(self, heard: str, config: dict) -> str:
        wake = config.get("wake_word_model", "hey_jarvis").replace("_", " ")
        cleaned = heard
        for token in (wake, "hey jarvis", "jarvis", "alexa", "ok google"):
            cleaned = cleaned.replace(token, " ")
        return re.sub(r"\s+", " ", cleaned).strip()

    def _enqueue_command(self, recorded: RecordedCommand) -> None:
        LOG.info("command audio queued (%d chunks)", len(recorded.chunks))
        self._command_in_flight.set()
        self._command_queue.put(recorded)

    def _enqueue_action(self, job: ActionJob) -> None:
        while True:
            try:
                dropped = self._action_queue.get_nowait()
                LOG.info("dropped pending action: %s", dropped.label)
            except queue.Empty:
                break
        self._action_queue.put(job)
        self._action_pending.set()
        self.status.update(state="launching", last_match=job.label, last_error="")
        LOG.info("action queued: %s", job.label)

    def _run_action_loop(self) -> None:
        while not self._stop_event.is_set():
            self._action_pending.wait(timeout=0.2)
            while not self._stop_event.is_set():
                try:
                    job = self._action_queue.get_nowait()
                except queue.Empty:
                    self._action_pending.clear()
                    break
                LOG.info("action running: %s", job.label)
                self.status.update(state="launching", last_error="")
                try:
                    job.run()
                except Exception as exc:
                    LOG.exception("action error (%s): %s", job.label, exc)
                    self.status.update(last_error=str(exc), state="idle")
                    _play_beep(success=False)

    def _log_command(
        self,
        heard: str,
        action: str,
        outcome: str,
        detail: str = "",
    ) -> None:
        try:
            max_entries = int(self._get_config().get("command_log_max_entries", 500))
            command_log(max_entries).record(heard, action, outcome, detail)
        except Exception as exc:
            LOG.warning("command log write failed: %s", exc)

    def _submit_channel_launch(self, config: dict, channel: dict, heard: str = "") -> None:
        name = channel.get("name", "Channel")

        def on_success(label: str) -> None:
            self.status.update(last_match=label, last_error="", state="idle")
            _play_beep(success=True)
            LOG.info("channel launch complete: %s", label)
            self._log_command(heard, f"channel:{name}", "launched", label)

        def on_error(exc: Exception) -> None:
            LOG.exception("channel launch failed (%s): %s", name, exc)
            message = "that channel is not available right now"
            self.status.update(last_match="", last_error=f"{message} ({exc})", state="idle")
            speak_async(message)
            _play_beep(success=False)
            self._log_command(heard, f"channel:{name}", "error", str(exc))

        submit_stream_action(
            f"channel:{name}",
            lambda cfg=config, ch=channel: launch_channel(cfg, ch),
            on_success=on_success,
            on_error=on_error,
        )

    def _submit_team_launch(self, config: dict, team: str, heard: str = "") -> None:
        def on_success(result) -> None:
            if result.found:
                self.status.update(last_match=result.label, last_error="", state="idle")
                _play_beep(success=True)
                self._log_command(heard, f"team:{team}", "launched", result.label)
            else:
                speak_async(result.speech)
                self.status.update(last_match="", last_error=result.speech, state="idle")
                _play_beep(success=False)
                self._log_command(heard, f"team:{team}", "not_found", result.speech)

        def on_error(exc: Exception) -> None:
            message = f"no {team.lower()} match right now"
            speak_async(message)
            self.status.update(last_match="", last_error=f"{message} ({exc})", state="idle")
            _play_beep(success=False)
            self._log_command(heard, f"team:{team}", "error", str(exc))

        submit_stream_action(
            f"team:{team}",
            lambda cfg=config, t=team: open_team_match(cfg, t),
            on_success=on_success,
            on_error=on_error,
        )

    def _record_audio_seconds(self, seconds: float) -> bytes:
        chunks: list[np.ndarray] = []
        audio_queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=64)

        def callback(indata, frames, time_info, status):
            if status:
                LOG.warning("confirmation record status: %s", status)
            try:
                audio_queue.put_nowait(indata[:, 0].copy())
            except queue.Full:
                pass

        target_samples = int(seconds * SAMPLE_RATE)
        deadline = time.monotonic() + seconds
        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            blocksize=CHUNK_SAMPLES,
            callback=callback,
        ):
            while time.monotonic() < deadline and not self._stop_event.is_set():
                try:
                    chunks.append(audio_queue.get(timeout=0.2))
                except queue.Empty:
                    continue

        return chunks_to_pcm_bytes(chunks, target_samples)

    def _ask_channel_confirmation(self, config: dict, channel: dict, heard: str) -> bool:
        channel_name = channel.get("name", "Channel")
        prompt = confirmation_prompt(channel_name)
        LOG.info("asking confirmation for %r -> %s", heard, channel_name)
        self.status.update(
            state="awaiting_confirmation",
            pending_confirmation=channel_name,
            last_error="",
        )
        speak(prompt)
        record_seconds = float(config.get("confirm_record_seconds", 2.0))
        audio_bytes = self._record_audio_seconds(record_seconds)
        response = self._normalize_heard(self._transcribe(audio_bytes), config)
        LOG.info("confirmation response: %r", response)
        self.status.update(last_heard=response or heard, pending_confirmation="")
        parsed = parse_confirmation(response)
        if parsed is True:
            LOG.info("confirmation accepted: %s", channel_name)
            _play_beep(success=True)
            return True
        if parsed is False:
            LOG.info("confirmation declined: %s", channel_name)
            _play_beep(success=False)
            return False
        LOG.info("confirmation unclear for %r, treating as declined", response)
        speak("okay")
        _play_beep(success=False)
        return False

    def _enqueue_channel_launch(self, config: dict, channel: dict, heard: str = "") -> None:
        self._enqueue_action(
            ActionJob(
                label=channel.get("name", "Channel"),
                run=lambda cfg=config, ch=channel, h=heard: self._handle_channel_launch(cfg, ch, h),
            )
        )

    def _handle_channel_launch(self, config: dict, channel: dict, heard: str = "") -> None:
        self._submit_channel_launch(config, channel, heard=heard)

    def _handle_team_launch(self, config: dict, team: str, heard: str = "") -> None:
        self._submit_team_launch(config, team, heard=heard)

    def _process_recorded_command(self, recorded: RecordedCommand) -> None:
        config = self._get_config()
        target_samples = int(config.get("command_record_seconds", 2.5) * SAMPLE_RATE)
        audio_bytes = chunks_to_pcm_bytes(recorded.chunks, target_samples)
        self.status.update(state="matching")

        heard = self._normalize_heard(self._transcribe(audio_bytes), config)
        self.status.update(last_heard=heard)
        LOG.info("transcribed command: %r", heard)

        if not heard:
            self.status.update(last_error="No speech detected", state="idle")
            _play_beep(success=False)
            self._log_command("", "none", "no_speech")
            self._command_in_flight.clear()
            return

        volume_command = match_volume_command(heard, config)
        if volume_command is not None:
            LOG.info("matched volume command: %s", volume_command.label)
            self._log_command(heard, "volume", "executed", volume_command.label)
            self._enqueue_action(
                ActionJob(
                    label=volume_command.label,
                    run=lambda cmd=volume_command, cfg=config: self._run_volume_action(cmd, cfg),
                )
            )
            self._command_in_flight.clear()
            return

        team = parse_team_watch_command(
            heard,
            threshold=int(config.get("team_match_threshold", 78)),
        )
        if team is not None:
            LOG.info("matched team command: %s", team)
            self._log_command(heard, f"team:{team}", "queued")
            self._enqueue_action(
                ActionJob(
                    label=f"{team} match",
                    run=lambda cfg=config, t=team, h=heard: self._handle_team_launch(cfg, t, h),
                )
            )
            self._command_in_flight.clear()
            return

        result = match_channel(
            heard,
            config.get("channels", []),
            threshold=int(config.get("match_threshold", 70)),
            closest_threshold=int(config.get("closest_match_threshold", 50)),
        )
        if result is None:
            LOG.info("no channel match for: %r", heard)
            self.status.update(last_match="", last_error=f"Unrecognized: {heard}", state="idle")
            _play_beep(success=False)
            self._log_command(heard, "none", "unrecognized")
            self._command_in_flight.clear()
            return

        channel = result.channel
        if result.fallback:
            LOG.info(
                "closest-match candidate: %r -> %s via %r (score=%.1f)",
                heard,
                channel.get("name"),
                result.matched_phrase,
                result.score,
            )
            if self._ask_channel_confirmation(config, channel, heard):
                self._log_command(
                    heard,
                    f"channel:{channel.get('name', 'Channel')}",
                    "confirmed",
                    f"score={result.score:.0f}",
                )
                self._enqueue_channel_launch(config, channel, heard)
            else:
                self.status.update(
                    last_match="",
                    last_error=f"Declined: {channel.get('name')}",
                    state="idle",
                )
                self._log_command(
                    heard,
                    f"channel:{channel.get('name', 'Channel')}",
                    "declined",
                    f"score={result.score:.0f}",
                )
            self._command_in_flight.clear()
            return

        LOG.info(
            "matched channel: %s via %r (score=%.1f)",
            channel.get("name"),
            result.matched_phrase,
            result.score,
        )
        self._log_command(
            heard,
            f"channel:{channel.get('name', 'Channel')}",
            "queued",
            f"score={result.score:.0f}",
        )
        self._enqueue_channel_launch(config, channel, heard)
        self._command_in_flight.clear()

    def _run_volume_action(self, volume_command, config: dict) -> None:
        try:
            result_label = execute_volume_action(
                volume_command.action,
                volume_command.level,
                step=int(config.get("volume_step", 10)),
            )
            self.status.update(last_match=result_label, last_error="", state="idle")
            _play_beep(success=True)
        except Exception as exc:
            self.status.update(last_match="", last_error=str(exc), state="idle")
            _play_beep(success=False)

    def _run_command_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                recorded = self._command_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                self._process_recorded_command(recorded)
            except Exception as exc:
                LOG.exception("command processing failed: %s", exc)
                self.status.update(last_error=str(exc), state="idle")
                self._command_in_flight.clear()
                _play_beep(success=False)

    def _listen_stream_once(self) -> None:
        audio_queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=64)
        record_chunks: list[np.ndarray] = []
        record_deadline = 0.0
        wake_word_model = self._get_config().get("wake_word_model", "hey_jarvis")

        def callback(indata, frames, time_info, status):
            if status:
                LOG.warning("audio input status: %s", status)
            try:
                audio_queue.put_nowait(indata[:, 0].copy())
            except queue.Full:
                try:
                    audio_queue.get_nowait()
                except queue.Empty:
                    pass
                try:
                    audio_queue.put_nowait(indata[:, 0].copy())
                except queue.Full:
                    pass

        def finish_recording() -> None:
            nonlocal record_chunks, record_deadline
            if not record_chunks:
                LOG.warning("recording finished with no audio chunks")
                self.status.update(state="idle", last_error="No speech detected")
                _play_beep(success=False)
            else:
                LOG.info("recording finished (%d chunks)", len(record_chunks))
                self.status.update(state="processing")
                self._enqueue_command(RecordedCommand(chunks=record_chunks))
            record_chunks = []
            record_deadline = 0.0

        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            blocksize=CHUNK_SAMPLES,
            callback=callback,
        ):
            while not self._stop_event.is_set():
                try:
                    chunk = audio_queue.get(timeout=0.2)
                except queue.Empty:
                    if record_deadline and time.monotonic() >= record_deadline:
                        finish_recording()
                    continue

                if record_deadline:
                    record_chunks.append(chunk)
                    if time.monotonic() >= record_deadline:
                        finish_recording()
                    continue

                if self._command_in_flight.is_set():
                    continue

                config = self._get_config()
                current_wake_model = config.get("wake_word_model", "hey_jarvis")
                if current_wake_model != wake_word_model:
                    wake_word_model = current_wake_model
                    self._ensure_models(wake_word_model)

                threshold = float(config.get("wake_word_threshold", 0.5))
                with self._model_lock:
                    wake_model = self._wake_model
                if wake_model is None:
                    continue

                pcm = (chunk * 32767).astype(np.int16)
                scores = wake_model.predict(pcm)
                score = float(scores.get(wake_word_model, 0.0))
                if score < threshold:
                    continue

                LOG.info("wake word detected (score=%.3f)", score)
                self.status.update(state="wake_detected", last_error="")
                _play_beep(success=True)
                record_seconds = float(config.get("command_record_seconds", 2.5))
                record_chunks = [chunk]
                record_deadline = time.monotonic() + record_seconds
                self.status.update(state="recording")

    def _run_listen_loop(self) -> None:
        try:
            config = self._get_config()
            wake_word_model = config.get("wake_word_model", "hey_jarvis")
            self.status.update(state="downloading_models", last_error="")
            self._ensure_models(wake_word_model)
            self.status.update(listening=True, state="idle", last_error="")
        except Exception as exc:
            LOG.exception("model load failed: %s", exc)
            self.status.update(listening=False, state="error", last_error=str(exc))
            return

        while not self._stop_event.is_set():
            try:
                self._listen_stream_once()
            except Exception as exc:
                if self._stop_event.is_set():
                    break
                LOG.exception("listen stream error, restarting in 1s: %s", exc)
                self.status.update(last_error=f"Mic stream restarted: {exc}", state="idle")
                time.sleep(1)

        self.status.update(listening=False)
