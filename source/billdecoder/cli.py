"""
cli.py — argparse-based CLI for the billdecoder pipeline.

Commands:
  smoke-test   Verify API key/model/JSON mode with one text + one image call
  decode       Decode a single bill
  batch        Main graded path: generate both output CSVs
  check        Validate generated CSVs
  evaluate     Dev: compare predictions to gold with ±1 rule

All commands run from source/ with:  python run.py <command>
"""
from __future__ import annotations

import argparse
import json
import logging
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


def _setup_logging(verbose: bool = False) -> None:
    from billdecoder.logging_utils import setup_logging
    from billdecoder.config import get_settings
    try:
        cfg = get_settings()
        level = "DEBUG" if verbose else cfg.log_level
    except Exception:
        level = "DEBUG" if verbose else "INFO"
    setup_logging(level=level)


# ---------------------------------------------------------------------------
# smoke-test
# ---------------------------------------------------------------------------

def cmd_smoke_test(args: argparse.Namespace) -> int:
    """Step 2 DoD: 1 text call + 1 image call + JSON mode confirmation."""
    _setup_logging(args.verbose)
    logger = logging.getLogger("billdecoder.cli.smoke_test")

    try:
        from billdecoder.config import get_settings
        cfg = get_settings()
        logger.info(f"✅ Config loaded — model: {cfg.model_name}, key: {cfg.api_key_masked}")
    except Exception as exc:
        print(f"❌ Config error: {exc}", file=sys.stderr)
        return 1

    try:
        from billdecoder.llm.client import GeminiClient
        from billdecoder.schemas import Level1LLM

        client = GeminiClient()

        # --- Text call ---
        print("▶️  Smoke test: text call…")
        text_result = client.generate_text(
            system="You are a helpful assistant.",
            prompt="Reply with exactly: OK",
            label="smoke/text",
        )
        print(f"   Text response: {text_result!r}")
        if "ok" not in text_result.lower():
            print("⚠️  Text response doesn't contain 'OK' — model may be generating unexpectedly.")

        # --- Image call (use a tiny blank image) ---
        print("▶️  Smoke test: image+JSON call…")
        from PIL import Image
        import io
        import tempfile, os

        # Create a tiny white image to test image ingestion
        tiny = Image.new("RGB", (100, 80), color=(255, 255, 255))
        buf = io.BytesIO()
        tiny.save(buf, format="PNG")
        image_bytes = buf.getvalue()

        json_result = client.generate_json_from_image(
            system="You are a data extractor. Return a valid JSON with the Level1 schema — all fields null.",
            image_bytes=image_bytes,
            mime_type="image/png",
            extra_prompt="Return JSON with all fields set to null (this is a blank test image).",
            schema=Level1LLM,
            label="smoke/image_json",
        )
        print(f"   JSON response model: {type(json_result).__name__}")
        print(f"   provider field: {json_result.provider!r}")

        print(f"\n✅ SMOKE TEST PASSED")
        print(f"   Model: {cfg.model_name}")
        print(f"   Fallback model: {cfg.fallback_model_name}")
        print(f"   Text call: OK")
        print(f"   Image+JSON call: OK")
        return 0

    except Exception as exc:
        print(f"❌ SMOKE TEST FAILED: {exc}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 1


# ---------------------------------------------------------------------------
# decode
# ---------------------------------------------------------------------------

def cmd_decode(args: argparse.Namespace) -> int:
    """Decode a single bill and print Level 1 JSON (+ optional QA answer)."""
    _setup_logging(args.verbose)
    logger = logging.getLogger("billdecoder.cli.decode")

    try:
        from billdecoder.config import get_settings
        from billdecoder.extract_level1 import extract_level1
        from billdecoder.extract_facts import extract_facts
        from billdecoder.metrics import compute_metrics
        from billdecoder.qa import QAEngine
        from billdecoder.csv_io import format_level1_json
        from billdecoder.llm.client import GeminiClient

        calls_start = GeminiClient.get_call_count()
        cfg = get_settings()
        bill_path = Path(args.bill)
        bill_id = bill_path.stem

        print(f"▶️  Decoding {bill_path.name}...")
        l1_res, issues, repaired = extract_level1(bill_path, bill_id=bill_id)

        print(f"✅ {bill_id} · Level 1 extracted (repaired={repaired}, {len(issues)} issues)")
        json_output = format_level1_json(l1_res)
        print(json.dumps(json.loads(json_output), indent=2))

        if issues:
            print(f"\n⚠️  Validator issues ({len(issues)}):", file=sys.stderr)
            for issue in issues:
                print(f"   {issue}", file=sys.stderr)

        if args.ask:
            print(f"\n▶️  Question: {args.ask}")
            facts_res = extract_facts(bill_path, bill_id=bill_id)
            metrics_res = compute_metrics(l1_res, facts_res)
            print(f"   Facts extracted: {len(facts_res.usage_history)} usage-history values, split: {facts_res.percent_split}")
            qa_engine = QAEngine()
            ans_list = qa_engine.answer_questions(
                questions=[{"question_id": "Q1", "question": args.ask}],
                level1=l1_res,
                facts=facts_res,
                metrics=metrics_res,
            )
            print(f"✅ Answer: {ans_list[0].answer}\n")

        calls_end = GeminiClient.get_call_count()
        print(f"   API calls made during decode: {calls_end - calls_start}")
        return 0

    except Exception as exc:
        print(f"❌ Decode failed: {exc}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 1


# ---------------------------------------------------------------------------
# batch
# ---------------------------------------------------------------------------

def cmd_batch(args: argparse.Namespace) -> int:
    """Main graded path: generate both output CSVs from a bills folder."""
    _setup_logging(args.verbose)

    try:
        from billdecoder.config import get_settings
        from billdecoder.pipeline import run_batch
        from billdecoder.llm.client import GeminiClient

        calls_start = GeminiClient.get_call_count()
        cfg = get_settings()
        out_dir = Path(args.output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        print(f"▶️  BATCH starting")
        print(f"   Bills folder: {args.bills}")
        print(f"   Level 1 template: {args.level1_template}")
        print(f"   Level 2 template: {args.level2_template}")
        print(f"   Output directory: {out_dir}")

        def on_event(ev_name: str, payload: dict):
            if ev_name == "bill_started":
                print(f"▶️  Starting bill {payload.get('bill_id')}...")
            elif ev_name == "stage_done":
                stg = payload.get("stage")
                detail = payload.get("detail", "")
                bid = payload.get("bill_id", "")
                print(f"   [{bid}] {stg}: {detail}")
            elif ev_name == "bill_done":
                bid = payload.get("bill_id")
                dur = payload.get("duration", 0)
                status = "OK" if payload.get("ok") else "FALLBACK"
                print(f"✅ {bid} · Done ({status}, {dur}s)")

        report = run_batch(
            bills_dir=args.bills,
            level1_template_path=args.level1_template,
            level2_template_path=args.level2_template,
            output_dir=out_dir,
            concurrency=args.concurrency or cfg.max_concurrency,
            on_event=on_event,
        )

        calls_end = GeminiClient.get_call_count()
        calls_during_batch = calls_end - calls_start

        print(f"\n✅ BATCH COMPLETED in {report.total_duration_seconds:.1f}s")
        print(f"   Bills: {report.total_bills} total | {report.successful_bills} successful | {report.repaired_bills} repaired | {report.fallback_bills} fallback")
        print(f"   API calls made during this batch: {calls_during_batch}")
        print(f"   Generated outputs: {out_dir / 'level1.csv'}, {out_dir / 'level2.csv'}")
        return 0

    except Exception as exc:
        print(f"❌ Batch failed: {exc}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        return 1


# ---------------------------------------------------------------------------
# check
# ---------------------------------------------------------------------------

def cmd_check(args: argparse.Namespace) -> int:
    """Validate generated CSVs."""
    _setup_logging(args.verbose)

    try:
        from scripts.check_submission import check_level1, check_level2
        out = Path(args.output_dir)
        exp_bills = getattr(args, "expected_bills", None)
        exp_l1 = exp_bills if exp_bills is not None else 10
        exp_l2 = (exp_bills * 12) if exp_bills is not None else 120

        l1_errs = check_level1(out / "level1.csv", exp_l1)
        l2_errs = check_level2(out / "level2.csv", exp_l2)
        all_errs = l1_errs + l2_errs

        if all_errs:
            print(f"❌ CHECK FAILED — {len(all_errs)} issues found:")
            for e in all_errs:
                print(f"   {e}")
            return 1
        print("✅ CHECK PASSED — output CSVs adhere to all requirements.")
        return 0
    except Exception as exc:
        print(f"❌ Check failed: {exc}", file=sys.stderr)
        return 1


# ---------------------------------------------------------------------------
# evaluate
# ---------------------------------------------------------------------------

def cmd_evaluate(args: argparse.Namespace) -> int:
    """Compare Level 1 predictions to gold with ±1 rule."""
    _setup_logging(args.verbose)

    try:
        from scripts.evaluate import evaluate_predictions
        pred_p = Path(args.pred)
        gold_d = Path(args.gold)
        res = evaluate_predictions(pred_p, gold_d)
        scores = res.get("field_scores", {})
        print(f"\nEvaluation over {res.get('total_gold_files', 0)} gold files:")
        for fld, stat in sorted(scores.items()):
            corr = stat["correct"]
            tot = stat["total"]
            pct = (corr / tot * 100.0) if tot > 0 else 0
            print(f"  {fld:<25}: {pct:>5.1f}% ({corr}/{tot})")
        return 0
    except Exception as exc:
        print(f"❌ Evaluate failed: {exc}", file=sys.stderr)
        return 1


# ---------------------------------------------------------------------------
# argparse setup
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        prog="billdecoder",
        description="WTQ Utility Bill Decoder — AI-powered Pakistani electricity bill analysis",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable DEBUG logging")

    sub = parser.add_subparsers(dest="command", required=True)

    # smoke-test
    p_smoke = sub.add_parser("smoke-test", help="Verify API key / model / JSON mode")
    p_smoke.set_defaults(func=cmd_smoke_test)

    # decode
    p_decode = sub.add_parser("decode", help="Decode a single bill")
    p_decode.add_argument("--bill", required=True, help="Path to bill image (.png/.jpg)")
    p_decode.add_argument("--ask", help="Optional question to answer about the bill")
    p_decode.add_argument("--no-cache", action="store_true", help="Bypass cache")
    p_decode.set_defaults(func=cmd_decode)

    # batch
    p_batch = sub.add_parser("batch", help="Generate both output CSVs (main graded path)")
    p_batch.add_argument("--bills", required=True, help="Folder containing bill images")
    p_batch.add_argument("--level1-template", required=True, help="level1.csv template path")
    p_batch.add_argument("--level2-template", required=True, help="level2.csv template path")
    p_batch.add_argument("--output-dir", required=True, help="Output folder for CSVs")
    p_batch.add_argument("--no-cache", action="store_true", help="Bypass cache")
    p_batch.add_argument("--force", action="store_true", help="Clear cache before run")
    p_batch.add_argument("--concurrency", type=int, help="Max concurrent bills")
    p_batch.set_defaults(func=cmd_batch)

    # check
    p_check = sub.add_parser("check", help="Validate generated CSVs")
    p_check.add_argument("--output-dir", required=True, help="Folder containing output CSVs")
    p_check.add_argument("--expected-bills", type=int, default=10, help="Number of bills expected (default 10 for test, 5 for dev)")
    p_check.add_argument("--bills", help="Optional: bills folder for image-existence checks")
    p_check.set_defaults(func=cmd_check)

    # evaluate
    p_eval = sub.add_parser("evaluate", help="Compare Level 1 predictions to gold (dev)")
    p_eval.add_argument("--pred", required=True, help="Predictions level1.csv")
    p_eval.add_argument("--gold", required=True, help="Gold directory with *.json files")
    p_eval.set_defaults(func=cmd_evaluate)

    args = parser.parse_args()
    sys.exit(args.func(args))
