"""
normalize.py — Pure normalization functions.

All functions are stateless and 100% unit-testable without a network call.
These run AFTER LLM extraction to coerce types, convert formats, and enforce
the rules from Sections 3.4–3.7 and 7.4.
"""
from __future__ import annotations

import re
from typing import Optional


# ---------------------------------------------------------------------------
# 7.4 to_number
# ---------------------------------------------------------------------------

def to_number(x: object) -> Optional[float]:
    """
    Coerce a raw value to a float.

    Handles:
    - None / "" / "-" / "N/A" / "—" → None
    - "Rs. 19,964" → 19964.0
    - "38209CR" / "CR 38209" / "38209 Cr" → -38209.0   (credit = negative)
    - "(123.4)"                               → -123.4   (accounting negative)
    - "123DR" / "123 Dr"                      → 123.0    (debit = positive)
    - Normal numeric strings / ints / floats  → float
    - Returns None on NaN/inf
    """
    if x is None:
        return None
    if isinstance(x, (int, float)):
        import math
        if math.isnan(x) or math.isinf(x):
            return None
        return float(x)

    s = str(x).strip()
    if not s or s in ("-", "—", "N/A", "n/a", "NA", "nil", "Nil", "NIL", "null", "None"):
        return None

    # Remove currency labels and spaces
    s = re.sub(r"Rs\.?\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"PKR\s*", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", "", s)  # strip all spaces

    # Accounting parentheses: (123.4) → -123.4
    m = re.fullmatch(r"\(([0-9,]+(?:\.[0-9]+)?)\)", s)
    if m:
        return -float(m.group(1).replace(",", ""))

    # Credit suffixes: 38209CR / CR38209 / 38209Cr
    s_upper = s.upper()
    if s_upper.endswith("CR"):
        num_str = s[:-2].replace(",", "")
        try:
            return -abs(float(num_str))
        except ValueError:
            return None
    if s_upper.startswith("CR"):
        num_str = s[2:].replace(",", "")
        try:
            return -abs(float(num_str))
        except ValueError:
            return None

    # Debit suffixes: positive
    if s_upper.endswith("DR"):
        num_str = s[:-2].replace(",", "")
        try:
            return abs(float(num_str))
        except ValueError:
            return None
    if s_upper.startswith("DR"):
        num_str = s[2:].replace(",", "")
        try:
            return abs(float(num_str))
        except ValueError:
            return None

    # Plain number (may have commas)
    clean = s.replace(",", "")
    try:
        val = float(clean)
        import math
        if math.isnan(val) or math.isinf(val):
            return None
        return val
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# 7.4 to_date
# ---------------------------------------------------------------------------

_MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
    "january": 1, "february": 2, "march": 3, "april": 4, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10,
    "november": 11, "december": 12,
}


def _year2(y: int) -> int:
    """Two-digit year → four-digit (20xx)."""
    return 2000 + y if y < 100 else y


def to_date(x: object) -> Optional[str]:
    """
    Parse a date string to YYYY-MM-DD.

    Accepts:
    - "22nd Sep 2026" / "22-Sep-26" / "22/09/2026" / "2026-09-22"
    - Month abbreviations in English (case-insensitive)
    - Ordinal suffixes stripped: st, nd, rd, th
    - Day-first when ambiguous (Pakistan convention)
    Returns None on failure; never raises.
    """
    if x is None:
        return None
    s = str(x).strip()
    if not s or s in ("-", "—", "N/A", "null", "None"):
        return None

    # Already ISO: YYYY-MM-DD
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return s

    # Strip ordinal suffixes
    s_clean = re.sub(r"(\d+)(st|nd|rd|th)\b", r"\1", s, flags=re.IGNORECASE)

    # "22 Sep 2026" / "22-Sep-2026" / "22/Sep/2026"
    m = re.fullmatch(
        r"(\d{1,2})[\s\-/]([A-Za-z]+)[\s\-/](\d{2,4})", s_clean.strip()
    )
    if m:
        day, mon_str, yr = int(m.group(1)), m.group(2).lower(), int(m.group(3))
        month = _MONTH_MAP.get(mon_str[:3])
        if month and 1 <= day <= 31:
            return f"{_year2(yr):04d}-{month:02d}-{day:02d}"

    # "Sep 22 2026"
    m = re.fullmatch(
        r"([A-Za-z]+)[\s\-/](\d{1,2})[\s\-/]?,?[\s\-/]?(\d{2,4})", s_clean.strip()
    )
    if m:
        mon_str, day, yr = m.group(1).lower(), int(m.group(2)), int(m.group(3))
        month = _MONTH_MAP.get(mon_str[:3])
        if month and 1 <= day <= 31:
            return f"{_year2(yr):04d}-{month:02d}-{day:02d}"

    # Numeric separators: DD/MM/YYYY or DD-MM-YYYY or DD.MM.YYYY
    m = re.fullmatch(r"(\d{1,2})[/\-\.](\d{1,2})[/\-\.](\d{2,4})", s_clean.strip())
    if m:
        a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3))
        # If c looks like a year (> 31) → DD/MM/YYYY day-first
        if c > 31:
            return f"{_year2(c):04d}-{b:02d}-{a:02d}"
        # Otherwise ambiguous; still day-first
        if a <= 31 and b <= 12:
            return f"{_year2(c):04d}-{b:02d}-{a:02d}"

    return None


# ---------------------------------------------------------------------------
# 7.4 to_month
# ---------------------------------------------------------------------------

def to_month(x: object) -> Optional[str]:
    """
    Parse a bill-month string to YYYY-MM.

    Accepts: "MAR 2026", "Mar-26", "03/2026", "2026-03", "April 2026"
    Returns None on failure.
    """
    if x is None:
        return None
    s = str(x).strip()
    if not s or s in ("-", "—", "N/A"):
        return None

    # Already ISO: YYYY-MM
    m = re.fullmatch(r"(\d{4})-(\d{2})", s)
    if m:
        return s

    # "Mar-26" / "Mar 26" / "Mar/26"
    m = re.fullmatch(r"([A-Za-z]+)[\s\-/](\d{2,4})", s)
    if m:
        mon_str, yr = m.group(1).lower(), int(m.group(2))
        month = _MONTH_MAP.get(mon_str[:3])
        if month:
            return f"{_year2(yr):04d}-{month:02d}"

    # "MAR 2026" / "March 2026"
    m = re.fullmatch(r"([A-Za-z]+)\s+(\d{4})", s, re.IGNORECASE)
    if m:
        mon_str, yr = m.group(1).lower(), int(m.group(2))
        month = _MONTH_MAP.get(mon_str[:3])
        if month:
            return f"{yr:04d}-{month:02d}"

    # "03/2026" / "03-2026"
    m = re.fullmatch(r"(\d{1,2})[/\-](\d{4})", s)
    if m:
        month_num, yr = int(m.group(1)), int(m.group(2))
        if 1 <= month_num <= 12:
            return f"{yr:04d}-{month_num:02d}"

    return None


# ---------------------------------------------------------------------------
# 7.4 normalize_provider
# ---------------------------------------------------------------------------

_PROVIDER_PATTERNS = {
    "KE": re.compile(r"k[\s\-]?electric|kesc|ke\b", re.IGNORECASE),
    "LESCO": re.compile(r"lesco", re.IGNORECASE),
    "IESCO": re.compile(r"iesco", re.IGNORECASE),
}

_BILL_ID_PREFIX = {
    "KESC": "KE",
    "KE": "KE",
    "LESCO": "LESCO",
    "IESCO": "IESCO",
}


def normalize_provider(x: object, bill_id_hint: str | None = None) -> Optional[str]:
    """
    Map raw provider value to "KE", "LESCO", or "IESCO".

    Falls back to bill_id prefix (deterministic, not a guess) if LLM value is invalid.
    """
    if x is not None:
        s = str(x).strip()
        for code, pat in _PROVIDER_PATTERNS.items():
            if pat.search(s):
                return code
        # exact match
        upper = s.upper()
        if upper in ("KE", "LESCO", "IESCO"):
            return upper

    # Fallback: bill_id prefix
    if bill_id_hint:
        prefix = bill_id_hint.split("_")[0].upper()
        if prefix in _BILL_ID_PREFIX:
            return _BILL_ID_PREFIX[prefix]

    return None


# ---------------------------------------------------------------------------
# 7.4 normalize_charge_type
# ---------------------------------------------------------------------------

_CHARGE_TYPE_RULES: list[tuple[re.Pattern, str]] = [
    # Energy
    (re.compile(r"variable|cost of electricity|energy charge|cost of unit|electricity charge", re.IGNORECASE), "energy"),
    # Fixed
    (re.compile(r"\bfixed\b", re.IGNORECASE), "fixed"),
    # FPA / FCA
    (re.compile(r"\bfpa\b|\bfca\b|fuel.?price|fuel.?charge|fuel.?cost|fuel adj", re.IGNORECASE), "fpa"),
    # Quarterly adjustment
    (re.compile(r"qta|quarterly|uniform quarterly", re.IGNORECASE), "quarterly_adjustment"),
    # Surcharge
    (re.compile(r"surcharge|phl|f\.?c surcharge|additional surcharge", re.IGNORECASE), "surcharge"),
    # Meter rent
    (re.compile(r"meter rent|service rent|meter.?hire", re.IGNORECASE), "meter_rent"),
    # Subsidy
    (re.compile(r"subsidy|relief|subvention", re.IGNORECASE), "subsidy"),
]


def normalize_charge_type(raw_type: str) -> str:
    """Map a raw charge type label to the canonical enum value."""
    for pat, canonical in _CHARGE_TYPE_RULES:
        if pat.search(raw_type):
            return canonical
    return "other"


# ---------------------------------------------------------------------------
# 7.4 normalize_tax_type
# ---------------------------------------------------------------------------

_TAX_TYPE_RULES: list[tuple[re.Pattern, str]] = [
    # GST (including GST on FPA)
    (re.compile(r"gst|sales.?tax|general sales", re.IGNORECASE), "gst"),
    # Electricity duty
    (re.compile(r"\bed\b|electricity duty|elec.?duty", re.IGNORECASE), "electricity_duty"),
    # Income tax
    (re.compile(r"income.?tax", re.IGNORECASE), "income_tax"),
    # Municipal tax
    (re.compile(r"muct|kmc|municipal|local.?charge|local.?tax", re.IGNORECASE), "municipal_tax"),
    # Other tax
    (re.compile(r"extra.?tax|further.?tax|tv.?fee|television|cess|surcharge.?tax", re.IGNORECASE), "other_tax"),
]


def normalize_tax_type(raw_type: str) -> str:
    """Map a raw tax type label to the canonical enum value."""
    for pat, canonical in _TAX_TYPE_RULES:
        if pat.search(raw_type):
            return canonical
    return "other_tax"


# ---------------------------------------------------------------------------
# Full Level1 normalization
# ---------------------------------------------------------------------------

def normalize_level1(raw: dict, bill_id: str | None = None) -> dict:
    """
    Apply all normalization rules to a raw Level1 dict from the LLM.

    - Coerces types (numbers, dates, enums)
    - CR→negative
    - Ensures all 18 schema keys are present (missing → null / [])
    - Drops charge/tax lines with amount 0 or None
    - Forces subsidy amounts ≤ 0
    - Keeps key order per Section 3.3
    """
    out: dict = {}

    # provider
    out["provider"] = normalize_provider(raw.get("provider"), bill_id)

    # tariff — keep as printed (trim only)
    tariff = raw.get("tariff")
    out["tariff"] = str(tariff).strip() if tariff is not None else None

    # numeric scalars
    for field_name in (
        "sanctioned_load_kw", "previous_reading", "current_reading",
        "units_consumed", "total_charges", "total_taxes",
        "current_bill", "arrears",
        "payable_within_due_date", "payable_after_due_date",
    ):
        out[field_name] = to_number(raw.get(field_name))

    # dates
    out["bill_month"] = to_month(raw.get("bill_month"))
    for date_field in ("reading_date", "issue_date", "due_date"):
        out[date_field] = to_date(raw.get(date_field))

    # charges list
    raw_charges = raw.get("charges") or []
    charges = []
    for item in raw_charges:
        if not isinstance(item, dict):
            continue
        amount = to_number(item.get("amount"))
        if amount is None or amount == 0:
            continue  # skip blank/zero lines per spec
        raw_type = str(item.get("type", "")).strip()
        charge_type = raw_type if raw_type in (
            "energy", "fixed", "fpa", "quarterly_adjustment",
            "surcharge", "meter_rent", "subsidy", "other"
        ) else normalize_charge_type(raw_type)
        # Force subsidy ≤ 0
        if charge_type == "subsidy" and amount > 0:
            amount = -amount
        charges.append({"type": charge_type, "amount": amount})
    out["charges"] = charges

    # taxes list
    raw_taxes = raw.get("taxes") or []
    taxes = []
    for item in raw_taxes:
        if not isinstance(item, dict):
            continue
        amount = to_number(item.get("amount"))
        if amount is None or amount == 0:
            continue
        raw_type = str(item.get("type", "")).strip()
        tax_type = raw_type if raw_type in (
            "gst", "electricity_duty", "income_tax", "municipal_tax", "other_tax"
        ) else normalize_tax_type(raw_type)
        taxes.append({"type": tax_type, "amount": amount})
    out["taxes"] = taxes

    # Enforce key order (Section 3.3)
    ordered = {}
    key_order = [
        "provider", "tariff", "sanctioned_load_kw",
        "bill_month", "reading_date", "issue_date", "due_date",
        "previous_reading", "current_reading", "units_consumed",
        "charges", "total_charges",
        "taxes", "total_taxes",
        "current_bill", "arrears",
        "payable_within_due_date", "payable_after_due_date",
    ]
    for k in key_order:
        ordered[k] = out.get(k)

    return ordered


def int_if_whole(v: float | None) -> int | float | None:
    """Return int when a float is a whole number (e.g. 900.0 → 900), else float."""
    if v is None:
        return None
    if isinstance(v, float) and v == int(v):
        return int(v)
    return v
