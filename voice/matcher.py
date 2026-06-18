from dataclasses import dataclass

from rapidfuzz import fuzz


@dataclass
class MatchResult:
    channel: dict
    score: float
    heard: str
    matched_phrase: str = ""
    fallback: bool = False
    second_score: float = 0.0


def _channel_phrase_entries(channel: dict) -> list[tuple[str, bool]]:
    """Return (phrase, exact_only). Single-word aliases match only when spoken exactly."""
    name = channel["name"].lower()
    entries: list[tuple[str, bool]] = [(name, False)]
    seen = {name}
    for alias in channel.get("aliases", []):
        alias = alias.strip().lower()
        if alias and alias not in seen:
            seen.add(alias)
            entries.append((alias, " " not in alias))
    return entries


def _score_channel_phrase(heard: str, phrase: str, exact_only: bool) -> float:
    if exact_only:
        return 100.0 if heard == phrase else 0.0
    return _score_phrase(heard, phrase)


def _token_scores(heard: str, phrase: str) -> list[float]:
    """Score short utterances against individual alias tokens (e.g. right -> rai)."""
    scores: list[float] = []
    if len(heard) > 6:
        return scores

    for part in phrase.split():
        if len(part) < 3:
            continue
        # Skip tiny tokens that merely appear inside the heard word (e.g. "en" in "then").
        if len(part) < len(heard) and part in heard:
            continue
        scores.append(fuzz.WRatio(heard, part))
        scores.append(fuzz.partial_ratio(heard, part))
    return scores


def _score_phrase(heard: str, phrase: str) -> float:
    if heard == phrase:
        return 100.0

    shorter = min(len(heard), len(phrase))
    longer = max(len(heard), len(phrase))
    if shorter >= 3 and (heard in phrase or phrase in heard):
        return 95.0

    token = fuzz.token_set_ratio(heard, phrase)
    wr = fuzz.WRatio(heard, phrase)
    scores = [token, wr, *_token_scores(heard, phrase)]

    # partial_ratio over-scores short mis-hearings against long aliases
    # (e.g. "right" vs "see en en" -> CNN).
    if len(heard) <= 5 or longer >= shorter * 2:
        return max(scores)

    partial = fuzz.partial_ratio(heard, phrase)
    return max(scores + [partial])


def find_closest_channel(
    text: str,
    channels: list[dict],
) -> MatchResult | None:
    heard = text.strip().lower()
    if not heard or not channels:
        return None

    best_channel = None
    best_score = 0.0
    best_phrase = ""
    second_score = 0.0

    for channel in channels:
        for phrase, exact_only in _channel_phrase_entries(channel):
            score = _score_channel_phrase(heard, phrase, exact_only)
            if score > best_score:
                second_score = best_score
                best_score = score
                best_channel = channel
                best_phrase = phrase
            elif score == best_score and score > 0 and best_channel is not None:
                if channel.get("name") == "RAI News" and best_channel.get("name", "").startswith("RAI"):
                    best_channel = channel
                    best_phrase = phrase
            elif score > second_score:
                second_score = score

    if best_channel is None:
        return None

    result = MatchResult(
        channel=best_channel,
        score=best_score,
        heard=heard,
        matched_phrase=best_phrase,
        second_score=second_score,
    )
    return result


def _passes_confidence(result: MatchResult, threshold: int, closest_threshold: int) -> bool:
    score = result.score
    if score >= threshold:
        return True

    if score < closest_threshold or len(result.heard) < 3:
        return False

    # Prefer action on fuzzy matches; confirmation handles wrong guesses.
    return True


def match_channel(
    text: str,
    channels: list[dict],
    threshold: int = 70,
    closest_threshold: int = 50,
) -> MatchResult | None:
    result = find_closest_channel(text, channels)
    if result is None:
        return None

    if not _passes_confidence(result, threshold, closest_threshold):
        return None

    result.fallback = result.score < threshold
    return result
