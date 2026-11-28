"""
schemas.py — Pydantic v2 models for all pipeline stages.

Level1:       The structured output for a single bill (Level 1 extraction).
Facts:        Extra bill content extracted for Level 2 Q&A.
QAPlanItem:   One question's interpretation + calculation plan.
QAAnswerItem: One question's final English answer.
"""
from __future__ import annotations

from typing import Annotated, Any, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# Shared charge / tax item types
# ---------------------------------------------------------------------------

ChargeType = Literal[
    "energy",
    "fixed",
    "fpa",
    "quarterly_adjustment",
    "surcharge",
    "meter_rent",
    "subsidy",
    "other",
]

TaxType = Literal[
    "gst",
    "electricity_duty",
    "income_tax",
    "municipal_tax",
    "other_tax",
]


class ChargeItem(BaseModel):
    type: ChargeType
    amount: float


class TaxItem(BaseModel):
    type: TaxType
    amount: float


# ---------------------------------------------------------------------------
# Level 1 — LLM response model (lenient; normalized afterwards)
# ---------------------------------------------------------------------------

class Level1LLM(BaseModel):
    """Lenient model accepted from the LLM; normalization tightens it."""
    model_config = ConfigDict(extra="ignore")

    provider: Optional[str] = None
    tariff: Optional[str] = None
    sanctioned_load_kw: Optional[float] = None
    bill_month: Optional[str] = None
    reading_date: Optional[str] = None
    issue_date: Optional[str] = None
    due_date: Optional[str] = None
    previous_reading: Optional[float] = None
    current_reading: Optional[float] = None
    units_consumed: Optional[float] = None
    charges: list[dict] = Field(default_factory=list)
    total_charges: Optional[float] = None
    taxes: list[dict] = Field(default_factory=list)
    total_taxes: Optional[float] = None
    current_bill: Optional[float] = None
    arrears: Optional[float] = None
    payable_within_due_date: Optional[float] = None
    payable_after_due_date: Optional[float] = None


# ---------------------------------------------------------------------------
# Level 1 — Final validated output model (strict)
# ---------------------------------------------------------------------------

class Level1(BaseModel):
    """Final output model with strict enum validation and no extra keys."""
    model_config = ConfigDict(extra="forbid")

    provider: Optional[Literal["KE", "LESCO", "IESCO"]] = None
    tariff: Optional[str] = None
    sanctioned_load_kw: Optional[float] = None
    bill_month: Optional[str] = None           # YYYY-MM
    reading_date: Optional[str] = None         # YYYY-MM-DD
    issue_date: Optional[str] = None           # YYYY-MM-DD
    due_date: Optional[str] = None             # YYYY-MM-DD
    previous_reading: Optional[float] = None
    current_reading: Optional[float] = None
    units_consumed: Optional[float] = None
    charges: list[ChargeItem] = Field(default_factory=list)
    total_charges: Optional[float] = None
    taxes: list[TaxItem] = Field(default_factory=list)
    total_taxes: Optional[float] = None
    current_bill: Optional[float] = None
    arrears: Optional[float] = None
    payable_within_due_date: Optional[float] = None
    payable_after_due_date: Optional[float] = None

    def to_ordered_dict(self) -> dict:
        """Return dict with keys in the exact order specified by Section 3.3."""
        d = self.model_dump()
        key_order = [
            "provider", "tariff", "sanctioned_load_kw",
            "bill_month", "reading_date", "issue_date", "due_date",
            "previous_reading", "current_reading", "units_consumed",
            "charges", "total_charges",
            "taxes", "total_taxes",
            "current_bill", "arrears",
            "payable_within_due_date", "payable_after_due_date",
        ]
        return {k: d[k] for k in key_order}


# ---------------------------------------------------------------------------
# Facts — Extra bill content for Level 2
# ---------------------------------------------------------------------------

class UsageHistoryEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    month: Optional[str] = None        # YYYY-MM
    label: Optional[str] = None        # e.g. "Apr-25"
    units: Optional[float] = None


class BillingHistoryEntry(BaseModel):
    model_config = ConfigDict(extra="ignore")
    month: Optional[str] = None
    billed_amount: Optional[float] = None
    pay_date: Optional[str] = None     # YYYY-MM-DD
    payment: Optional[float] = None


class LineItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    section: Optional[Literal["charges", "taxes", "balance", "other"]] = None
    label: str
    units: Optional[float] = None
    rate: Optional[float] = None
    amount: Optional[float] = None


class PercentSplit(BaseModel):
    model_config = ConfigDict(extra="ignore")
    energy_or_charges_pct: Optional[float] = None
    taxes_pct: Optional[float] = None

    @model_validator(mode="before")
    @classmethod
    def parse_split(cls, data: Any) -> Any:
        if isinstance(data, str):
            import re
            nums = re.findall(r"(\d+(?:\.\d+)?)", data)
            if len(nums) >= 2:
                return {"energy_or_charges_pct": float(nums[0]), "taxes_pct": float(nums[1])}
            elif len(nums) == 1:
                return {"energy_or_charges_pct": float(nums[0]), "taxes_pct": None}
            return {}
        if isinstance(data, dict):
            e_pct = data.get("energy_or_charges_pct") or data.get("energy_pct") or data.get("charges_pct") or data.get("energy")
            t_pct = data.get("taxes_pct") or data.get("tax_pct") or data.get("taxes")
            res = dict(data)
            if e_pct is not None:
                res["energy_or_charges_pct"] = e_pct
            if t_pct is not None:
                res["taxes_pct"] = t_pct
            return res
        return data


class LatePaymentLine(BaseModel):
    model_config = ConfigDict(extra="ignore")
    label: str
    amount: Optional[float] = None


class BalanceLine(BaseModel):
    model_config = ConfigDict(extra="ignore")
    label: str
    amount: Optional[float] = None


class Facts(BaseModel):
    """Extra bill facts extracted for Level 2 Q&A."""
    model_config = ConfigDict(extra="ignore")

    usage_history: list[UsageHistoryEntry] = Field(default_factory=list)
    billing_history: list[BillingHistoryEntry] = Field(default_factory=list)
    line_items: list[LineItem] = Field(default_factory=list)
    percent_split: Optional[PercentSplit] = None
    late_payment_lines: list[LatePaymentLine] = Field(default_factory=list)
    balance_lines: list[BalanceLine] = Field(default_factory=list)
    message_board: Optional[str] = None
    max_demand_kw: Optional[float] = None
    connected_load_kw: Optional[float] = None
    number_of_months: Optional[int] = None
    bill_charge_mode: Optional[str] = None
    unreadable_or_covered: list[str] = Field(default_factory=list)

    @field_validator("percent_split", mode="before")
    @classmethod
    def validate_percent_split(cls, v: Any) -> Any:
        if isinstance(v, str):
            import re
            nums = re.findall(r"(\d+(?:\.\d+)?)", v)
            if len(nums) >= 2:
                return {"energy_or_charges_pct": float(nums[0]), "taxes_pct": float(nums[1])}
            elif len(nums) == 1:
                return {"energy_or_charges_pct": float(nums[0]), "taxes_pct": None}
            return None
        return v


# ---------------------------------------------------------------------------
# Q&A Plan — per question interpretation + calculation plan
# ---------------------------------------------------------------------------

class CalcExpression(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str
    expression: str
    description: str


class QAPlanItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    question_id: str
    interpretation: str
    answerable_from_bill: bool = True
    missing_info: Optional[str] = None
    is_estimate: bool = False
    calculations: list[CalcExpression] = Field(default_factory=list)


class QAPlan(BaseModel):
    model_config = ConfigDict(extra="ignore")
    items: list[QAPlanItem]

    @model_validator(mode="before")
    @classmethod
    def wrap_list(cls, data: Any) -> Any:
        if isinstance(data, list):
            return {"items": data}
        if isinstance(data, dict) and "items" not in data:
            for k in ("qa_plans", "plans", "plan", "items_list"):
                if k in data and isinstance(data[k], list):
                    return {"items": data[k]}
        return data


# ---------------------------------------------------------------------------
# Q&A Answer — final English answers
# ---------------------------------------------------------------------------

class QAAnswerItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    question_id: str
    answer: str


class QAAnswers(BaseModel):
    model_config = ConfigDict(extra="ignore")
    items: list[QAAnswerItem]

    @model_validator(mode="before")
    @classmethod
    def wrap_list(cls, data: Any) -> Any:
        if isinstance(data, list):
            return {"items": data}
        if isinstance(data, dict) and "items" not in data:
            for k in ("answers", "qa_answers", "answer_list", "items_list"):
                if k in data and isinstance(data[k], list):
                    return {"items": data[k]}
        return data
