import logging
from pathlib import Path

from app_paths import user_path

LOG_PATH = user_path("logs", "voice-pipeline.log")

_logger: logging.Logger | None = None


def pipeline_logger() -> logging.Logger:
    global _logger
    if _logger is not None:
        return _logger

    _logger = logging.getLogger("voice.pipeline")
    _logger.setLevel(logging.DEBUG)
    if not _logger.handlers:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(LOG_PATH, encoding="utf-8")
        handler.setFormatter(
            logging.Formatter("%(asctime)s [%(threadName)s] %(levelname)s %(message)s")
        )
        _logger.addHandler(handler)
    return _logger
