"""
pii.py — PII detection and scrubbing.

Sections targeted:
- CNIC patterns (XXXXX-XXXXXXX-X)
- 10+ digit runs (consumer/reference/account/meter numbers)
- Phone numbers
- Email addresses
- Long alphanumeric IDs

Note: money values (e.g. 3430.24) are NOT redacted — only long digit
runs WITHOUT a decimal point and >= 10 digits are flagged.
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# PII regex patterns
# ---------------------------------------------------------------------------

_CNIC_RE = re.compile(r"\b\d{5}-?\d{7}-?\d\b")

# Long digit runs: 10+ consecutive digits with no decimal point
# Must NOT match money (which has decimal) or years (4 digits)
_LONG_DIGIT_RE = re.compile(r"\b\d{10,}\b")

_PHONE_RE = re.compile(
    r"(?:(?:\+92|0092|0)\s?(?:\d[\s\-]?){9,10})"
    r"|(?:\b\d{3}[\s\-]\d{7,8}\b)"
    r"|(?:\b\d{4}[\s\-]\d{7}\b)",
    re.IGNORECASE,
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")

# Long alphanumeric IDs (8+ chars, mix of letters and digits, likely reference numbers)
_ALPHANUM_ID_RE = re.compile(r"\b(?=[A-Za-z0-9]{8,})(?=[A-Za-z0-9]*[A-Za-z])(?=[A-Za-z0-9]*\d)[A-Za-z0-9]{8,}\b")

_ALL_PII_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("cnic", _CNIC_RE),
    ("long_digits", _LONG_DIGIT_RE),
    ("phone", _PHONE_RE),
    ("email", _EMAIL_RE),
    ("alphanum_id", _ALPHANUM_ID_RE),
]


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def scrub_text(s: str | None) -> str | None:
    """
    Replace PII matches in a string with [redacted].

    Safe: money values with decimals are not redacted.
    Returns None if input is None.
    """
    if s is None:
        return None
    result = s
    for _name, pat in _ALL_PII_PATTERNS:
        result = pat.sub("[redacted]", result)
    return result


def has_pii(s: str | None) -> bool:
    """Return True if any PII pattern matches in s."""
    if not s:
        return False
    for _name, pat in _ALL_PII_PATTERNS:
        if pat.search(s):
            return True
    return False


def assert_no_pii(level1_dict: dict) -> None:
    """
    Raise ValueError if any PII-like value is found in a Level1 dict.

    Level 1 has no free-text fields except `tariff`.
    Checks that `tariff` is not an ID-like string.
    """
    tariff = level1_dict.get("tariff")
    if tariff and has_pii(str(tariff)):
        raise ValueError(
            f"PII-like value detected in Level 1 'tariff' field: {tariff!r}"
        )


def scrub_facts_text_fields(facts_dict: dict) -> dict:
    """
    Apply scrub_text to all text fields in a Facts dict.

    Mutates and returns the dict in place.
    """
    if not isinstance(facts_dict, dict):
        return facts_dict

    # message_board
    if "message_board" in facts_dict:
        facts_dict["message_board"] = scrub_text(facts_dict["message_board"])

    # line_items labels
    for item in facts_dict.get("line_items", []):
        if isinstance(item, dict) and "label" in item:
            item["label"] = scrub_text(item.get("label", "")) or ""

    # late_payment_lines labels
    for item in facts_dict.get("late_payment_lines", []):
        if isinstance(item, dict) and "label" in item:
            item["label"] = scrub_text(item.get("label", "")) or ""

    # balance_lines labels
    for item in facts_dict.get("balance_lines", []):
        if isinstance(item, dict) and "label" in item:
            item["label"] = scrub_text(item.get("label", "")) or ""

    # unreadable notes
    if "unreadable_or_covered" in facts_dict:
        facts_dict["unreadable_or_covered"] = [
            scrub_text(s) or "" for s in facts_dict["unreadable_or_covered"]
        ]

    return facts_dict


def scrub_answer(answer: str | None) -> tuple[str | None, bool]:
    """
    Scrub an answer string and return (scrubbed_text, was_modified).
    """
    if not answer:
        return answer, False
    scrubbed = scrub_text(answer)
    return scrubbed, scrubbed != answer
