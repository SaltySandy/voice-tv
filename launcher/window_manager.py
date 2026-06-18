"""Ensure only one stream window is open across subprocess and Playwright launchers."""


def close_all_stream_windows() -> None:
    from launcher.browser import close_current
    from launcher.fox_world_cup import close_browser
    from launcher.rai_stream import close_rai_browser
    from voice.pipeline_log import pipeline_logger

    logger = pipeline_logger()
    logger.info("closing all stream windows")
    close_current()
    close_browser()
    close_rai_browser()
    logger.info("all stream windows closed")


def prepare_new_stream() -> None:
    """Close every launcher before opening the next stream."""
    from launcher.window_state import clear_active

    close_all_stream_windows()
    clear_active()


def ensure_single_page(context):
    pages = context.pages
    if not pages:
        return context.new_page()
    primary = pages[0]
    for extra in pages[1:]:
        try:
            extra.close()
        except Exception:
            pass
    return primary
