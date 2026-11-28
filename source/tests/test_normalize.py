"""
test_normalize.py — Unit tests for billdecoder.normalize.
No network calls required.
"""
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from billdecoder.normalize import (
    to_number, to_date, to_month,
    normalize_provider, normalize_charge_type, normalize_tax_type,
    normalize_level1, int_if_whole,
)


class TestToNumber:
    def test_none_returns_none(self):
        assert to_number(None) is None

    def test_empty_string_returns_none(self):
        assert to_number("") is None

    def test_dash_returns_none(self):
        assert to_number("-") is None

    def test_na_returns_none(self):
        assert to_number("N/A") is None

    def test_plain_int(self):
        assert to_number(900) == 900.0

    def test_plain_float(self):
        assert to_number(3430.24) == pytest.approx(3430.24)

    def test_string_with_commas(self):
        assert to_number("19,964") == 19964.0

    def test_rs_prefix(self):
        assert to_number("Rs. 19,964") == 19964.0

    def test_pkr_prefix(self):
        assert to_number("PKR 3,430") == 3430.0

    def test_cr_suffix_negative(self):
        assert to_number("38209CR") == -38209.0

    def test_cr_prefix_negative(self):
        assert to_number("CR 38209") == -38209.0

    def test_cr_suffix_case_insensitive(self):
        assert to_number("38209Cr") == -38209.0

    def test_cr_small_decimal(self):
        assert to_number("0.53CR") == pytest.approx(-0.53)

    def test_accounting_parentheses_negative(self):
        assert to_number("(123.4)") == pytest.approx(-123.4)

    def test_dr_suffix_positive(self):
        assert to_number("500DR") == 500.0

    def test_zero_returns_zero(self):
        assert to_number(0) == 0.0

    def test_zero_string(self):
        assert to_number("0") == 0.0

    def test_decimal_number(self):
        assert to_number("2860.62") == pytest.approx(2860.62)

    def test_integer_type(self):
        assert to_number(151) == 151.0


class TestToDate:
    def test_iso_passthrough(self):
        assert to_date("2026-09-22") == "2026-09-22"

    def test_ordinal_sep_month_year(self):
        assert to_date("22nd Sep 2026") == "2026-09-22"

    def test_short_sep_dash(self):
        assert to_date("22-Sep-26") == "2026-09-22"

    def test_numeric_ddmmyyyy(self):
        assert to_date("22/09/2026") == "2026-09-22"

    def test_numeric_ddmmyyyy_dash(self):
        assert to_date("03-04-2026") == "2026-04-03"

    def test_month_name_full(self):
        assert to_date("3 April 2026") == "2026-04-03"

    def test_none_returns_none(self):
        assert to_date(None) is None

    def test_empty_returns_none(self):
        assert to_date("") is None

    def test_invalid_returns_none(self):
        assert to_date("not-a-date") is None

    def test_apr_abbreviation(self):
        assert to_date("07 Apr 2026") == "2026-04-07"


class TestToMonth:
    def test_iso_passthrough(self):
        assert to_month("2026-03") == "2026-03"

    def test_mar_2026(self):
        assert to_month("MAR 2026") == "2026-03"

    def test_mar_dash_26(self):
        assert to_month("Mar-26") == "2026-03"

    def test_slash_format(self):
        assert to_month("03/2026") == "2026-03"

    def test_full_month_name(self):
        assert to_month("April 2026") == "2026-04"

    def test_none_returns_none(self):
        assert to_month(None) is None

    def test_invalid_returns_none(self):
        assert to_month("not-a-month") is None


class TestNormalizeProvider:
    def test_ke(self):
        assert normalize_provider("KE") == "KE"

    def test_kelectric(self):
        assert normalize_provider("K-Electric") == "KE"

    def test_kesc(self):
        assert normalize_provider("KESC") == "KE"

    def test_lesco(self):
        assert normalize_provider("LESCO") == "LESCO"

    def test_iesco(self):
        assert normalize_provider("IESCO") == "IESCO"

    def test_fallback_from_bill_id_kesc(self):
        assert normalize_provider(None, bill_id_hint="KESC_0008") == "KE"

    def test_fallback_from_bill_id_lesco(self):
        assert normalize_provider(None, bill_id_hint="LESCO_0005") == "LESCO"

    def test_fallback_from_bill_id_iesco(self):
        assert normalize_provider(None, bill_id_hint="IESCO_0004") == "IESCO"

    def test_unknown_returns_none(self):
        assert normalize_provider("UNKNOWN_UTILITY") is None


class TestNormalizeChargeType:
    def test_energy(self):
        assert normalize_charge_type("Variable Upto 100 Units") == "energy"

    def test_energy_cost_of_electricity(self):
        assert normalize_charge_type("Cost of Electricity") == "energy"

    def test_fixed(self):
        assert normalize_charge_type("Fixed Charges") == "fixed"

    def test_fpa(self):
        assert normalize_charge_type("FPA") == "fpa"

    def test_fca(self):
        assert normalize_charge_type("FCA Fuel Charge Adjustment") == "fpa"

    def test_qta(self):
        assert normalize_charge_type("QTA") == "quarterly_adjustment"

    def test_surcharge(self):
        assert normalize_charge_type("Additional Surcharge (PHL)") == "surcharge"

    def test_meter_rent(self):
        assert normalize_charge_type("Meter Rent") == "meter_rent"

    def test_service_rent(self):
        assert normalize_charge_type("Service Rent") == "meter_rent"

    def test_subsidy(self):
        assert normalize_charge_type("Government Subsidy") == "subsidy"

    def test_unknown_other(self):
        assert normalize_charge_type("Miscellaneous XYZ charge") == "other"


class TestNormalizeTaxType:
    def test_gst(self):
        assert normalize_tax_type("GST") == "gst"

    def test_gst_on_fpa(self):
        assert normalize_tax_type("GST on FPA") == "gst"

    def test_electricity_duty(self):
        assert normalize_tax_type("Electricity Duty") == "electricity_duty"

    def test_ed(self):
        assert normalize_tax_type("ED") == "electricity_duty"

    def test_income_tax(self):
        assert normalize_tax_type("Income Tax") == "income_tax"

    def test_municipal_muct(self):
        assert normalize_tax_type("KE MUCT (KMC)") == "municipal_tax"

    def test_tv_fee(self):
        assert normalize_tax_type("TV Fee") == "other_tax"

    def test_extra_tax(self):
        assert normalize_tax_type("Extra Tax") == "other_tax"


class TestNormalizeLevel1:
    """Integration: run full normalize_level1 on the KESC_0008 gold data."""

    _GOLD_RAW = {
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

    def test_gold_passes_without_changes(self):
        out = normalize_level1(self._GOLD_RAW, bill_id="KESC_0008")
        assert out["provider"] == "KE"
        assert out["tariff"] == "A1-R"
        assert out["units_consumed"] == 151.0
        assert len(out["charges"]) == 6
        assert len(out["taxes"]) == 3
        assert out["arrears"] == pytest.approx(-0.53)

    def test_cr_suffix_in_arrears(self):
        raw = {**self._GOLD_RAW, "arrears": "0.53CR"}
        out = normalize_level1(raw, bill_id="KESC_0008")
        assert out["arrears"] == pytest.approx(-0.53)

    def test_zero_charges_dropped(self):
        raw = {**self._GOLD_RAW, "charges": [{"type": "fixed", "amount": 0}]}
        out = normalize_level1(raw)
        assert out["charges"] == []

    def test_subsidy_forced_negative(self):
        raw = {**self._GOLD_RAW, "charges": [{"type": "subsidy", "amount": 500}]}
        out = normalize_level1(raw)
        assert out["charges"][0]["amount"] == -500

    def test_key_order(self):
        out = normalize_level1(self._GOLD_RAW)
        keys = list(out.keys())
        assert keys[0] == "provider"
        assert keys[-1] == "payable_after_due_date"

    def test_int_if_whole(self):
        assert int_if_whole(900.0) == 900
        assert isinstance(int_if_whole(900.0), int)
        assert int_if_whole(663.51) == pytest.approx(663.51)
        assert int_if_whole(None) is None
