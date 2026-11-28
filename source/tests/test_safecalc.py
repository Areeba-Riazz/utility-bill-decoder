"""
test_safecalc.py — Unit tests for safecalc and metrics (Step 11 DoD).
Verifies:
- Evaluation of safe arithmetic and math operations
- Whitelisted builtins (sum, min, max, round, mean, count_if)
- List comprehension over provided lists
- Injection attempts (__import__, attribute access, lambdas, open) are rejected
- Exponent and length caps
- DoD check: KESC_0008 tax share ≈ 16.6% and months above 200 = 2
"""
import json
import os
import sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from billdecoder.safecalc import (
    evaluate_expression,
    evaluate_plan,
    SecurityViolationError,
    EvaluationError,
)
from billdecoder.schemas import Level1, Facts, UsageHistoryEntry, QAPlanItem, CalcExpression
from billdecoder.metrics import compute_metrics


class TestBasicArithmetic:
    def test_simple_addition(self):
        assert evaluate_expression("10 + 20", {}) == 30

    def test_variable_lookup(self):
        vars_dict = {"current_bill": 3430.24, "total_taxes": 569.62}
        res = evaluate_expression("round((total_taxes / current_bill) * 100, 1)", vars_dict)
        assert res == 16.6

    def test_floor_div_and_mod(self):
        assert evaluate_expression("10 // 3", {}) == 3
        assert evaluate_expression("10 % 3", {}) == 1

    def test_subscript(self):
        vars_dict = {"nums": [10, 20, 30]}
        assert evaluate_expression("nums[1]", vars_dict) == 20

    def test_slice(self):
        vars_dict = {"nums": [10, 20, 30, 40]}
        assert evaluate_expression("nums[1:3]", vars_dict) == [20, 30]


class TestWhitelistedBuiltins:
    def test_sum_min_max(self):
        assert evaluate_expression("sum([1, 2, 3])", {}) == 6
        assert evaluate_expression("min([5, 2, 8])", {}) == 2
        assert evaluate_expression("max([5, 2, 8])", {}) == 8

    def test_mean(self):
        assert evaluate_expression("mean([10, 20, 30])", {}) == 20.0

    def test_count_if(self):
        assert evaluate_expression("count_if([True, False, True])", {}) == 2

    def test_list_comprehension(self):
        vars_dict = {"history": [150, 239, 203, 180, 110]}
        # count months above 200
        expr = "len([u for u in history if u > 200])"
        assert evaluate_expression(expr, vars_dict) == 2


class TestSecurityInjections:
    def test_reject_import(self):
        with pytest.raises(SecurityViolationError):
            evaluate_expression("__import__('os').system('dir')", {})

    def test_reject_attribute_access(self):
        with pytest.raises(SecurityViolationError):
            evaluate_expression("().__class__.__base__", {})

    def test_reject_open(self):
        with pytest.raises(SecurityViolationError):
            evaluate_expression("open('secret.txt')", {})

    def test_reject_dunder(self):
        with pytest.raises(SecurityViolationError):
            evaluate_expression("__name__", {})

    def test_reject_excessive_exponent(self):
        with pytest.raises(SecurityViolationError):
            evaluate_expression("2 ** 1000", {})

    def test_reject_excessive_length(self):
        long_expr = "1 + " * 150 + "1"
        with pytest.raises(SecurityViolationError):
            evaluate_expression(long_expr, {})


class TestStep11DoD:
    def test_kesc_0008_metrics_and_calc(self):
        """DoD: KESC_0008 -> tax share ≈ 16.6%; months above 200 = 2."""
        gold_path = os.path.join(os.path.dirname(__file__), "../../data/gold/KESC_0008.json")
        with open(gold_path, "r", encoding="utf-8") as f:
            gold_data = json.load(f)
        level1 = Level1.model_validate(gold_data)

        # Build sample facts for KESC_0008 including the 239 and 203 months
        facts = Facts(
            usage_history=[
                UsageHistoryEntry(month="2025-04", units=140),
                UsageHistoryEntry(month="2025-05", units=170),
                UsageHistoryEntry(month="2025-06", units=190),
                UsageHistoryEntry(month="2025-07", units=239),  # > 200
                UsageHistoryEntry(month="2025-08", units=203),  # > 200
                UsageHistoryEntry(month="2025-09", units=180),
                UsageHistoryEntry(month="2025-10", units=150),
                UsageHistoryEntry(month="2025-11", units=120),
                UsageHistoryEntry(month="2025-12", units=110),
                UsageHistoryEntry(month="2026-01", units=105),
                UsageHistoryEntry(month="2026-02", units=115),
                UsageHistoryEntry(month="2026-03", units=130),
                UsageHistoryEntry(month="2026-04", units=151),  # current month
            ]
        )

        metrics = compute_metrics(level1, facts)
        # 1. Tax share
        assert metrics.tax_share_pct is not None
        assert abs(metrics.tax_share_pct - 16.6) < 0.2

        # 2. Months above 200 in history (excluding current month 151)
        prev_months = [e.units for e in facts.usage_history[:-1]]
        above_200 = metrics.history_stats.count_above(200)
        assert above_200 == 2

        # 3. Test evaluate_plan with QAPlanItem
        plan_item = QAPlanItem(
            question_id="Q1",
            interpretation="Tax share calculation",
            calculations=[
                CalcExpression(name="tax_share", expression="round((total_taxes / current_bill) * 100, 1)", description="tax pct"),
                CalcExpression(name="months_over_200", expression="len([u for u in prev_units if u > 200])", description="count over 200"),
            ]
        )
        vars_dict = {
            "total_taxes": level1.total_taxes,
            "current_bill": level1.current_bill,
            "prev_units": prev_months,
        }
        computed = evaluate_plan(plan_item, vars_dict)
        assert computed["tax_share"] == 16.6
        assert computed["months_over_200"] == 2
