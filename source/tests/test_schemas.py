"""
test_schemas.py — Unit tests for billdecoder.schemas (Step 3 DoD).
Validates that:
- KESC_0008 gold JSON validates cleanly into Level1
- Extra keys are rejected in final Level1 (extra="forbid")
- Facts, QAPlanItem, QAAnswerItem schemas behave as expected
"""
import json
import os
import sys
import pytest
from pydantic import ValidationError

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from billdecoder.schemas import (
    Level1,
    Level1LLM,
    Facts,
    UsageHistoryEntry,
    BillingHistoryEntry,
    LineItem,
    PercentSplit,
    QAPlanItem,
    QAAnswerItem,
    QAAnswers,
)


def test_kesc_0008_gold_validates():
    """Verify that the official gold KESC_0008 JSON validates against Level1."""
    gold_path = os.path.join(os.path.dirname(__file__), "../../data/gold/KESC_0008.json")
    assert os.path.exists(gold_path), f"Gold file missing at {gold_path}"
    with open(gold_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Validate against strict Level1 model
    obj = Level1.model_validate(data)
    assert obj.provider == "KE"
    assert obj.tariff == "A1-R"
    assert obj.sanctioned_load_kw == 3
    assert obj.bill_month == "2026-04"
    assert obj.units_consumed == 151
    assert obj.total_charges == 2860.62
    assert obj.total_taxes == 569.62
    assert obj.current_bill == 3430.24
    assert obj.arrears == -0.53
    assert obj.payable_within_due_date == 3430
    assert obj.payable_after_due_date == 3716
    assert len(obj.charges) == 6
    assert len(obj.taxes) == 3


def test_level1_extra_keys_rejected():
    """Verify that extra keys are rejected in final strict Level1 model."""
    gold_path = os.path.join(os.path.dirname(__file__), "../../data/gold/KESC_0008.json")
    with open(gold_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    bad_data = dict(data)
    bad_data["unknown_extra_field"] = "unexpected"

    with pytest.raises(ValidationError) as exc_info:
        Level1.model_validate(bad_data)
    assert "extra_forbidden" in str(exc_info.value)


def test_level1_llm_lenient_extra_keys_allowed():
    """Level1LLM allows extra keys because it is normalized afterwards."""
    data = {"provider": "KE", "unknown_field": "ok_here"}
    obj = Level1LLM.model_validate(data)
    assert obj.provider == "KE"


def test_facts_schema():
    """Verify Facts schema instantiation and defaults."""
    facts = Facts(
        usage_history=[UsageHistoryEntry(month="2025-07", label="Jul-25", units=239)],
        percent_split=PercentSplit(energy_or_charges_pct=83.39, taxes_pct=16.61),
        line_items=[LineItem(section="charges", label="Variable Upto 100 Units", units=100, rate=10.54, amount=1054.0)],
    )
    assert len(facts.usage_history) == 1
    assert facts.usage_history[0].units == 239
    assert facts.percent_split.energy_or_charges_pct == 83.39
    assert facts.line_items[0].rate == 10.54


def test_qa_schemas():
    """Verify QAPlanItem and QAAnswerItem schema validation."""
    plan = QAPlanItem(
        question_id="Q1",
        interpretation="Customer asks for tax share.",
        answerable_from_bill=True,
        is_estimate=False,
    )
    assert plan.question_id == "Q1"

    ans = QAAnswerItem(
        question_id="Q1",
        answer="Taxes total PKR 569.62, representing 16.6% of your bill.",
    )
    assert ans.question_id == "Q1"
    assert "569.62" in ans.answer
