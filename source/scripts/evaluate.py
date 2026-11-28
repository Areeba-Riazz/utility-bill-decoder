"""
evaluate.py — Evaluation script comparing Level 1 extraction predictions against gold JSON (§12.2).
Rules:
- Text and dates must match exactly.
- Numbers must match within ±1.
- Nulls are correct when gold is null.
- Missing / invented values are penalized.
- Prints per-field accuracy and a confusion list.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any

if sys.platform == "win32":
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

FLOAT_TOLERANCE = 1.0


def compare_value(field: str, pred: Any, gold: Any) -> tuple[bool, str]:
    """Compare a single field value according to official grading rules."""
    if gold is None:
        if pred is None:
            return True, "both null"
        return False, f"expected null, got {pred!r}"

    if pred is None:
        return False, f"expected {gold!r}, got null"

    # Numeric fields
    if isinstance(gold, (int, float)):
        try:
            p_num = float(pred)
            g_num = float(gold)
            if abs(p_num - g_num) <= FLOAT_TOLERANCE:
                return True, f"match (±1): {p_num} ≈ {g_num}"
            return False, f"number mismatch: pred {p_num} != gold {g_num}"
        except (ValueError, TypeError):
            return False, f"expected number {gold}, got non-numeric {pred!r}"

    # Text / date / string fields
    if isinstance(gold, str):
        p_str = str(pred).strip()
        g_str = gold.strip()
        if p_str == g_str:
            return True, "exact match"
        return False, f"text mismatch: pred {p_str!r} != gold {g_str!r}"

    # List fields (charges, taxes)
    if isinstance(gold, list):
        if not isinstance(pred, list):
            return False, f"expected list, got {type(pred).__name__}"
        if len(pred) != len(gold):
            return False, f"item count mismatch: pred {len(pred)} items != gold {len(gold)} items"

        # Check total amount matching for the list
        p_total = sum(float(item.get("amount", 0)) for item in pred if item.get("amount") is not None)
        g_total = sum(float(item.get("amount", 0)) for item in gold if item.get("amount") is not None)
        if abs(p_total - g_total) <= FLOAT_TOLERANCE:
            return True, f"list sum match (±1): {p_total:.2f} ≈ {g_total:.2f}"
        return False, f"list sum mismatch: pred {p_total:.2f} != gold {g_total:.2f}"

    return pred == gold, f"comparison: {pred!r} vs {gold!r}"


def evaluate_predictions(pred_path: Path, gold_dir: Path) -> dict[str, Any]:
    """Evaluate predicted level1.csv or single .json against gold JSON files in gold_dir."""
    predictions = {}
    if pred_path.suffix.lower() == ".json":
        with open(pred_path, "r", encoding="utf-8") as f:
            jdata = json.load(f)
            # If jdata is a single bill dict (has 'provider' or 'charges')
            if "provider" in jdata or "bill_month" in jdata:
                predictions[pred_path.stem] = jdata
            else:
                predictions = jdata
    else:
        with open(pred_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                bid = row["bill_id"]
                try:
                    predictions[bid] = json.loads(row["json"])
                except Exception as e:
                    predictions[bid] = {}

    gold_files = list(gold_dir.glob("*.json"))
    if not gold_files:
        print(f"⚠️ No gold JSON files found in {gold_dir}")
        return {}

    field_scores: dict[str, dict[str, int]] = {}
    mismatches: list[dict[str, Any]] = []

    for g_path in gold_files:
        bid = g_path.stem
        with open(g_path, "r", encoding="utf-8") as gf:
            gold_data = json.load(gf)

        pred_data = predictions.get(bid, {})
        for field, gold_val in gold_data.items():
            pred_val = pred_data.get(field)
            ok, reason = compare_value(field, pred_val, gold_val)

            stat = field_scores.setdefault(field, {"correct": 0, "total": 0})
            stat["total"] += 1
            if ok:
                stat["correct"] += 1
            else:
                mismatches.append({
                    "bill_id": bid,
                    "field": field,
                    "pred": pred_val,
                    "gold": gold_val,
                    "reason": reason,
                })

    return {
        "field_scores": field_scores,
        "mismatches": mismatches,
        "total_gold_files": len(gold_files),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate Level 1 predictions against gold JSON")
    parser.add_argument("--pred", required=True, help="Path to level1.csv")
    parser.add_argument("--gold", required=True, help="Path to gold JSON folder")
    args = parser.parse_args()

    pred_path = Path(args.pred)
    gold_dir = Path(args.gold)

    if not pred_path.exists():
        print(f"❌ Prediction file does not exist: {pred_path}", file=sys.stderr)
        return 1
    if not gold_dir.exists():
        print(f"❌ Gold directory does not exist: {gold_dir}", file=sys.stderr)
        return 1

    res = evaluate_predictions(pred_path, gold_dir)
    field_scores = res.get("field_scores", {})
    mismatches = res.get("mismatches", [])

    print("\n" + "=" * 60)
    print(f"EVALUATION REPORT ({res.get('total_gold_files', 0)} gold files)")
    print("=" * 60)

    total_correct = 0
    total_fields = 0

    print(f"{'Field':<25} | {'Accuracy':<10} | {'Score'}")
    print("-" * 60)
    for field, stat in sorted(field_scores.items()):
        corr = stat["correct"]
        tot = stat["total"]
        pct = (corr / tot * 100.0) if tot > 0 else 0.0
        print(f"{field:<25} | {pct:>8.1f}%  | {corr}/{tot}")
        total_correct += corr
        total_fields += tot

    overall_pct = (total_correct / total_fields * 100.0) if total_fields > 0 else 0.0
    print("-" * 60)
    print(f"{'OVERALL ACCURACY':<25} | {overall_pct:>8.1f}%  | {total_correct}/{total_fields}")
    print("=" * 60)

    if mismatches:
        print(f"\nMismatches ({len(mismatches)}):")
        for m in mismatches[:10]:
            print(f"  [{m['bill_id']}] {m['field']}: {m['reason']}")
        if len(mismatches) > 10:
            print(f"  ... and {len(mismatches) - 10} more.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
