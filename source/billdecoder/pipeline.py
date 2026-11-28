"""
pipeline.py — Batch orchestrator, concurrency, and fault isolation (Stage S1–S11).

Key guarantees:
- Per-bill isolation: exceptions never crash the batch.
- Thread-pool concurrency controlled by MAX_CONCURRENCY.
- Structured progress events for CLI stage marks and Streamlit UI progress.
- Incremental saves to runs/<timestamp>/ so partial progress is never lost.
- Atomically writes output/level1.csv and output/level2.csv upon completion.
"""
from __future__ import annotations

import concurrent.futures
import json
import logging
import os
import sys
import time
import traceback
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from billdecoder.config import get_settings
from billdecoder.csv_io import (
    find_bill_image,
    format_level1_json,
    read_level1_template,
    read_level2_template,
    write_level1_csv,
    write_level2_csv,
)
from billdecoder.errors import BillImageError
from billdecoder.extract_facts import extract_facts
from billdecoder.extract_level1 import extract_level1
from billdecoder.llm.client import GeminiClient
from billdecoder.metrics import DerivedMetrics, compute_metrics
from billdecoder.qa import QAEngine, generate_fallback_answer
from billdecoder.schemas import Facts, Level1, QAAnswerItem
from billdecoder.validate import Issue

logger = logging.getLogger("billdecoder.pipeline")


@dataclass
class BillResult:
    bill_id: str
    image_path: Optional[str]
    level1: Level1
    facts: Optional[Facts] = None
    metrics: Optional[DerivedMetrics] = None
    answers: list[QAAnswerItem] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    repaired: bool = False
    cached: bool = False
    error: Optional[str] = None
    duration_seconds: float = 0.0


@dataclass
class RunReport:
    timestamp: str
    total_bills: int = 0
    successful_bills: int = 0
    fallback_bills: int = 0
    repaired_bills: int = 0
    total_duration_seconds: float = 0.0
    bill_reports: list[dict[str, Any]] = field(default_factory=list)


def process_bill(
    bill_id: str,
    image_path: Optional[str | Path],
    questions: list[dict[str, str]],
    client: Optional[GeminiClient] = None,
    on_event: Optional[Callable[[str, dict[str, Any]], None]] = None,
) -> BillResult:
    """
    Process a single bill end-to-end with per-bill isolation and stage callbacks.
    """
    t0 = time.monotonic()
    result = BillResult(bill_id=bill_id, image_path=str(image_path) if image_path else None, level1=Level1())

    def emit(event_name: str, payload: dict[str, Any]):
        if on_event:
            try:
                on_event(event_name, payload)
            except Exception:
                pass

    emit("bill_started", {"bill_id": bill_id})

    # 1. Missing image handling
    if not image_path or not Path(image_path).exists():
        msg = f"Bill image missing or not found for {bill_id}"
        logger.error(msg)
        result.error = msg
        emit("stage_done", {"bill_id": bill_id, "stage": "preprocess", "ok": False, "detail": msg})

        # Generate honest fallback answers
        dummy_metrics = DerivedMetrics()
        result.answers = [
            QAAnswerItem(question_id=q["question_id"], answer=generate_fallback_answer(q["question_id"], q["question"], result.level1, dummy_metrics))
            for q in questions
        ]
        result.duration_seconds = time.monotonic() - t0
        emit("bill_done", {"bill_id": bill_id, "ok": False, "detail": msg})
        return result

    try:
        # 2. Level 1 Extraction (Stages S1–S4)
        l1_data, issues, repaired = extract_level1(image_path, bill_id=bill_id, client=client)
        result.level1 = l1_data
        result.issues = issues
        result.repaired = repaired
        emit("stage_done", {
            "bill_id": bill_id,
            "stage": "level1",
            "ok": True,
            "detail": f"Level 1 extracted (repaired={repaired}, {len(issues)} issues)",
        })

        # 3. Facts Extraction (Stage S5)
        facts_data = extract_facts(image_path, bill_id=bill_id, client=client)
        result.facts = facts_data
        emit("stage_done", {
            "bill_id": bill_id,
            "stage": "facts",
            "ok": True,
            "detail": "Facts extracted",
        })

        # 4. Derived Metrics (Stage S6)
        metrics = compute_metrics(result.level1, result.facts)
        result.metrics = metrics
        emit("stage_done", {
            "bill_id": bill_id,
            "stage": "metrics",
            "ok": True,
            "detail": "Derived metrics computed",
        })

        # 5. Level 2 Q&A (Stages S7–S10)
        qa_engine = QAEngine(client=client)
        answers = qa_engine.answer_questions(
            questions=questions,
            level1=result.level1,
            facts=result.facts,
            metrics=result.metrics,
        )
        result.answers = answers
        emit("stage_done", {
            "bill_id": bill_id,
            "stage": "qa",
            "ok": True,
            "detail": f"{len(answers)} answers generated and verified",
        })

    except Exception as exc:
        err_msg = f"Unexpected failure on bill {bill_id}: {exc}"
        logger.error(err_msg, exc_info=True)
        result.error = err_msg

        # Fallback answers so no empty cells are emitted
        m = compute_metrics(result.level1)
        result.answers = [
            QAAnswerItem(question_id=q["question_id"], answer=generate_fallback_answer(q["question_id"], q["question"], result.level1, m))
            for q in questions
        ]
        emit("stage_done", {"bill_id": bill_id, "stage": "error", "ok": False, "detail": err_msg})

    result.duration_seconds = round(time.monotonic() - t0, 2)
    emit("bill_done", {"bill_id": bill_id, "ok": result.error is None, "duration": result.duration_seconds})
    return result


def run_batch(
    bills_dir: str | Path,
    level1_template_path: str | Path,
    level2_template_path: str | Path,
    output_dir: str | Path,
    concurrency: Optional[int] = None,
    on_event: Optional[Callable[[str, dict[str, Any]], None]] = None,
) -> RunReport:
    """
    Main batch processor: reads templates, processes all bills, writes output CSVs.
    """
    t_start = time.monotonic()
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    cfg = get_settings()
    max_workers = concurrency or cfg.max_concurrency

    # Setup runs directory for partial saves and report
    runs_dir = Path("runs") / timestamp
    runs_dir.mkdir(parents=True, exist_ok=True)

    # 1. Read templates
    l1_rows = read_level1_template(level1_template_path)
    l2_rows = read_level2_template(level2_template_path)

    # Group questions by bill_id
    questions_by_bill: dict[str, list[dict[str, str]]] = {}
    for r in l2_rows:
        bid = r["bill_id"]
        questions_by_bill.setdefault(bid, []).append(r)

    client = GeminiClient()
    bill_ids = [r["bill_id"] for r in l1_rows]

    results_by_bill: dict[str, BillResult] = {}

    def _worker(bid: str) -> BillResult:
        img_path = find_bill_image(bills_dir, bid)
        qs = questions_by_bill.get(bid, [])
        return process_bill(bid, img_path, qs, client=client, on_event=on_event)

    # 2. Execute with thread pool
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {executor.submit(_worker, bid): bid for bid in bill_ids}
        for future in concurrent.futures.as_completed(future_map):
            bid = future_map[future]
            try:
                b_res = future.result()
            except Exception as exc:
                logger.error(f"Worker exception for {bid}: {exc}", exc_info=True)
                b_res = BillResult(bill_id=bid, image_path=None, level1=Level1(), error=str(exc))
                b_res.answers = [
                    QAAnswerItem(question_id=q["question_id"], answer="The bill could not be processed due to an unexpected error.")
                    for q in questions_by_bill.get(bid, [])
                ]

            results_by_bill[bid] = b_res

            # Incremental partial save
            _save_partial_csvs(runs_dir, l1_rows, l2_rows, results_by_bill)

    # 3. Assemble completed rows preserving template order
    final_l1_rows = []
    for r in l1_rows:
        bid = r["bill_id"]
        b_res = results_by_bill.get(bid)
        json_str = format_level1_json(b_res.level1) if b_res else "{}"
        final_l1_rows.append({"bill_id": bid, "json": json_str})

    final_l2_rows = []
    for r in l2_rows:
        bid = r["bill_id"]
        qid = r["question_id"]
        b_res = results_by_bill.get(bid)
        ans_text = ""
        if b_res:
            matched_ans = next((a.answer for a in b_res.answers if a.question_id == qid), "")
            ans_text = matched_ans
        if not ans_text:
            ans_text = "The bill image does not show enough information to answer this question."

        final_l2_rows.append({
            "bill_id": bid,
            "question_id": qid,
            "question": r["question"],
            "answer": ans_text,
        })

    # 4. Atomically write final outputs
    write_level1_csv(out_dir / "level1.csv", final_l1_rows)
    write_level2_csv(out_dir / "level2.csv", final_l2_rows)

    # 5. Build and save RunReport
    report = RunReport(
        timestamp=timestamp,
        total_bills=len(bill_ids),
        successful_bills=sum(1 for r in results_by_bill.values() if r.error is None),
        fallback_bills=sum(1 for r in results_by_bill.values() if r.error is not None),
        repaired_bills=sum(1 for r in results_by_bill.values() if r.repaired),
        total_duration_seconds=round(time.monotonic() - t_start, 2),
    )
    for bid in bill_ids:
        r = results_by_bill.get(bid)
        if r:
            report.bill_reports.append({
                "bill_id": r.bill_id,
                "error": r.error,
                "repaired": r.repaired,
                "issues": [asdict(iss) for iss in r.issues],
                "duration": r.duration_seconds,
            })

    report_path = runs_dir / "report.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(asdict(report), f, indent=2)

    if on_event:
        on_event("batch_done", asdict(report))

    return report


def _save_partial_csvs(
    runs_dir: Path,
    l1_rows: list[dict[str, str]],
    l2_rows: list[dict[str, str]],
    completed: dict[str, BillResult],
) -> None:
    """Save partial CSV progress after each completed bill."""
    part_l1 = []
    for r in l1_rows:
        bid = r["bill_id"]
        res = completed.get(bid)
        json_val = format_level1_json(res.level1) if res else ""
        part_l1.append({"bill_id": bid, "json": json_val})

    part_l2 = []
    for r in l2_rows:
        bid = r["bill_id"]
        qid = r["question_id"]
        res = completed.get(bid)
        ans_val = ""
        if res:
            ans_val = next((a.answer for a in res.answers if a.question_id == qid), "")
        part_l2.append({
            "bill_id": bid,
            "question_id": qid,
            "question": r["question"],
            "answer": ans_val,
        })

    try:
        write_level1_csv(runs_dir / "partial_level1.csv", part_l1)
        write_level2_csv(runs_dir / "partial_level2.csv", part_l2)
    except Exception:
        pass
