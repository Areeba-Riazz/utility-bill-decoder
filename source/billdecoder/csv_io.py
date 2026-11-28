"""
csv_io.py — CSV template input/output adhering strictly to submission format rules.

Rules from §3.9 and §7.11:
- Preserves exact column names, row count, and row order from templates.
- Does not alter bill_id, question_id, or question.
- Level 1 cell: single-line JSON with keys strictly ordered per §3.3.
- Values: numbers as numbers (integers where whole), double quotes escaped ("" per RFC 4180).
- Atomic writing via temporary files with os.replace.
- Incremental partial saves to runs/<ts>/ after each bill.
"""
from __future__ import annotations

import csv
import io
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Optional

from billdecoder.schemas import Level1, QAAnswerItem

LEVEL1_KEY_ORDER = [
    "provider",
    "tariff",
    "sanctioned_load_kw",
    "bill_month",
    "reading_date",
    "issue_date",
    "due_date",
    "previous_reading",
    "current_reading",
    "units_consumed",
    "charges",
    "total_charges",
    "taxes",
    "total_taxes",
    "current_bill",
    "arrears",
    "payable_within_due_date",
    "payable_after_due_date",
]

IMAGE_EXTENSIONS = [".png", ".jpg", ".jpeg", ".PNG", ".JPG", ".JPEG"]


def find_bill_image(bills_dir: str | Path, bill_id: str) -> Optional[Path]:
    """Find bill image matching bill_id with any standard extension."""
    b_dir = Path(bills_dir)
    for ext in IMAGE_EXTENSIONS:
        candidate = b_dir / f"{bill_id}{ext}"
        if candidate.exists():
            return candidate
    return None


def format_level1_json(level1: Level1) -> str:
    """
    Format Level1 object into single-line JSON with strictly ordered keys
    and integers where numbers are whole.
    """
    raw_dict = level1.to_ordered_dict()

    def _clean_val(v):
        if isinstance(v, float) and v.is_integer():
            return int(v)
        if isinstance(v, list):
            return [_clean_val(item) for item in v]
        if isinstance(v, dict):
            return {k: _clean_val(val) for k, val in v.items()}
        return v

    ordered_dict = {}
    for k in LEVEL1_KEY_ORDER:
        val = raw_dict.get(k)
        ordered_dict[k] = _clean_val(val)

    return json.dumps(ordered_dict, ensure_ascii=False, separators=(",", ":"))


def read_level1_template(path: str | Path) -> list[dict[str, str]]:
    """Read Level 1 CSV template. Preserves row order and columns."""
    rows = []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(dict(r))
    return rows


def read_level2_template(path: str | Path) -> list[dict[str, str]]:
    """Read Level 2 CSV template. Preserves row order and columns."""
    rows = []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(dict(r))
    return rows


def write_level1_csv(output_path: str | Path, rows: list[dict[str, str]]) -> None:
    """
    Atomically write Level 1 CSV preserving bill_id,json header and quoting.
    """
    p = Path(output_path)
    p.parent.mkdir(parents=True, exist_ok=True)

    # Atomic write to temporary file in same directory
    temp_file = p.with_suffix(".tmp")
    with open(temp_file, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["bill_id", "json"],
            quoting=csv.QUOTE_MINIMAL,
        )
        writer.writeheader()
        for r in rows:
            writer.writerow({
                "bill_id": r["bill_id"],
                "json": r.get("json", ""),
            })

    temp_file.replace(p)


def write_level2_csv(output_path: str | Path, rows: list[dict[str, str]]) -> None:
    """
    Atomically write Level 2 CSV preserving bill_id,question_id,question,answer header.
    """
    p = Path(output_path)
    p.parent.mkdir(parents=True, exist_ok=True)

    temp_file = p.with_suffix(".tmp")
    with open(temp_file, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["bill_id", "question_id", "question", "answer"],
            quoting=csv.QUOTE_MINIMAL,
        )
        writer.writeheader()
        for r in rows:
            writer.writerow({
                "bill_id": r["bill_id"],
                "question_id": r["question_id"],
                "question": r["question"],
                "answer": r.get("answer", ""),
            })

    temp_file.replace(p)
