"""
test_validate.py — Unit tests for billdecoder.validate.
No network calls required.
"""
import os
import sys
import copy
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from billdecoder.validate import validate_level1, count_errors, count_warns, has_null_overload, Issue


# KESC_0008 gold data — should pass cleanly
GOLD = {
    "provider": "KE",
    "tariff": "A1-R",
    "sanctioned_load_kw": 3,
    "bill_month": "2026-04",
    "reading_date": "2026-04-03",
    "issue_date": "2026-04-07",
    "due_date": "2026-04-21",
    "previous_reading": 8819,
    "current_reading": 8970,
    "units_consumed": 151,
    "charges": [
        {"type": "fixed", "amount": 900},
        {"type": "energy", "amount": 1054},
        {"type": "energy", "amount": 663.51},
        {"type": "quarterly_adjustment", "amount": 52.91},
        {"type": "fpa", "amount": 125.27},
        {"type": "surcharge", "amount": 64.93},
    ],
    "total_charges": 2860.62,
    "taxes": [
        {"type": "electricity_duty", "amount": 29.41},
        {"type": "gst", "amount": 520.21},
        {"type": "municipal_tax", "amount": 20},
    ],
    "total_taxes": 569.62,
    "current_bill": 3430.24,
    "arrears": -0.53,
    "payable_within_due_date": 3430,
    "payable_after_due_date": 3716,
}


class TestGoldPasses:
    def test_gold_no_errors(self):
        issues = validate_level1(GOLD)
        errors = count_errors(issues)
        assert errors == 0, f"Gold should have 0 errors; got: {[str(i) for i in issues if i.severity=='error']}"

    def test_gold_no_critical_warnings(self):
        issues = validate_level1(GOLD)
        # The payable sanity check may fire (info level) — that's acceptable
        warns = [i for i in issues if i.severity == "warn"]
        assert len(warns) == 0, f"Gold should have 0 warnings; got: {[str(i) for i in warns]}"

    def test_gold_charges_verify(self):
        """900+1054+663.51+52.91+125.27+64.93 = 2860.62 ✓ — no charge-sum warning."""
        issues = validate_level1(GOLD)
        assert not any(i.field == "total_charges" for i in issues)

    def test_gold_taxes_verify(self):
        """29.41+520.21+20 = 569.62 ✓ — no tax-sum warning."""
        issues = validate_level1(GOLD)
        assert not any(i.field == "total_taxes" for i in issues)


class TestMutatedGold:
    def _mutate(self, **overrides):
        d = copy.deepcopy(GOLD)
        d.update(overrides)
        return d

    def test_invalid_provider_error(self):
        issues = validate_level1(self._mutate(provider="WAPDA"))
        assert count_errors(issues) > 0
        assert any(i.field == "provider" for i in issues if i.severity == "error")

    def test_invalid_charge_type_error(self):
        data = copy.deepcopy(GOLD)
        data["charges"][0]["type"] = "random_type"
        issues = validate_level1(data)
        assert count_errors(issues) > 0

    def test_invalid_tax_type_error(self):
        data = copy.deepcopy(GOLD)
        data["taxes"][0]["type"] = "bad_tax"
        issues = validate_level1(data)
        assert count_errors(issues) > 0

    def test_mismatched_units_warn(self):
        # current - prev = 151, but say units_consumed = 200
        issues = validate_level1(self._mutate(units_consumed=200))
        assert any(i.field == "units_consumed" for i in issues if i.severity == "warn")

    def test_charges_sum_mismatch_warn(self):
        # total_charges set wrong
        issues = validate_level1(self._mutate(total_charges=1000))
        assert any(i.field == "total_charges" for i in issues if i.severity == "warn")

    def test_taxes_sum_mismatch_warn(self):
        issues = validate_level1(self._mutate(total_taxes=100))
        assert any(i.field == "total_taxes" for i in issues if i.severity == "warn")

    def test_bill_composition_mismatch_warn(self):
        issues = validate_level1(self._mutate(current_bill=9999))
        assert any(i.field == "current_bill" for i in issues if i.severity == "warn")

    def test_late_less_than_ontime_warn(self):
        # payable_after < payable_within
        issues = validate_level1(self._mutate(payable_after_due_date=100))
        assert any(i.field == "payable_after_due_date" for i in issues if i.severity == "warn")

    def test_date_order_violation_warn(self):
        # reading_date > issue_date
        issues = validate_level1(self._mutate(reading_date="2026-04-09"))
        assert any(i.field == "reading_date" for i in issues if i.severity == "warn")

    def test_negative_units_warn(self):
        issues = validate_level1(self._mutate(units_consumed=-5))
        assert any(i.field == "units_consumed" for i in issues if i.severity == "warn")

    def test_missing_required_key_error(self):
        data = copy.deepcopy(GOLD)
        del data["current_bill"]
        issues = validate_level1(data)
        assert count_errors(issues) > 0
        assert any(i.field == "current_bill" for i in issues if i.severity == "error")

    def test_null_overload_triggers_warn(self):
        # Put > 6 scalar fields as null
        data = copy.deepcopy(GOLD)
        for f in ["tariff", "sanctioned_load_kw", "reading_date", "issue_date",
                  "due_date", "previous_reading", "current_reading"]:
            data[f] = None
        issues = validate_level1(data)
        assert has_null_overload(issues)
