"""Run tests, validate config/matcher, analyze logs, write report."""

import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

OUTPUT = ROOT / "test-results.txt"
LOG_PATH = ROOT / "voice-pipeline.log"


def validate_config_and_matcher() -> list[str]:
    from config.store import load_config
    from voice.matcher import find_closest_channel, match_channel

    lines: list[str] = []
    config = load_config()
    channels = config.get("channels", [])
    bad_aliases = {"news", "the", "then"}

    for channel in channels:
        for alias in channel.get("aliases", []):
            if alias.strip().lower() in bad_aliases:
                lines.append(f"FAIL alias {alias!r} on {channel['name']} is too ambiguous")

    cases = [
        ("cnn", "CNN", True),
        ("rai news", "RAI News", True),
        ("rye news", "RAI News", True),
        ("right", "RAI News", True),
        ("ray", "RAI News", True),
        ("write", "RAI News", True),
        ("wrong", "Fox Sports 1", True),
        ("then", "RAI 3", True),
        ("the", "Twitch", True),
        ("xyzzy plugh", None, False),
    ]
    threshold = int(config.get("match_threshold", 70))
    closest = int(config.get("closest_match_threshold", 50))
    for heard, expected_name, should_match in cases:
        result = match_channel(heard, channels, threshold=threshold, closest_threshold=closest)
        if should_match:
            if result is None or result.channel.get("name") != expected_name:
                lines.append(f"FAIL expected {heard!r} -> {expected_name}, got {result}")
            else:
                lines.append(f"ok match {heard!r} -> {expected_name}")
        elif result is not None:
            lines.append(f"FAIL {heard!r} should not match, got {result.channel.get('name')}")
        else:
            lines.append(f"ok rejected {heard!r}")

    closest_wrong = find_closest_channel("wrong", channels)
    if closest_wrong and closest_wrong.score >= closest:
        lines.append(f"WARN closest for 'wrong' is {closest_wrong.channel['name']} ({closest_wrong.score})")

    return lines


def analyze_log() -> list[str]:
    lines: list[str] = []
    if not LOG_PATH.exists():
        lines.append("log: voice-pipeline.log not found (ok on fresh install)")
        return lines

    text = LOG_PATH.read_text(encoding="utf-8", errors="replace")
    log_lines = text.splitlines()
    start_index = 0
    for index, line in enumerate(log_lines):
        if "=== voice session started ===" in line:
            start_index = index
    session_lines = log_lines[start_index:]
    lines.append(f"log: {len(session_lines)} lines in latest session")

    issues = []
    for line in session_lines:
        if "ERROR" in line or "Traceback" in line:
            issues.append(line.strip())

    pending = 0
    for line in session_lines:
        if "stream action submitted:" in line:
            pending += 1
        if "channel launch complete:" in line or "stream action done:" in line:
            pending = max(0, pending - 1)

    if pending:
        issues.append(f"warn: {pending} submitted stream action(s) without completion in latest session")

    if issues:
        lines.extend(["log issues:"] + issues[-10:])
    else:
        lines.append("log: no issues in latest session")

    return lines


def main() -> int:
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for module in (
        "scripts.test_voice_pipeline",
        "scripts.test_confirmation",
        "scripts.test_window_switch",
        "scripts.test_cnn_rai_flow",
        "scripts.test_command_log",
    ):
        suite.addTests(loader.loadTestsFromName(module))

    buffer = io.StringIO()
    runner = unittest.TextTestRunner(stream=buffer, verbosity=2)
    result = runner.run(suite)
    text = buffer.getvalue()

    team_ok = True
    try:
        from scripts import test_team_match_logic

        test_team_match_logic.test_parse_watch_england()
        test_team_match_logic.test_upcoming_england_row()
        test_team_match_logic.test_finished_england_row()
        text += "test_team_match_logic ... ok\n"
    except Exception as exc:
        team_ok = False
        text += f"test_team_match_logic ... FAIL: {exc}\n"

    text += "\n=== validation ===\n"
    validation = validate_config_and_matcher()
    text += "\n".join(validation) + "\n"
    validation_failures = sum(1 for line in validation if line.startswith("FAIL"))

    text += "\n=== log analysis ===\n"
    log_analysis = analyze_log()
    text += "\n".join(log_analysis) + "\n"
    log_failures = sum(1 for line in log_analysis if line.startswith("FAIL"))
    needs_restart = any("no === voice session started ===" in line for line in log_analysis)

    failed = len(result.failures) + len(result.errors)
    text += f"\nFAILED={failed} VALIDATION_FAIL={validation_failures} LOG_FAIL={log_failures}\n"
    if needs_restart:
        text += "ACTION=Restart python main.py to load fixes, then test CNN -> RAI again\n"
    OUTPUT.write_text(text, encoding="utf-8")
    print(text)
    print(f"Results written to {OUTPUT}")
    ok = result.wasSuccessful() and team_ok and validation_failures == 0 and log_failures == 0
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
