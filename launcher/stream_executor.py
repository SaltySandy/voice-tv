"""Run browser/stream actions on one dedicated worker thread (Playwright is not thread-safe)."""

import queue
import threading
from dataclasses import dataclass
from typing import Callable, TypeVar

T = TypeVar("T")

_worker: threading.Thread | None = None
_jobs: queue.Queue = queue.Queue()
_stop = threading.Event()
_lock = threading.Lock()
_cancel_condition = threading.Condition(_lock)
_generation = 0


@dataclass
class _StreamJob:
    label: str
    run: Callable[[], T]
    on_success: Callable[[T], None] | None
    on_error: Callable[[Exception], None] | None
    reply: queue.Queue | None
    generation: int


def current_generation() -> int:
    with _lock:
        return _generation


def _signal_cancel_all_sessions() -> None:
    """Interrupt in-flight launches without touching Playwright from the wrong thread."""
    from launcher import fox_world_cup, rai_stream
    from launcher.browser import close_current

    fox_world_cup._session.request_close()
    rai_stream._session.request_close()
    close_current()


def _finish_job(job: _StreamJob, kind: str, payload) -> None:
    with _lock:
        if job.generation < _generation:
            kind = "cancelled"
            payload = None
    if job.reply is not None:
        job.reply.put((kind, payload))
    elif kind == "ok" and job.on_success is not None:
        job.on_success(payload)
    elif kind == "error" and job.on_error is not None:
        job.on_error(payload)


def _execute_job(job: _StreamJob) -> None:
    from launcher.browser_session import LaunchCancelled
    from launcher.window_manager import prepare_new_stream
    from voice.pipeline_log import pipeline_logger

    prepare_new_stream()

    with _lock:
        if job.generation < _generation:
            pipeline_logger().info("stream action cancelled before start: %s", job.label)
            _finish_job(job, "cancelled", None)
            return

    try:
        result = job.run()
    except LaunchCancelled:
        pipeline_logger().info("stream action cancelled: %s", job.label)
        prepare_new_stream()
        _finish_job(job, "cancelled", None)
        return
    except Exception as exc:
        _finish_job(job, "error", exc)
        return

    with _lock:
        if job.generation < _generation:
            pipeline_logger().info("stream action superseded after run: %s", job.label)
            prepare_new_stream()
            _finish_job(job, "cancelled", None)
            return

    _finish_job(job, "ok", result)


def _worker_loop() -> None:
    while not _stop.is_set():
        try:
            job: _StreamJob = _jobs.get(timeout=0.2)
        except queue.Empty:
            continue

        try:
            with _lock:
                if job.generation < _generation:
                    if job.reply is not None:
                        job.reply.put(("cancelled", None))
                    continue

            _execute_job(job)
        except Exception as exc:
            from voice.pipeline_log import pipeline_logger

            pipeline_logger().error("stream worker error on %s: %s", job.label, exc)
            _finish_job(job, "error", exc)


def _ensure_worker() -> None:
    global _worker
    if _worker is not None and _worker.is_alive():
        return
    _stop.clear()
    _worker = threading.Thread(target=_worker_loop, name="stream-executor", daemon=True)
    _worker.start()


def _cancel_pending_jobs() -> int:
    global _generation
    from voice.pipeline_log import pipeline_logger

    with _cancel_condition:
        _generation += 1
        generation = _generation
        _cancel_condition.notify_all()

    while True:
        try:
            dropped = _jobs.get_nowait()
        except queue.Empty:
            break
        if dropped.reply is not None:
            dropped.reply.put(("cancelled", None))

    pipeline_logger().info("stream cancel signalled (gen=%d)", generation)
    _signal_cancel_all_sessions()
    return generation


def submit_stream_action(
    label: str,
    action: Callable[[], T],
    on_success: Callable[[T], None] | None = None,
    on_error: Callable[[Exception], None] | None = None,
) -> int:
    """Queue a stream action. Supersedes any pending actions and interrupts the current browser."""
    from voice.pipeline_log import pipeline_logger

    _ensure_worker()
    generation = _cancel_pending_jobs()
    job = _StreamJob(
        label=label,
        run=action,
        on_success=on_success,
        on_error=on_error,
        reply=None,
        generation=generation,
    )
    pipeline_logger().info("stream action submitted: %s (gen=%d)", label, generation)
    _jobs.put(job)
    return generation


def run_stream_action(label: str, action: Callable[[], T], timeout: float = 180) -> T:
    """Run a launcher action on the stream worker thread and wait for the result."""
    from voice.pipeline_log import pipeline_logger

    _ensure_worker()
    reply: queue.Queue = queue.Queue(maxsize=1)
    generation = _cancel_pending_jobs()
    job = _StreamJob(
        label=label,
        run=action,
        on_success=None,
        on_error=None,
        reply=reply,
        generation=generation,
    )
    pipeline_logger().info("stream action queued (sync): %s (gen=%d)", label, generation)
    _jobs.put(job)
    try:
        kind, payload = reply.get(timeout=timeout)
    except queue.Empty as exc:
        raise TimeoutError(f"stream action timed out waiting for reply: {label}") from exc
    if kind == "cancelled":
        raise RuntimeError(f"stream action cancelled: {label}")
    if kind == "error":
        pipeline_logger().error("stream action failed (%s): %s", label, payload)
        raise payload
    pipeline_logger().info("stream action done: %s", label)
    return payload


def pending_jobs() -> int:
    return _jobs.qsize()


def reset_for_tests() -> None:
    """Stop the worker and clear queued state (for unit tests only)."""
    global _worker, _generation
    _stop.set()
    if _worker is not None and _worker.is_alive():
        _worker.join(timeout=2)
    _worker = None
    _stop.clear()
    with _lock:
        _generation = 0
    with _cancel_condition:
        _cancel_condition.notify_all()
    while True:
        try:
            _jobs.get_nowait()
        except queue.Empty:
            break
