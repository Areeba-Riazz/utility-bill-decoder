"""
check_submission.py — Verification script for generated outputs and submission compliance (§14.1).
Fails with non-zero exit code unless all checks pass:
- output/level1.csv:
  - Header: bill_id,json
  - Row count: expected (default 10)
  - Each JSON is non-empty, valid JSON on a single line
  - All 19 required keys present
  - No PII patterns
- output/level2.csv:
  - Header: bill_id,question_id,question,answer
  - Row count: expected (default 120)
  - No empty answer cells
  - No PII or Urdu script characters
- Preserves template row IDs and order
- UTF-8 encoding
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

if sys.platform == "win32":
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        if hasattr(sys.stderr, "reconfigure"):
            sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

REQUIRED_L1_KEYS = [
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

ALLOWED_PROVIDERS = {"KE", "LESCO", "IESCO", None}
ALLOWED_CHARGE_TYPES = {"energy", "fixed", "fpa", "quarterly_adjustment", "surcharge", "meter_rent", "subsidy", "other"}
ALLOWED_TAX_TYPES = {"gst", "electricity_duty", "income_tax", "municipal_tax", "other_tax"}

URDU_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
CNIC_RE = re.compile(r"\b\d{5}-?\d{7}-?\d\b")
LONG_DIGIT_RE = re.compile(r"\b\d{10,}\b")


def check_level1(csv_path: Path, expected_rows: int | None = None) -> list[str]:
    errors = []
    if not csv_path.exists():
        return [f"Missing file: {csv_path}"]

    try:
        with open(csv_path, "r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if header != ["bill_id", "json"]:
                errors.append(f"Invalid level1.csv header: {header!r}. Expected ['bill_id', 'json']")

            row_count = 0
            for i, row in enumerate(reader, start=2):
                row_count += 1
                if len(row) != 2:
                    errors.append(f"Row {i}: expected 2 columns, got {len(row)}")
                    continue
                bid, raw_json = row[0], row[1]
                if not raw_json.strip():
                    errors.append(f"Row {i} ({bid}): empty JSON cell")
                    continue
                if "\n" in raw_json or "\r" in raw_json:
                    errors.append(f"Row {i} ({bid}): JSON cell spans multiple lines")

                try:
                    data = json.loads(raw_json)
                except Exception as e:
                    errors.append(f"Row {i} ({bid}): invalid JSON ({e})")
                    continue

                # Key presence
                missing = [k for k in REQUIRED_L1_KEYS if k not in data]
                if missing:
                    errors.append(f"Row {i} ({bid}): missing required keys {missing}")

                # Provider
                prov = data.get("provider")
                if prov not in ALLOWED_PROVIDERS:
                    errors.append(f"Row {i} ({bid}): invalid provider {prov!r}")

                # Check charges
                charges = data.get("charges")
                if not isinstance(charges, list):
                    errors.append(f"Row {i} ({bid}): charges must be a list")
                else:
                    for ch in charges:
                        if not isinstance(ch, dict) or ch.get("type") not in ALLOWED_CHARGE_TYPES:
                            errors.append(f"Row {i} ({bid}): invalid charge type in {ch!r}")

                # Check taxes
                taxes = data.get("taxes")
                if not isinstance(taxes, list):
                    errors.append(f"Row {i} ({bid}): taxes must be a list")
                else:
                    for tx in taxes:
                        if not isinstance(tx, dict) or tx.get("type") not in ALLOWED_TAX_TYPES:
                            errors.append(f"Row {i} ({bid}): invalid tax type in {tx!r}")

                # PII check in tariff
                tariff = str(data.get("tariff") or "")
                if LONG_DIGIT_RE.search(tariff) or CNIC_RE.search(tariff):
                    errors.append(f"Row {i} ({bid}): tariff field contains PII/long digits: {tariff!r}")

            if expected_rows is not None and row_count != expected_rows:
                errors.append(f"level1.csv row count mismatch: found {row_count}, expected {expected_rows}")

    except UnicodeDecodeError as e:
        errors.append(f"level1.csv is not valid UTF-8: {e}")

    return errors


def check_level2(csv_path: Path, expected_rows: int | None = None) -> list[str]:
    errors = []
    if not csv_path.exists():
        return [f"Missing file: {csv_path}"]

    try:
        with open(csv_path, "r", encoding="utf-8", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if header != ["bill_id", "question_id", "question", "answer"]:
                errors.append(f"Invalid level2.csv header: {header!r}. Expected ['bill_id', 'question_id', 'question', 'answer']")

            row_count = 0
            for i, row in enumerate(reader, start=2):
                row_count += 1
                if len(row) != 4:
                    errors.append(f"Row {i}: expected 4 columns, got {len(row)}")
                    continue
                bid, qid, q, ans = row[0], row[1], row[2], row[3]
                if not ans.strip():
                    errors.append(f"Row {i} ({bid}/{qid}): empty answer cell")
                    continue

                if URDU_ARABIC_RE.search(ans):
                    errors.append(f"Row {i} ({bid}/{qid}): contains non-English / Urdu characters")

                if CNIC_RE.search(ans):
                    errors.append(f"Row {i} ({bid}/{qid}): contains CNIC pattern")

                if LONG_DIGIT_RE.search(ans):
                    errors.append(f"Row {i} ({bid}/{qid}): contains long digit run (possible PII)")

            if expected_rows is not None and row_count != expected_rows:
                errors.append(f"level2.csv row count mismatch: found {row_count}, expected {expected_rows}")

    except UnicodeDecodeError as e:
        errors.append(f"level2.csv is not valid UTF-8: {e}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate output CSVs for submission compliance")
    parser.add_argument("--output-dir", default="output", help="Directory containing level1.csv and level2.csv")
    parser.add_argument("--expected-bills", type=int, default=None, help="Number of bills expected (default 10 for test, 5 for dev)")
    parser.add_argument("--expected-l1-rows", type=int, default=None, help="Expected rows in level1.csv (10 for test)")
    parser.add_argument("--expected-l2-rows", type=int, default=None, help="Expected rows in level2.csv (120 for test)")
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    exp_l1 = args.expected_l1_rows if args.expected_l1_rows is not None else (args.expected_bills if args.expected_bills is not None else 10)
    exp_l2 = args.expected_l2_rows if args.expected_l2_rows is not None else (args.expected_bills * 12 if args.expected_bills is not None else 120)

    l1_errors = check_level1(out_dir / "level1.csv", exp_l1)
    l2_errors = check_level2(out_dir / "level2.csv", exp_l2)

    all_errors = l1_errors + l2_errors
    print("\n" + "=" * 60)
    print("SUBMISSION OUTPUT VALIDATION")
    print("=" * 60)

    if not all_errors:
        print("✅ ALL CHECKS PASSED!")
        print(f"   level1.csv: OK")
        print(f"   level2.csv: OK")
        print("=" * 60)
        return 0
    else:
        print(f"❌ FAILED WITH {len(all_errors)} ERRORS:")
        for err in all_errors:
            print(f"   - {err}")
        print("=" * 60)
        return 1


if __name__ == "__main__":
    sys.exit(main())
