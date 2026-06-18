"""Parse yes/no responses after a closest-match channel suggestion."""

YES_PHRASES = (
    "yes",
    "yeah",
    "yep",
    "yup",
    "correct",
    "sure",
    "ok",
    "okay",
    "affirmative",
    "that's right",
    "thats right",
    "that's it",
    "thats it",
    "please",
    "do it",
    "go ahead",
)

NO_PHRASES = (
    "no",
    "nope",
    "nah",
    "wrong",
    "cancel",
    "negative",
    "never mind",
    "nevermind",
    "not that",
    "don't",
    "dont",
)


def confirmation_prompt(channel_name: str) -> str:
    return f"Did you mean {channel_name}?"


def parse_confirmation(text: str) -> bool | None:
    normalized = text.strip().lower()
    if not normalized:
        return None

    for phrase in NO_PHRASES:
        if normalized == phrase or normalized.startswith(f"{phrase} "):
            return False

    for phrase in YES_PHRASES:
        if normalized == phrase or normalized.startswith(f"{phrase} "):
            return True

    if normalized.endswith(" no") or normalized.endswith(" nope"):
        return False
    if normalized.endswith(" yes") or normalized.endswith(" yeah"):
        return True

    return None
