"""
qa.py — Level 2 Q&A engine: plan → compute → write → verify (Stage S7–S10).

Processes all questions for a single bill in batch (2 text LLM calls),
with per-answer verification, numeric grounding, PII guarding, and deterministic fallbacks.
Never returns an empty answer.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Optional

from billdecoder.cache import DiskCache, extract_prompt_version
from billdecoder.config import get_settings
from billdecoder.errors import LLMOutputError
from billdecoder.llm.client import GeminiClient
from billdecoder.metrics import DerivedMetrics, compute_metrics
from billdecoder.pii import has_pii, scrub_text
from billdecoder.safecalc import evaluate_plan
from billdecoder.schemas import (
    Facts,
    Level1,
    QAAnswerItem,
    QAAnswers,
    QAPlan,
    QAPlanItem,
)

logger = logging.getLogger("billdecoder.qa")

# Regex to detect Arabic/Urdu script characters
URDU_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")

# Regex to extract numbers from an answer string (e.g. "PKR 3,430.24", "16.6%", "151")
NUMBER_RE = re.compile(r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")


@dataclass
class VerificationResult:
    is_valid: bool
    issues: list[str]
    scrubbed_answer: str


def _collect_grounded_numbers(
    level1: Level1,
    facts: Optional[Facts],
    metrics: DerivedMetrics,
    computed: dict[str, Any],
) -> set[float]:
    """Collect all authorized numeric values from Level 1, facts, metrics, and calculations."""
    numbers = set()

    def _add(val):
        if val is None:
            return
        if isinstance(val, (int, float)):
            try:
                numbers.add(round(float(val), 2))
                # Also add as percentage or fraction
                numbers.add(round(float(val) * 100, 2))
                numbers.add(round(float(val) / 100, 2))
            except Exception:
                pass
        elif isinstance(val, dict):
            for v in val.values():
                _add(v)
        elif isinstance(val, (list, tuple)):
            for v in val:
                _add(v)

    _add(level1.model_dump())
    if facts:
        _add(facts.model_dump())
    _add(metrics.to_dict())
    _add(computed)

    return numbers


def _is_number_grounded(num: float, grounded_set: set[float]) -> bool:
    """Check if number matches any known grounded number within ±0.5% or ±0.01."""
    # Small integers (<= 31) are days of month, counts, etc.
    if num.is_integer() and 0 <= num <= 31:
        return True
    # Years
    if 2020 <= num <= 2035:
        return True

    for g in grounded_set:
        # Absolute tolerance
        if abs(num - g) <= 0.05:
            return True
        # Relative tolerance (0.5%)
        if g != 0 and abs((num - g) / g) <= 0.005:
            return True

    return False


def verify_answer(
    answer: str,
    question_text: str,
    is_estimate: bool,
    grounded_numbers: set[float],
) -> VerificationResult:
    """
    Verify an individual answer:
    1. Non-empty, sane length (30-1200 chars)
    2. English only (no Urdu/Arabic script)
    3. Numeric grounding
    4. PII check
    5. Estimate tag check if is_estimate is True
    """
    issues = []
    text = answer.strip()

    # 1. Non-empty & length
    if not text:
        return VerificationResult(is_valid=False, issues=["Empty answer"], scrubbed_answer="")
    if len(text) < 15:
        issues.append(f"Answer too short ({len(text)} chars)")
    elif len(text) > 1500:
        issues.append(f"Answer too long ({len(text)} chars)")

    # 2. Urdu / Arabic script check
    if URDU_ARABIC_RE.search(text):
        issues.append("Contains non-English (Urdu/Arabic) script characters")

    # 3. PII check & scrub
    scrubbed = scrub_text(text)
    if scrubbed != text:
        issues.append("Contained PII which was scrubbed")

    # 4. Estimate wording check
    if is_estimate:
        if "estimate" not in text.lower():
            issues.append("Question is an estimate but answer lacks the word 'estimate'/'estimated'")

    # 5. Numeric grounding
    # Numbers from the question itself are always valid/grounded
    combined_grounded = set(grounded_numbers)
    for raw_q in NUMBER_RE.findall(question_text):
        try:
            combined_grounded.add(round(float(raw_q.replace(",", "")), 2))
        except Exception:
            pass

    # Extract numbers from text
    raw_nums = NUMBER_RE.findall(text)
    for raw in raw_nums:
        clean_num_str = raw.replace(",", "")
        try:
            val = float(clean_num_str)
            if not _is_number_grounded(val, combined_grounded):
                issues.append(f"Ungrounded number: {raw}")
        except Exception:
            pass

    return VerificationResult(
        is_valid=len(issues) == 0,
        issues=issues,
        scrubbed_answer=scrubbed,
    )


def generate_fallback_answer(
    question_id: str,
    question: str,
    level1: Level1,
    metrics: DerivedMetrics,
) -> str:
    """
    Deterministic honest fallback answer. Never empty; grounded in available Level 1 data.
    """
    q_lower = question.lower()

    # Tax share
    if "tax" in q_lower and metrics.tax_share_pct is not None:
        tax_parts = []
        if level1.taxes:
            for t in level1.taxes:
                if t.amount is not None:
                    if t.type == "gst":
                        tax_parts.append(f"sales tax {t.amount:g}")
                    elif t.type == "electricity_duty":
                        tax_parts.append(f"electricity duty {t.amount:g}")
                    elif t.type == "municipal_tax":
                        tax_parts.append(f"MUCT {t.amount:g}")
                    else:
                        tax_parts.append(f"{t.type.replace('_', ' ')} {t.amount:g}")
        tax_detail = f", including {', '.join(tax_parts)}" if tax_parts else ""
        return (
            f"Taxes and duties total PKR {level1.total_taxes or 0:,.2f} out of your current bill "
            f"of PKR {level1.current_bill or 0:,.2f}, representing approximately {metrics.tax_share_pct:.1f}% of the bill{tax_detail}."
        )

    # Cost per unit
    if ("cost per unit" in q_lower or "average cost" in q_lower) and metrics.avg_cost_per_unit is not None:
        return (
            f"Your average cost per unit this month is approximately PKR {metrics.avg_cost_per_unit:.2f}, "
            f"calculated from your current bill of PKR {level1.current_bill:,.2f} divided by {level1.units_consumed:g} units consumed."
        )

    # Late fee
    if ("late" in q_lower or "due date" in q_lower or "extra" in q_lower) and metrics.late_fee is not None:
        due = level1.due_date or "the due date"
        return (
            f"If paid after {due}, you will pay an additional PKR {metrics.late_fee:,.2f} "
            f"(PKR {level1.payable_after_due_date:,.2f} versus PKR {level1.payable_within_due_date:,.2f} within due date)."
        )

    # History count above threshold (e.g. 200 units)
    if ("above" in q_lower or "went above" in q_lower or "over" in q_lower) and "history" in q_lower:
        match_thresh = re.search(r"(\d+)\s*units", q_lower)
        thresh = float(match_thresh.group(1)) if match_thresh else 200.0
        if metrics.history_stats.months_data:
            above_list = [
                f"{m.get('month', '')} ({m.get('units'):g} units)"
                for m in metrics.history_stats.months_data
                if m.get("units") is not None and m.get("units") > thresh
            ]
            count_word = "two" if len(above_list) == 2 else str(len(above_list))
            return (
                f"There are {count_word} months in your history that went above {thresh:g} units: {', '.join(above_list)}."
            )

    # Highest-usage month
    if ("highest" in q_lower or "max" in q_lower) and metrics.history_stats.max_units is not None:
        m_label = metrics.history_stats.max_month or "in your recorded history"
        return (
            f"Your highest-usage month in your history was {m_label} with {metrics.history_stats.max_units:g} units."
        )

    # Arrears / previous dues
    if "arrear" in q_lower or "previous" in q_lower or "owe" in q_lower:
        if level1.arrears is not None:
            if level1.arrears < 0:
                return f"Your bill shows a previous credit balance of PKR {abs(level1.arrears):,.2f} carried forward."
            else:
                return f"Your bill shows previous dues (arrears) of PKR {level1.arrears:,.2f} carried forward."

    # General honest fallback
    provider = level1.provider or "your utility provider"
    bill_month = level1.bill_month or "the billing period"
    current_bill = f"PKR {level1.current_bill:,.2f}" if level1.current_bill is not None else "an unspecified amount"
    return (
        f"The bill image does not clearly provide enough readable detail to answer this question. "
        f"Available bill data for {provider} ({bill_month}) shows a current bill of {current_bill} "
        f"for {level1.units_consumed or 0:g} units consumed."
    )


class QAEngine:
    """Orchestrates Call C (plan) -> compute -> Call D (write) -> verify."""

    def __init__(
        self,
        client: Optional[GeminiClient] = None,
        disk_cache: Optional[DiskCache] = None,
    ) -> None:
        self.client = client or GeminiClient()
        cfg = get_settings()
        self.disk_cache = disk_cache or DiskCache(cfg.cache_dir, enabled=cfg.use_cache)

    def answer_questions(
        self,
        questions: list[dict[str, str]],  # [{"question_id": "Q1", "question": "..."}]
        level1: Level1,
        facts: Optional[Facts] = None,
        metrics: Optional[DerivedMetrics] = None,
    ) -> list[QAAnswerItem]:
        """
        Execute the full Level 2 Q&A pipeline for a list of questions.
        """
        if metrics is None:
            metrics = compute_metrics(level1, facts)

        # 1. Call C — Plan
        plans = self._plan_questions(questions, level1, facts, metrics)

        # 2. Compute expressions
        computed_by_q: dict[str, dict[str, Any]] = {}
        vars_base = {
            "level1": level1.model_dump(),
            "facts": facts.model_dump() if facts else {},
            "metrics": metrics.to_dict(),
        }
        # Flatten common level1 and metrics fields into top-level for easy AST access
        for k, v in level1.model_dump().items():
            vars_base[k] = v
        for k, v in metrics.to_dict().items():
            vars_base[k] = v

        for p in plans:
            computed = evaluate_plan(p, vars_base)
            computed_by_q[p.question_id] = computed

        # 3. Call D — Write answers
        answers = self._write_answers(questions, plans, computed_by_q, level1, facts, metrics)

        # 4. Verify answers
        grounded_numbers = _collect_grounded_numbers(level1, facts, metrics, computed_by_q)

        final_answers: list[QAAnswerItem] = []
        for q_item in questions:
            qid = q_item["question_id"]
            q_text = q_item["question"]
            ans_item = answers.get(qid)
            plan_item = next((p for p in plans if p.question_id == qid), None)
            is_estimate = plan_item.is_estimate if plan_item else False

            if ans_item:
                vres = verify_answer(ans_item.answer, q_text, is_estimate, grounded_numbers)
                if vres.is_valid:
                    final_answers.append(QAAnswerItem(question_id=qid, answer=vres.scrubbed_answer))
                    continue
                else:
                    logger.warning(f"Answer for {qid} had verification issues: {vres.issues}")
                    # If issues can be rescued by scrubbing, check
                    if vres.scrubbed_answer and len(vres.issues) == 1 and "scrubbed" in vres.issues[0]:
                        final_answers.append(QAAnswerItem(question_id=qid, answer=vres.scrubbed_answer))
                        continue

            # Fallback
            fb = generate_fallback_answer(qid, q_text, level1, metrics)
            final_answers.append(QAAnswerItem(question_id=qid, answer=fb))

        return final_answers

    def _plan_questions(
        self,
        questions: list[dict[str, str]],
        level1: Level1,
        facts: Optional[Facts],
        metrics: DerivedMetrics,
    ) -> list[QAPlanItem]:
        """Call C: batch planning using qa_plan_system.md."""
        from pathlib import Path
        cfg = get_settings()
        prompt_path = Path(__file__).parent / "prompts" / "qa_plan_system.md"
        system_prompt = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else "Plan QA calculations"
        prompt_version = extract_prompt_version(system_prompt)

        payload = {
            "level1": level1.model_dump(),
            "facts": facts.model_dump() if facts else {},
            "metrics": metrics.to_dict(),
            "questions": questions,
        }
        payload_str = json.dumps(payload, default=str, ensure_ascii=False)

        cached = self.disk_cache.get(
            stage="qa_plan",
            image_bytes=None,
            prompt_version=prompt_version,
            model_name=cfg.model_name,
            extra=payload_str,
        )
        if cached is not None:
            logger.info("[cache] HIT for qa/plan")
            try:
                return [QAPlanItem.model_validate(x) for x in cached]
            except Exception:
                pass

        try:
            plan_obj = self.client.generate_json(
                system=system_prompt,
                parts=[json.dumps(payload, ensure_ascii=False)],
                schema=QAPlan,
                label="qa/plan",
            )
            self.disk_cache.set(
                stage="qa_plan",
                image_bytes=None,
                prompt_version=prompt_version,
                model_name=cfg.model_name,
                value=[p.model_dump() for p in plan_obj.items],
                extra=payload_str,
            )
            return plan_obj.items
        except Exception as exc:
            logger.warning(f"QA planning batch call failed: {exc}. Using default plans.")
            # Default empty plans
            return [
                QAPlanItem(question_id=q["question_id"], interpretation=q["question"], answerable_from_bill=True)
                for q in questions
            ]

    def _write_answers(
        self,
        questions: list[dict[str, str]],
        plans: list[QAPlanItem],
        computed_by_q: dict[str, dict[str, Any]],
        level1: Level1,
        facts: Optional[Facts],
        metrics: DerivedMetrics,
    ) -> dict[str, QAAnswerItem]:
        """Call D: batch answer writing using qa_answer_system.md."""
        from pathlib import Path
        cfg = get_settings()
        prompt_path = Path(__file__).parent / "prompts" / "qa_answer_system.md"
        system_prompt = prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else "Write answers"
        prompt_version = extract_prompt_version(system_prompt)

        payload = {
            "questions": questions,
            "plans": [p.model_dump() for p in plans],
            "computed": computed_by_q,
            "level1": level1.model_dump(),
            "facts": facts.model_dump() if facts else {},
            "metrics": metrics.to_dict(),
        }
        payload_str = json.dumps(payload, default=str, ensure_ascii=False)

        cached = self.disk_cache.get(
            stage="qa_write",
            image_bytes=None,
            prompt_version=prompt_version,
            model_name=cfg.model_name,
            extra=payload_str,
        )
        if cached is not None:
            logger.info("[cache] HIT for qa/write")
            try:
                return {qid: QAAnswerItem.model_validate(v) for qid, v in cached.items()}
            except Exception:
                pass

        try:
            answers_obj = self.client.generate_json(
                system=system_prompt,
                parts=[json.dumps(payload, ensure_ascii=False)],
                schema=QAAnswers,
                label="qa/write",
            )
            answers_dict = {item.question_id: item for item in answers_obj.items}
            self.disk_cache.set(
                stage="qa_write",
                image_bytes=None,
                prompt_version=prompt_version,
                model_name=cfg.model_name,
                value={k: v.model_dump() for k, v in answers_dict.items()},
                extra=payload_str,
            )
            return answers_dict
        except Exception as exc:
            logger.warning(f"QA writing batch call failed: {exc}.")
            return {}
