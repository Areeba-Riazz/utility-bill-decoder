"""
metrics.py — Precomputed derived metrics for Level 2 Q&A (Stage S6).
Pure code; never calls the LLM.

Computes:
- tax_share_pct: total_taxes / current_bill * 100
- avg_cost_per_unit: current_bill / units_consumed
- energy_cost_per_unit: sum(energy charges) / units_consumed
- fixed_share_pct, energy_share_pct, fpa_share_pct
- late_fee: payable_after_due_date - payable_within_due_date (+ late_fee_pct)
- days_issue_to_due: days between issue_date and due_date
- history_stats: count, mean, max, min, current_vs_avg_pct, count_above(threshold)
- slab_rates: marginal rates extracted from printed line items
- bill_vs_previous_bill: difference from previous billing history entry
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Optional

from billdecoder.schemas import Facts, Level1


@dataclass
class HistoryStats:
    n_months: int = 0
    avg_units: Optional[float] = None
    max_units: Optional[float] = None
    max_month: Optional[str] = None
    min_units: Optional[float] = None
    min_month: Optional[str] = None
    current_vs_avg_pct: Optional[float] = None
    current_vs_previous_month_units: Optional[float] = None
    months_data: list[dict[str, Any]] = field(default_factory=list)

    def count_above(self, threshold: float, include_current: bool = False, current_units: Optional[float] = None) -> int:
        """Count how many history months had usage strictly above `threshold`."""
        cnt = sum(1 for m in self.months_data if m.get("units") is not None and m["units"] > threshold)
        return cnt


@dataclass
class DerivedMetrics:
    tax_share_pct: Optional[float] = None
    tax_share_note: Optional[str] = None
    avg_cost_per_unit: Optional[float] = None
    energy_cost_per_unit: Optional[float] = None
    fixed_share_pct: Optional[float] = None
    energy_share_pct: Optional[float] = None
    fpa_share_pct: Optional[float] = None
    late_fee: Optional[float] = None
    late_fee_pct: Optional[float] = None
    days_issue_to_due: Optional[int] = None
    history_stats: HistoryStats = field(default_factory=HistoryStats)
    slab_rates: list[dict[str, Any]] = field(default_factory=list)
    bill_vs_previous_bill: Optional[float] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert metrics to a flat/nested dictionary for safecalc evaluator."""
        return asdict(self)


def compute_metrics(level1: Level1, facts: Optional[Facts] = None) -> DerivedMetrics:
    """Compute all derived metrics from Level 1 data and optional Facts."""
    m = DerivedMetrics()

    # 1. Tax share percentage
    taxes_amount: Optional[float] = None
    tax_note: Optional[str] = None
    if level1.total_taxes is not None:
        taxes_amount = level1.total_taxes
    elif level1.taxes:
        taxes_amount = sum(t.amount for t in level1.taxes if t.amount is not None)
        tax_note = "sum of tax lines"

    if taxes_amount is not None and level1.current_bill and level1.current_bill > 0:
        m.tax_share_pct = round((taxes_amount / level1.current_bill) * 100.0, 2)
        m.tax_share_note = tax_note

    # 2. Average cost per unit and energy cost per unit
    units = level1.units_consumed
    if units and units > 0:
        if level1.current_bill is not None:
            m.avg_cost_per_unit = round(level1.current_bill / units, 2)

        energy_total = sum(c.amount for c in level1.charges if c.type == "energy" and c.amount is not None)
        if energy_total > 0:
            m.energy_cost_per_unit = round(energy_total / units, 2)

    # 3. Share of charges: fixed, energy, fpa
    if level1.current_bill and level1.current_bill > 0:
        fixed_sum = sum(c.amount for c in level1.charges if c.type == "fixed" and c.amount is not None)
        if fixed_sum > 0:
            m.fixed_share_pct = round((fixed_sum / level1.current_bill) * 100.0, 2)

        energy_sum = sum(c.amount for c in level1.charges if c.type == "energy" and c.amount is not None)
        if energy_sum > 0:
            m.energy_share_pct = round((energy_sum / level1.current_bill) * 100.0, 2)

        fpa_sum = sum(c.amount for c in level1.charges if c.type == "fpa" and c.amount is not None)
        if fpa_sum > 0:
            m.fpa_share_pct = round((fpa_sum / level1.current_bill) * 100.0, 2)

    # 4. Late payment fee delta & pct
    if level1.payable_after_due_date is not None and level1.payable_within_due_date is not None:
        delta = level1.payable_after_due_date - level1.payable_within_due_date
        m.late_fee = round(delta, 2)
        if level1.payable_within_due_date > 0:
            m.late_fee_pct = round((delta / level1.payable_within_due_date) * 100.0, 2)

    # 5. Days from issue to due date
    if level1.issue_date and level1.due_date:
        try:
            d_issue = datetime.strptime(level1.issue_date, "%Y-%m-%d").date()
            d_due = datetime.strptime(level1.due_date, "%Y-%m-%d").date()
            m.days_issue_to_due = (d_due - d_issue).days
        except Exception:
            m.days_issue_to_due = None

    # 6. History stats
    if facts and facts.usage_history:
        valid_entries = [
            {"month": e.month or e.label or f"month_{i+1}", "units": e.units}
            for i, e in enumerate(facts.usage_history)
            if e.units is not None
        ]
        if valid_entries:
            hs = HistoryStats()
            hs.n_months = len(valid_entries)
            hs.months_data = valid_entries
            all_units = [e["units"] for e in valid_entries]
            hs.avg_units = round(sum(all_units) / len(all_units), 1)

            # Max
            max_val = max(all_units)
            hs.max_units = max_val
            for e in valid_entries:
                if e["units"] == max_val:
                    hs.max_month = e["month"]
                    break

            # Min
            min_val = min(all_units)
            hs.min_units = min_val
            for e in valid_entries:
                if e["units"] == min_val:
                    hs.min_month = e["month"]
                    break

            # Current vs average
            if level1.units_consumed is not None and hs.avg_units > 0:
                diff_pct = ((level1.units_consumed - hs.avg_units) / hs.avg_units) * 100.0
                hs.current_vs_avg_pct = round(diff_pct, 1)

            # Current vs previous month
            if len(valid_entries) >= 2:
                # If current month is the last bar, prev is -2, else -1
                prev_u = valid_entries[-2]["units"] if len(valid_entries) > 1 else None
                if level1.units_consumed is not None and prev_u is not None:
                    hs.current_vs_previous_month_units = round(level1.units_consumed - prev_u, 1)

            m.history_stats = hs

    # 7. Slab rates from line items
    if facts and facts.line_items:
        slabs = []
        for li in facts.line_items:
            if li.rate is not None and li.rate > 0:
                slabs.append({
                    "label": li.label,
                    "units": li.units,
                    "rate": li.rate,
                    "amount": li.amount,
                })
        m.slab_rates = slabs

    # 8. Bill vs previous bill from billing_history
    if facts and facts.billing_history and len(facts.billing_history) >= 2:
        prev_bill = facts.billing_history[-2].billed_amount or facts.billing_history[-2].payment
        if level1.current_bill is not None and prev_bill is not None:
            m.bill_vs_previous_bill = round(level1.current_bill - prev_bill, 2)

    return m
