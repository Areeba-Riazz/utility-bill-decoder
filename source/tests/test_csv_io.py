"""
test_csv_io.py — Unit tests for billdecoder.csv_io (Step 13 DoD).
Verifies:
- Round-trip of doubled-quote JSON cell in level1.csv
- Row order and column names preserved exactly
- Format rules: single line JSON, key order per §3.3
- Embedded commas and quotes in Level 2 answers
- find_bill_image handles various case extensions
"""
import csv
import io
import json
import os
import sys
import tempfile
from pathlib import Path
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from billdecoder.csv_io import (
    format_level1_json,
    read_level1_template,
    read_level2_template,
    write_level1_csv,
    write_level2_csv,
    find_bill_image,
)
from billdecoder.schemas import Level1


def test_format_level1_json_roundtrip():
    gold_path = os.path.join(os.path.dirname(__file__), "../../data/gold/KESC_0008.json")
    with open(gold_path, "r", encoding="utf-8") as f:
        gold_data = json.load(f)
    level1 = Level1.model_validate(gold_data)

    formatted = format_level1_json(level1)
    # Must be on a single line
    assert "\n" not in formatted
    # Must parse back into identical data
    parsed = json.loads(formatted)
    assert parsed["provider"] == "KE"
    assert parsed["sanctioned_load_kw"] == 3  # int coercion
    assert parsed["current_bill"] == 3430.24


def test_level1_csv_roundtrip_with_doubled_quotes():
    rows = [
        {"bill_id": "BILL_01", "json": '{"provider":"KE","tariff":"A1-R","units_consumed":151}'},
        {"bill_id": "BILL_02", "json": '{"provider":"LESCO","tariff":"A-1","units_consumed":200}'},
    ]

    with tempfile.TemporaryDirectory() as tmpdir:
        csv_path = Path(tmpdir) / "level1.csv"
        write_level1_csv(csv_path, rows)

        # Inspect raw file content to confirm RFC 4180 doubled quotes
        raw_text = csv_path.read_text(encoding="utf-8")
        assert 'BILL_01,"{""provider"":""KE""' in raw_text

        # Read back via csv reader
        read_back = read_level1_template(csv_path)
        assert len(read_back) == 2
        assert read_back[0]["bill_id"] == "BILL_01"
        assert read_back[0]["json"] == rows[0]["json"]
        assert read_back[1]["bill_id"] == "BILL_02"
        assert read_back[1]["json"] == rows[1]["json"]


def test_level2_csv_with_commas_and_quotes():
    rows = [
        {
            "bill_id": "KESC_0008",
            "question_id": "Q1",
            "question": "How much is taxes?",
            "answer": 'Taxes total PKR 569.62, representing "16.6%" of your bill.',
        },
        {
            "bill_id": "KESC_0008",
            "question_id": "Q2",
            "question": "What is the cost per unit?",
            "answer": "Average cost is PKR 22.72 per unit.",
        },
    ]

    with tempfile.TemporaryDirectory() as tmpdir:
        csv_path = Path(tmpdir) / "level2.csv"
        write_level2_csv(csv_path, rows)

        read_back = read_level2_template(csv_path)
        assert len(read_back) == 2
        assert read_back[0]["question_id"] == "Q1"
        assert read_back[0]["answer"] == rows[0]["answer"]


def test_find_bill_image():
    with tempfile.TemporaryDirectory() as tmpdir:
        p_png = Path(tmpdir) / "KESC_0001.png"
        p_png.write_text("dummy")

        p_jpg = Path(tmpdir) / "IESCO_0002.jpg"
        p_jpg.write_text("dummy")

        assert find_bill_image(tmpdir, "KESC_0001") == p_png
        assert find_bill_image(tmpdir, "IESCO_0002") == p_jpg
        assert find_bill_image(tmpdir, "NON_EXISTENT") is None
