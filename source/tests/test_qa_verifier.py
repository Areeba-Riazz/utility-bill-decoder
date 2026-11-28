"""
test_qa_verifier.py — Unit tests for Level 2 Q&A verification and fallbacks (Step 12 DoD).
Verifies:
- Ungrounded numbers are flagged
- Estimate questions without the word "estimate" are flagged
- Non-English / Urdu script characters are flagged
- Valid grounded answer passes
- Fallback answers are non-empty and grounded in Level 1 metrics
"""
import json
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from billdecoder.qa import (
    verify_answer,
    generate_fallback_answer,
    _collect_grounded_numbers,
)
from billdecoder.schemas import Level1, Facts
from billdecoder.metrics import compute_metrics


@pytest.fixture
def kesc_0008_data():
    gold_path = os.path.join(os.path.dirname(__file__), "../../data/gold/KESC_0008.json")
    with open(gold_path, "r", encoding="utf-8") as f:
        gold_data = json.load(f)
    level1 = Level1.model_validate(gold_data)
    metrics = compute_metrics(level1)
    computed = {"tax_share": 16.6, "units_above_200": 2}
    grounded = _collect_grounded_numbers(level1, None, metrics, computed)
    return level1, metrics, grounded


def test_valid_answer_passes(kesc_0008_data):
    level1, metrics, grounded = kesc_0008_data
    answer = (
        "Taxes and duties total PKR 569.62 out of your current bill of PKR 3,430.24, "
        "representing about 16.6% of the bill. The taxes include sales tax and electricity duty."
    )
    res = verify_answer(
        answer=answer,
        question_text="How much of my bill is taxes?",
        is_estimate=False,
        grounded_numbers=grounded,
    )
    assert res.is_valid
    assert len(res.issues) == 0


def test_ungrounded_number_flagged(kesc_0008_data):
    level1, metrics, grounded = kesc_0008_data
    # 98765.43 is completely ungrounded
    answer = "Your bill has an unusual surcharge of PKR 98,765.43 which is not on the bill."
    res = verify_answer(
        answer=answer,
        question_text="Why is my bill high?",
        is_estimate=False,
        grounded_numbers=grounded,
    )
    assert not res.is_valid
    assert any("Ungrounded number" in issue for issue in res.issues)


def test_estimate_without_wording_flagged(kesc_0008_data):
    level1, metrics, grounded = kesc_0008_data
    # is_estimate=True but answer lacks "estimate" or "estimated"
    answer = "If you use 20 more units, you will pay approximately PKR 300 more."
    res = verify_answer(
        answer=answer,
        question_text="If I use 20 more units, how much will I pay?",
        is_estimate=True,
        grounded_numbers=grounded,
    )
    assert not res.is_valid
    assert any("estimate" in issue.lower() for issue in res.issues)


def test_estimate_with_wording_passes(kesc_0008_data):
    level1, metrics, grounded = kesc_0008_data
    # 151 is grounded units_consumed
    answer = "Estimate: Using 20 more units will add approximately PKR 151 based on printed rates."
    res = verify_answer(
        answer=answer,
        question_text="If I use 20 more units, how much will I pay?",
        is_estimate=True,
        grounded_numbers=grounded,
    )
    assert res.is_valid


def test_urdu_script_flagged(kesc_0008_data):
    level1, metrics, grounded = kesc_0008_data
    answer = "آپ کا بل 3430 روپے ہے (Your bill is PKR 3,430)."
    res = verify_answer(
        answer=answer,
        question_text="How much is my bill?",
        is_estimate=False,
        grounded_numbers=grounded,
    )
    assert not res.is_valid
    assert any("Urdu" in issue or "non-English" in issue for issue in res.issues)


def test_fallback_never_empty(kesc_0008_data):
    level1, metrics, _ = kesc_0008_data
    fb1 = generate_fallback_answer("Q1", "How much of my bill is taxes?", level1, metrics)
    assert "569.62" in fb1
    assert "16.6%" in fb1
    assert len(fb1) > 20

    fb2 = generate_fallback_answer("Q2", "What is my cost per unit?", level1, metrics)
    assert "average cost per unit" in fb2.lower()
    assert len(fb2) > 20

    fb3 = generate_fallback_answer("Q3", "Explain something unreadable", level1, metrics)
    assert len(fb3) > 20
    assert "3,430.24" in fb3
