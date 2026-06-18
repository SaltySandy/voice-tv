import re
from pathlib import Path

from playwright.sync_api import BrowserContext, Page, Playwright, sync_playwright

from launcher.browser import resolve_browser
from launcher.browser_session import CancellableSession, LaunchCancelled
from launcher.italy_route import ensure_italy_route, playwright_proxy
from launcher.window_manager import prepare_new_stream, ensure_single_page

from app_paths import app_dir

ROOT = app_dir()

_playwright: Playwright | None = None
_context: BrowserContext | None = None
_proxy_key: str | None = None
_active_label: str = ""
_session = CancellableSession()


def _profile_dir(config: dict) -> Path:
    configured = config.get("browser_profile_dir_rai", "browser-profile-rai")
    path = Path(configured)
    if not path.is_absolute():
        path = ROOT / path
    path.mkdir(parents=True, exist_ok=True)
    return path


def _browser_channel(config: dict) -> str:
    preference = config.get("browser", "auto")
    if preference == "chrome":
        return "chrome"
    if preference == "edge":
        return "msedge"
    try:
        resolve_browser("edge")
        return "msedge"
    except FileNotFoundError:
        return "chrome"


def _proxy_fingerprint(config: dict) -> str:
    proxy = playwright_proxy(config)
    if not proxy:
        return "direct"
    return str(sorted(proxy.items()))


def _reset_context() -> None:
    global _playwright, _context, _proxy_key, _active_label
    if _context is not None:
        try:
            _context.close()
        except Exception:
            pass
        _context = None
    if _playwright is not None:
        try:
            _playwright.stop()
        except Exception:
            pass
        _playwright = None
    _proxy_key = None
    _active_label = ""


def _ensure_context(config: dict) -> BrowserContext:
    global _playwright, _context, _proxy_key
    fingerprint = _proxy_fingerprint(config)
    if _context is not None and _proxy_key == fingerprint:
        return _context

    _reset_context()
    _playwright = sync_playwright().start()
    launch_kwargs = {
        "user_data_dir": str(_profile_dir(config)),
        "channel": _browser_channel(config),
        "headless": False,
        "no_viewport": True,
        "locale": "it-IT",
        "args": ["--start-maximized"],
    }
    proxy = playwright_proxy(config)
    if proxy:
        launch_kwargs["proxy"] = proxy

    _context = _playwright.chromium.launch_persistent_context(**launch_kwargs)
    _proxy_key = fingerprint
    return _context


def _active_page(context: BrowserContext) -> Page:
    return ensure_single_page(context)


def _video_is_playing(page: Page) -> bool:
    try:
        return bool(
            page.evaluate(
                """() => {
                    const video = document.querySelector('video');
                    return Boolean(video && !video.paused && video.readyState >= 2);
                }"""
            )
        )
    except Exception:
        return False


def _dismiss_cookie_banner(page: Page) -> None:
    patterns = [
        re.compile(r"accetta", re.I),
        re.compile(r"accept", re.I),
        re.compile(r"consent", re.I),
        re.compile(r"agree", re.I),
    ]
    for pattern in patterns:
        buttons = page.locator("button, a").filter(has_text=pattern)
        if buttons.count() == 0:
            continue
        try:
            buttons.first.click(timeout=2000)
            page.wait_for_timeout(800)
            return
        except Exception:
            continue


def _click_play_target(page: Page, target) -> bool:
    try:
        if not target.is_visible():
            return False
        target.scroll_into_view_if_needed(timeout=3000)
        target.click(timeout=5000)
        page.wait_for_timeout(1200)
        return _video_is_playing(page)
    except Exception:
        return False


def _start_playback(page: Page) -> None:
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_timeout(2000)
    _dismiss_cookie_banner(page)

    if _video_is_playing(page):
        return

    play_name = re.compile(r"guarda|riproduci|play|diretta|avvia", re.I)
    locator_groups = [
        page.get_by_role("button", name=play_name),
        page.locator(
            "button, a, [role='button'], [class*='play' i], [class*='Play'], "
            "[aria-label*='play' i], [aria-label*='Riproduci' i], [aria-label*='Guarda' i]"
        ).filter(has_text=play_name),
        page.locator(
            ".button-play, .btn-play, .play-button, .raiplay-play, "
            "[data-testid*='play' i], .vjs-big-play-button"
        ),
    ]

    for _ in range(8):
        _session.check_cancelled()
        if _video_is_playing(page):
            return

        for group in locator_groups:
            count = min(group.count(), 8)
            for index in range(count):
                if _click_play_target(page, group.nth(index)):
                    return

        player = page.locator(
            "video, .raiplayer, [class*='player' i], [class*='Player' i], .video-container"
        ).first
        if player.count() > 0:
            try:
                player.click(timeout=3000)
                page.wait_for_timeout(500)
                page.keyboard.press("Space")
                page.wait_for_timeout(800)
                if _video_is_playing(page):
                    return
            except Exception:
                pass

        page.wait_for_timeout(1000)

    try:
        page.evaluate(
            """() => {
                const video = document.querySelector('video');
                if (video) {
                    video.muted = true;
                    const playPromise = video.play();
                    if (playPromise && playPromise.catch) {
                        playPromise.catch(() => {});
                    }
                }
            }"""
        )
    except Exception:
        pass


def open_rai_channel(config: dict, channel: dict) -> str:
    global _active_label
    _session.begin_launch()
    prepare_new_stream()
    ensure_italy_route(config)
    channel_name = channel.get("name", "RAI")
    _active_label = channel_name
    with _session.lock():
        context = _ensure_context(config)
        page = _active_page(context)
    from launcher.window_state import set_active

    set_active("rai", channel_name, detail=channel.get("url", ""))
    return _open_rai_channel(page, context, channel)


def _open_rai_channel(page: Page, context: BrowserContext, channel: dict) -> str:
    _session.check_cancelled()
    page.goto(channel["url"], wait_until="domcontentloaded", timeout=90000)
    _session.check_cancelled()
    _start_playback(page)
    ensure_single_page(context)
    return channel.get("name", "RAI")


def open_rai_login_setup(config: dict | None = None) -> None:
    from config.store import load_config

    config = config or load_config()
    sample = next(
        (ch for ch in config.get("channels", []) if "raiplay" in ch.get("url", "")),
        {"url": "https://www.raiplay.it/dirette/rainews24", "name": "RAI News", "requires_italy_route": True},
    )
    open_rai_channel(config, sample)
    print("Press Enter when Rai Play looks correct in the browser.")
    try:
        input()
    except EOFError:
        pass


def close_rai_browser() -> None:
    _session.request_close()
    acquired = _session.lock().acquire(timeout=5)
    try:
        _reset_context()
    finally:
        if acquired:
            _session.lock().release()
    _session.reset_close_flag()


def active_rai_window() -> dict | None:
    if _context is None:
        return None
    return {
        "kind": "rai",
        "label": _active_label or "RAI",
        "detail": "Playwright browser (Italy route)",
    }
