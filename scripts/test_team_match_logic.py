import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from launcher.fox_world_cup import _is_live_or_upcoming
from voice.world_cup_teams import parse_team_watch_command


def test_parse_watch_england() -> None:
    assert parse_team_watch_command("watch england") == "England"
    assert parse_team_watch_command("show me the england game") == "England"
    assert parse_team_watch_command("england") == "England"


def test_upcoming_england_row() -> None:
    row = "ENG\nVS\nCRO\n8:00PM\nDallas Stadium, Dallas\nENG -145"
    assert _is_live_or_upcoming(row) is True


def test_finished_england_row() -> None:
    row = "ENG\nVS\nCRO\n2-1\nDallas Stadium, Dallas"
    assert _is_live_or_upcoming(row) is False


if __name__ == "__main__":
    test_parse_watch_england()
    test_upcoming_england_row()
    test_finished_england_row()
    print("ok")
