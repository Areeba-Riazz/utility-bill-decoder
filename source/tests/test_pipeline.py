"""
test_pipeline.py — Unit tests for pipeline orchestrator (Step 14 DoD).
Verifies:
- Batch run produces both level1.csv and level2.csv
- Per-bill fault isolation: corrupt/missing bill image yields full output with fallback rows
- Row count and ordering preserved exactly
"""
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from billdecoder.pipeline import run_batch, process_bill
from billdecoder.schemas import Level1LLM, Facts, QAAnswers, QAAnswerItem
from billdecoder.csv_io import read_level1_template, read_level2_template


@pytest.fixture
def mock_gemini():
    with patch("billdecoder.pipeline.get_settings") as mock_cfg_fn, patch("billdecoder.pipeline.GeminiClient") as mock_client_cls:
        cfg = MagicMock()
        cfg.max_concurrency = 2
        mock_cfg_fn.return_value = cfg

        client = MagicMock()
        mock_client_cls.return_value = client

        # Mock Level1LLM return
        l1_resp = Level1LLM(
            provider="KE",
            tariff="A1-R",
            sanctioned_load_kw=3,
            bill_month="2026-04",
            current_bill=3430.24,
            total_taxes=569.62,
            units_consumed=151,
        )

        def fake_generate_json(system, parts, schema, label):
            if "level1" in label or "smoke" in label:
                return l1_resp
            elif "facts" in label:
                return Facts()
            elif "qa/plan" in label:
                from billdecoder.schemas import QAPlan, QAPlanItem
                return QAPlan(items=[])
            elif "qa/write" in label:
                from billdecoder.schemas import QAAnswers, QAAnswerItem
                return QAAnswers(items=[])
            return schema()

        client.generate_json.side_effect = fake_generate_json
        yield client


def test_pipeline_dry_run_with_missing_and_corrupt_images(mock_gemini):
    """
    DoD: Dry run on dev templates produces both CSVs;
    killing one bill's image still yields full output with fallback rows.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        bills_dir = tmp_path / "bills"
        bills_dir.mkdir()
        out_dir = tmp_path / "output"

        # Create one valid image and one dummy/missing bill
        from PIL import Image
        img = Image.new("RGB", (100, 100), color=(255, 255, 255))
        img.save(bills_dir / "BILL_01.png")
        # BILL_02 has a corrupt (empty) file
        (bills_dir / "BILL_02.png").write_bytes(b"NOT_A_VALID_IMAGE_DATA")
        # BILL_03 has no image at all

        # Templates
        l1_tmpl = tmp_path / "l1_template.csv"
        l1_tmpl.write_text("bill_id,json\nBILL_01,\nBILL_02,\nBILL_03,\n", encoding="utf-8")

        l2_tmpl = tmp_path / "l2_template.csv"
        l2_tmpl.write_text(
            "bill_id,question_id,question,answer\n"
            "BILL_01,Q1,How much is taxes?,\n"
            "BILL_02,Q1,How much is taxes?,\n"
            "BILL_03,Q1,How much is taxes?,\n",
            encoding="utf-8",
        )

        # Run batch
        report = run_batch(
            bills_dir=bills_dir,
            level1_template_path=l1_tmpl,
            level2_template_path=l2_tmpl,
            output_dir=out_dir,
            concurrency=2,
        )

        # Verify output CSVs exist
        l1_out = out_dir / "level1.csv"
        l2_out = out_dir / "level2.csv"
        assert l1_out.exists()
        assert l2_out.exists()

        rows1 = read_level1_template(l1_out)
        rows2 = read_level2_template(l2_out)

        # Exact row counts
        assert len(rows1) == 3
        assert len(rows2) == 3

        # BILL_01, BILL_02, BILL_03 all present in exact order
        assert [r["bill_id"] for r in rows1] == ["BILL_01", "BILL_02", "BILL_03"]
        assert [r["bill_id"] for r in rows2] == ["BILL_01", "BILL_02", "BILL_03"]

        # No empty json or answer cells!
        for r in rows1:
            assert r["json"].strip() != ""
            parsed = json.loads(r["json"])
            assert "provider" in parsed
            assert "payable_after_due_date" in parsed

        for r in rows2:
            assert r["answer"].strip() != ""
            assert len(r["answer"]) > 10

        assert report.total_bills == 3
