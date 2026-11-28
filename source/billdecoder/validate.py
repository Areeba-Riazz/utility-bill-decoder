"""
validate.py — Consistency checks for Level 1 data.

DETECT ONLY — never mutates values. Returns a list of Issue objects.
See Section 7.6 for full check definitions.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Optional


Severity = Literal["error", "warn", "info"]

_VALID_CHARGE_TYPES = {
    "energy", "fixed", "fpa", "quarterly_adjustment",
    "surcharge", "meter_rent", "subsidy", "other",
}
_VALID_TAX_TYPES = {
    "gst", "electricity_duty", "income_tax", "municipal_tax", "other_tax",
}
_VALID_PROVIDERS = {"KE", "LESCO", "IESCO"}

# Number of scalar fields (used for null-overload check)
_SCALAR_FIELDS = [
    "provider", "tariff", "sanctioned_load_kw",
    "bill_month", "reading_date", "issue_date", "due_date",
    "previous_reading", "current_reading", "units_consumed",
    "total_charges", "total_taxes",  # 12 scalar fields
]


@dataclass
class Issue:
    severity: Severity
    field: str
    message: str

    def __str__(self) -> str:
        icon = {"error": "🔴", "warn": "⚠️", "info": "ℹ️"}[self.severity]
        return f"{icon} [{self.severity.upper()}] {self.field}: {self.message}"


def validate_level1(data: dict) -> list[Issue]:
    """
    Run all consistency checks from Section 7.6.

    Returns a list of Issue objects; empty list = clean.
    Never raises; never modifies data.
    """
    issues: list[Issue] = []

    def _add(severity: Severity, field_name: str, msg: str) -> None:
        issues.append(Issue(severity=severity, field=field_name, message=msg))

    # -----------------------------------------------------------------------
    # Required keys (all Section 3.3 keys must exist)
    # -----------------------------------------------------------------------
    required_keys = [
        "provider", "tariff", "sanctioned_load_kw",
        "bill_month", "reading_date", "issue_date", "due_date",
        "previous_reading", "current_reading", "units_consumed",
        "charges", "total_charges",
        "taxes", "total_taxes",
        "current_bill", "arrears",
        "payable_within_due_date", "payable_after_due_date",
    ]
    for key in required_keys:
        if key not in data:
            _add("error", key, f"Required key '{key}' is missing from Level 1 output.")

    # -----------------------------------------------------------------------
    # Enum validity
    # -----------------------------------------------------------------------
    if data.get("provider") not in _VALID_PROVIDERS | {None}:
        _add("error", "provider", f"Invalid provider value: {data.get('provider')!r}. Must be KE, LESCO, or IESCO.")

    for i, charge in enumerate(data.get("charges") or []):
        if not isinstance(charge, dict):
            _add("error", f"charges[{i}]", "Charge item is not a dict.")
            continue
        t = charge.get("type")
        if t not in _VALID_CHARGE_TYPES:
            _add("error", f"charges[{i}].type", f"Invalid charge type: {t!r}.")

    for i, tax in enumerate(data.get("taxes") or []):
        if not isinstance(tax, dict):
            _add("error", f"taxes[{i}]", "Tax item is not a dict.")
            continue
        t = tax.get("type")
        if t not in _VALID_TAX_TYPES:
            _add("error", f"taxes[{i}].type", f"Invalid tax type: {t!r}.")

    # -----------------------------------------------------------------------
    # Numeric helpers
    # -----------------------------------------------------------------------
    def _n(key: str) -> Optional[float]:
        """Get a numeric field; return None if missing/None/non-numeric."""
        v = data.get(key)
        if isinstance(v, (int, float)):
            return float(v)
        return None

    def _approx(a: float, b: float, tol: float = 1.0) -> bool:
        return abs(a - b) <= tol

    # -----------------------------------------------------------------------
    # Units vs readings
    # -----------------------------------------------------------------------
    prev = _n("previous_reading")
    curr = _n("current_reading")
    units = _n("units_consumed")
    if prev is not None and curr is not None and units is not None:
        calc_units = curr - prev
        if not _approx(calc_units, units, tol=1.0):
            _add(
                "warn",
                "units_consumed",
                f"current_reading ({curr}) − previous_reading ({prev}) = {calc_units:.2f}, "
                f"but units_consumed = {units}. "
                "(Billed units may legitimately differ due to corrections.)",
            )

    # -----------------------------------------------------------------------
    # Charges sum
    # -----------------------------------------------------------------------
    charges = data.get("charges") or []
    total_charges = _n("total_charges")
    if total_charges is not None and charges:
        charge_amounts = [c.get("amount") for c in charges if isinstance(c, dict) and isinstance(c.get("amount"), (int, float))]
        if charge_amounts:
            charges_sum = sum(charge_amounts)
            if not _approx(charges_sum, total_charges):
                _add(
                    "warn",
                    "total_charges",
                    f"sum(charges.amount) = {charges_sum:.2f} but total_charges = {total_charges}. "
                    f"Difference: {abs(charges_sum - total_charges):.2f}.",
                )

    # -----------------------------------------------------------------------
    # Taxes sum
    # -----------------------------------------------------------------------
    taxes = data.get("taxes") or []
    total_taxes = _n("total_taxes")
    if total_taxes is not None and taxes:
        tax_amounts = [t.get("amount") for t in taxes if isinstance(t, dict) and isinstance(t.get("amount"), (int, float))]
        if tax_amounts:
            taxes_sum = sum(tax_amounts)
            if not _approx(taxes_sum, total_taxes):
                _add(
                    "warn",
                    "total_taxes",
                    f"sum(taxes.amount) = {taxes_sum:.2f} but total_taxes = {total_taxes}. "
                    f"Difference: {abs(taxes_sum - total_taxes):.2f}.",
                )

    # -----------------------------------------------------------------------
    # Bill composition: total_charges + total_taxes ≈ current_bill
    # -----------------------------------------------------------------------
    current_bill = _n("current_bill")
    if total_charges is not None and total_taxes is not None and current_bill is not None:
        computed_bill = total_charges + total_taxes
        if not _approx(computed_bill, current_bill):
            _add(
                "warn",
                "current_bill",
                f"total_charges ({total_charges}) + total_taxes ({total_taxes}) = {computed_bill:.2f} "
                f"but current_bill = {current_bill}. Difference: {abs(computed_bill - current_bill):.2f}.",
            )

    # -----------------------------------------------------------------------
    # Payable sanity: payable_within ≈ current_bill + arrears (soft)
    # -----------------------------------------------------------------------
    payable_within = _n("payable_within_due_date")
    arrears = _n("arrears")
    if payable_within is not None and current_bill is not None:
        expected = current_bill + (arrears or 0)
        if not _approx(payable_within, expected, tol=5.0):
            _add(
                "info",
                "payable_within_due_date",
                f"payable_within ({payable_within}) ≈ current_bill + arrears ({expected:.2f}). "
                f"Difference {abs(payable_within - expected):.2f} — may include rounding or extra terms.",
            )

    # -----------------------------------------------------------------------
    # Late > on-time
    # -----------------------------------------------------------------------
    payable_after = _n("payable_after_due_date")
    if payable_within is not None and payable_after is not None:
        if payable_after < payable_within:
            _add(
                "warn",
                "payable_after_due_date",
                f"payable_after_due_date ({payable_after}) < payable_within_due_date ({payable_within}). "
                "After-due amount should be ≥ within-due amount.",
            )

    # -----------------------------------------------------------------------
    # Date order
    # -----------------------------------------------------------------------
    reading_date = data.get("reading_date")
    issue_date = data.get("issue_date")
    due_date = data.get("due_date")
    bill_month = data.get("bill_month")

    if reading_date and issue_date:
        if reading_date > issue_date:
            _add("warn", "reading_date", f"reading_date ({reading_date}) > issue_date ({issue_date}).")
    if issue_date and due_date:
        if issue_date >= due_date:
            _add("warn", "due_date", f"issue_date ({issue_date}) >= due_date ({due_date}).")
    if bill_month and issue_date:
        # bill_month should be within ±2 months of issue_date
        bm_year, bm_month = int(bill_month[:4]), int(bill_month[5:7])
        id_year, id_month = int(issue_date[:4]), int(issue_date[5:7])
        bm_ord = bm_year * 12 + bm_month
        id_ord = id_year * 12 + id_month
        if abs(bm_ord - id_ord) > 2:
            _add(
                "warn",
                "bill_month",
                f"bill_month ({bill_month}) is more than 2 months away from issue_date ({issue_date}).",
            )

    # -----------------------------------------------------------------------
    # Plausibility
    # -----------------------------------------------------------------------
    if units is not None and units < 0:
        _add("warn", "units_consumed", f"units_consumed ({units}) is negative.")
    sanc = _n("sanctioned_load_kw")
    if sanc is not None and sanc <= 0:
        _add("warn", "sanctioned_load_kw", f"sanctioned_load_kw ({sanc}) should be > 0.")

    # -----------------------------------------------------------------------
    # Null overload (> 6 of 12 scalar fields null on a bill with visible data)
    # -----------------------------------------------------------------------
    null_count = sum(1 for k in _SCALAR_FIELDS if data.get(k) is None)
    if null_count > 6:
        _add(
            "warn",
            "null_overload",
            f"{null_count} of {len(_SCALAR_FIELDS)} scalar fields are null. "
            "Consider a repair pass to re-read the bill.",
        )

    return issues


def count_errors(issues: list[Issue]) -> int:
    return sum(1 for i in issues if i.severity == "error")


def count_warns(issues: list[Issue]) -> int:
    return sum(1 for i in issues if i.severity == "warn")


def has_null_overload(issues: list[Issue]) -> bool:
    return any(i.field == "null_overload" for i in issues)
