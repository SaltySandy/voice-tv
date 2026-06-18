import re
from dataclasses import dataclass
from pathlib import Path

from playwright.sync_api import BrowserContext, Locator, Page, Playwright, sync_playwright

from launcher.browser import resolve_browser
from launcher.browser_session import CancellableSession, LaunchCancelled
from launcher.window_manager import prepare_new_stream, ensure_single_page
from voice.world_cup_teams import search_terms_for_team

from app_paths import app_dir

ROOT = app_dir()

_playwright: Playwright | None = None
_context: BrowserContext | None = None
_active_label: str = ""
_session = CancellableSession()


@dataclass
class TeamWatchResult:
    found: bool
    label: str
    speech: str = ""


def _profile_dir(config: dict) -> Path:
    configured = config.get("browser_profile_dir", "browser-profile")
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


def _ensure_context(config: dict) -> BrowserContext:
    global _playwright, _context
    if _context is not None:
        return _context

    _playwright = sync_playwright().start()
    _context = _playwright.chromium.launch_persistent_context(
        user_data_dir=str(_profile_dir(config)),
        channel=_browser_channel(config),
        headless=False,
        no_viewport=True,
        args=["--start-maximized"],
    )
    return _context


def _active_page(context: BrowserContext) -> Page:
    return ensure_single_page(context)


def _term_pattern(term: str) -> re.Pattern[str]:
    if len(term) <= 3:
        return re.compile(rf"\b{re.escape(term)}\b", re.IGNORECASE)
    return re.compile(re.escape(term), re.IGNORECASE)


def _block_text(block: Locator) -> str:
    try:
        return block.inner_text(timeout=2000)
    except Exception:
        return ""


def _is_live_or_upcoming(text: str) -> bool:
    upper = text.upper()
    if "LIVE" in upper:
        return True
    if re.search(r"\b\d{1,2}:\d{2}\s*(AM|PM)\b", text, re.IGNORECASE):
        return True
    if re.search(r"\b\d+-\d+\b", text):
        return False
    return False


def _score_match_block(block: Locator, terms: list[str]) -> int:
    text = _block_text(block)
    if not text or len(text) > 600:
        return -1

    matched = any(_term_pattern(term).search(text) for term in terms)
    if not matched:
        return -1

    if not _is_live_or_upcoming(text):
        return -1

    score = 10
    if re.search(r"\bLIVE\b", text, re.IGNORECASE):
        score += 200
    if re.search(r"\b\d{1,2}:\d{2}\s*(AM|PM)\b", text, re.IGNORECASE):
        score += 100
    if re.search(r"\bVS\b", text, re.IGNORECASE):
        score += 20
    if block.locator("a").count() > 0:
        score += 5
    return score


def _find_team_match_locator(page: Page, team_name: str) -> Locator | None:
    terms = search_terms_for_team(team_name)
    candidates = page.locator("a, [role='link'], [role='button'], li, article, section, div")
    vs_blocks = candidates.filter(has_text=re.compile(r"\bVS\b", re.IGNORECASE))

    best: Locator | None = None
    best_score = -1
    best_size = 10**9

    block_count = vs_blocks.count()
    search_pool = vs_blocks if block_count > 0 else candidates

    for index in range(min(search_pool.count(), 200)):
        block = search_pool.nth(index)
        try:
            if not block.is_visible():
                continue
        except Exception:
            continue

        score = _score_match_block(block, terms)
        text_len = len(_block_text(block))
        if score > best_score or (score == best_score and text_len < best_size):
            best_score = score
            best_size = text_len
            best = block

    if best is None or best_score < 0:
        return None

    link = best.locator("a").first
    if link.count() > 0:
        try:
            if link.is_visible():
                return link
        except Exception:
            pass
    return best


def _click_watch_if_present(page: Page) -> None:
    page.wait_for_timeout(1500)
    watch_pattern = re.compile(r"\b(watch|live|stream now|play)\b", re.IGNORECASE)
    watch_links = page.locator("a, button").filter(has_text=watch_pattern)
    for index in range(min(watch_links.count(), 5)):
        target = watch_links.nth(index)
        try:
            if target.is_visible():
                target.click(timeout=4000)
                return
        except Exception:
            continue


def _no_match_result(team_name: str) -> TeamWatchResult:
    speech = f"no {team_name.lower()} match right now"
    return TeamWatchResult(found=False, label=speech, speech=speech)


def open_world_cup_coverage(config: dict) -> str:
    global _active_label
    _session.begin_launch()
    prepare_new_stream()
    _active_label = "World Cup coverage"
    with _session.lock():
        context = _ensure_context(config)
        page = _active_page(context)
    from launcher.window_state import set_active

    set_active("fox", _active_label, detail=config.get("world_cup_coverage_url", ""))
    return _open_world_cup_coverage(page, context, config)


def open_team_match(config: dict, team_name: str) -> TeamWatchResult:
    global _active_label
    _session.begin_launch()
    prepare_new_stream()
    _active_label = f"{team_name} match"
    with _session.lock():
        context = _ensure_context(config)
        page = _active_page(context)
    from launcher.window_state import set_active

    set_active("fox", _active_label, detail=team_name)
    return _open_team_match(page, context, config, team_name)


def _open_world_cup_coverage(page: Page, context: BrowserContext, config: dict) -> str:
    _session.check_cancelled()
    url = config.get(
        "world_cup_coverage_url",
        "https://www.foxsports.com/soccer/fifa-world-cup",
    )
    page.goto(url, wait_until="domcontentloaded", timeout=90000)
    _session.check_cancelled()
    page.wait_for_timeout(1500)
    ensure_single_page(context)
    return "World Cup coverage"


def _open_team_match(
    page: Page,
    context: BrowserContext,
    config: dict,
    team_name: str,
) -> TeamWatchResult:
    coverage_url = config.get(
        "world_cup_coverage_url",
        "https://www.foxsports.com/soccer/fifa-world-cup",
    )
    schedule_url = config.get(
        "world_cup_schedule_url",
        "https://www.foxsports.com/soccer/fifa-world-cup-men/schedule",
    )

    _session.check_cancelled()
    page.goto(coverage_url, wait_until="domcontentloaded", timeout=90000)
    _session.check_cancelled()
    page.wait_for_timeout(2000)

    target = _find_team_match_locator(page, team_name)
    if target is None:
        _session.check_cancelled()
        page.goto(schedule_url, wait_until="domcontentloaded", timeout=90000)
        _session.check_cancelled()
        page.wait_for_timeout(2000)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(2000)
        target = _find_team_match_locator(page, team_name)

    if target is None:
        return _no_match_result(team_name)

    try:
        _session.check_cancelled()
        target.scroll_into_view_if_needed(timeout=5000)
        target.click(timeout=8000)
    except LaunchCancelled:
        raise
    except Exception as exc:
        return TeamWatchResult(
            found=False,
            label=f"Could not open {team_name} match: {exc}",
            speech=_no_match_result(team_name).speech,
        )

    _click_watch_if_present(page)
    ensure_single_page(context)
    return TeamWatchResult(found=True, label=f"{team_name} match")


def open_login_setup(config: dict | None = None) -> None:
    from config.store import load_config

    config = config or load_config()
    _session.begin_launch()
    with _session.lock():
        context = _ensure_context(config)
        page = _active_page(context)
    url = config.get(
        "world_cup_coverage_url",
        "https://www.foxsports.com/soccer/fifa-world-cup",
    )
    page.goto(url, wait_until="domcontentloaded", timeout=90000)
    print("Log in to Fox Sports / FOX One in the browser window.")
    print("When finished, close this terminal or press Enter here.")
    try:
        input()
    except EOFError:
        pass


def close_browser() -> None:
    global _playwright, _context, _active_label
    _session.request_close()
    acquired = _session.lock().acquire(timeout=5)
    try:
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
        _active_label = ""
    finally:
        if acquired:
            _session.lock().release()
    _session.reset_close_flag()


def active_fox_window() -> dict | None:
    if _context is None:
        return None
    return {
        "kind": "fox",
        "label": _active_label or "Fox Sports",
        "detail": "Playwright browser",
    }
