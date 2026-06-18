"""Test watch-team flow without voice. Usage: python scripts/test_team_match.py England"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.store import load_config
from launcher.fox_world_cup import _find_team_match_locator, open_team_match
from voice.speech import speak
from voice.world_cup_teams import parse_team_watch_command, search_terms_for_team


def inspect_page(page, team: str) -> None:
    terms = search_terms_for_team(team)
    body = page.inner_text("body")
    print("Search terms:", terms)
    for term in terms:
        print(f"  body contains {term!r}: {term.lower() in body.lower()}")
    loc = _find_team_match_locator(page, team)
    print(f"  match locator found: {loc is not None}")


def main() -> None:
    team = sys.argv[1] if len(sys.argv) > 1 else "England"
    heard = f"watch {team.lower()}"
    print(f"parse_team_watch_command({heard!r}) -> {parse_team_watch_command(heard)!r}")

    if "--inspect" in sys.argv:
        from playwright.sync_api import sync_playwright

        from launcher.fox_world_cup import _browser_channel

        config = load_config()
        schedule = config["world_cup_schedule_url"]
        with sync_playwright() as p:
            browser = p.chromium.launch(channel=_browser_channel(config), headless=True)
            page = browser.new_page()
            page.goto(schedule, wait_until="domcontentloaded", timeout=90000)
            page.wait_for_timeout(4000)
            inspect_page(page, team)
            browser.close()
        return

    config = load_config()
    result = open_team_match(config, team)
    print(f"found={result.found} label={result.label!r} speech={result.speech!r}")
    if not result.found and result.speech:
        speak(result.speech)


if __name__ == "__main__":
    main()
