# PROGRESS.md — WTQ Utility Bill Decoder
> Dev-only. Never placed in the submission ZIP.

---

## STEP 0 — Repo skeleton & progress file            STATUS: ✅ DONE
- **What was done:** Created the full folder tree per §5; created `.gitignore`, stub modules, `run.py`, `app.py` stub, and this `PROGRESS.md`.
- **How it was done:** Used `cmd /c mkdir` chains to create all directories; wrote stub Python files with `# stub` content; wrote `run.py` delegating to `billdecoder.cli.main`.
- **Verification:** `dir /s source` shows all expected folders and files present.
- **Issues / deviations:** `a:\wtq\` is used as the project root (mapped to wtq-bill-decoder).
- **Next:** STEP 1 — Environment & config

---

## STEP 1 — Environment & config                     STATUS: ✅ DONE
- **What was done:** Python venv setup, dependencies installed (`google-genai`, `pydantic`, `python-dotenv`, `pillow`, `opencv-python-headless`, `streamlit`, `pytest`, `rich`), `config.py` with strict allowlist enforcement (`gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`), `.env.example` created, `requirements.txt` pinned.
- **How it was done:** Config dataclass validates allowed Google models and raises `EnvironmentError` if any non-allowed or Pro model is specified; `pip freeze` generated exact pins in `requirements.txt`.
- **Verification:** `source\.venv\Scripts\python.exe -m pytest source\tests\test_config_allowlist.py` passed (17 passed).
- **Issues / deviations:** None.
- **Next:** STEP 2 — Gemini client + smoke test

---

## STEP 2 — Gemini client + smoke test               STATUS: ✅ DONE
- **What was done:** Implemented `ratelimit.py` (token-bucket limiter), `llm/client.py` (GeminiClient with rate limiting, retry backoff with jitter, fallback model, code fence stripping, JSON repair), and smoke test CLI command in `cli.py`.
- **How it was done:** Created thread-safe `TokenBucketLimiter`; wrote `GeminiClient` supporting text and multimodal image+JSON generation with Gemini 3.5 Flash-Lite.
- **Verification:** Ran `python source/run.py smoke-test`: text call returned `'OK'`, image+JSON call returned valid `Level1LLM` instance. Both calls succeeded with HTTP 200 OK on `gemini-3.5-flash-lite`. (Actual API calls: 2).
- **Issues / deviations:** None. Model accepted all generation parameters.
- **Next:** STEP 3 & 8 — Decode KESC_0008 & Evaluate against Gold

---

## STEP 3 — Schemas                                  STATUS: ✅ DONE
- **What was done:** Implemented Pydantic v2 models in `schemas.py` for `Level1` (strict output with `extra="forbid"`), `Level1LLM` (lenient model for LLM parsing), `Facts`, `QAPlanItem`, `QAAnswerItem`, and associated sub-models.
- **How it was done:** Mapped all 19 Level 1 fields per spec §3.3; verified key order preservation in `to_ordered_dict()`; added strict literal enums for charges and taxes types.
- **Verification:** `pytest source\tests\test_schemas.py` passed (KESC_0008 gold validates cleanly; extra keys rejected in final Level1).
- **Issues / deviations:** None.
- **Next:** STEP 4 — Normalizers & PII guard

---

## STEP 4 — Normalizers & PII guard                  STATUS: ✅ DONE
- **What was done:** Implemented `normalize.py` and `pii.py` with comprehensive unit tests.
- **How it was done:** Pure functions for `to_number` (handles "Rs.", commas, "CR" credit negatives, trailing DR), `to_date` (day-first Pakistani format), `to_month`, `normalize_provider` (KE/LESCO/IESCO with bill_id fallback), charge/tax enum mappings; regex-based PII scrubbing (CNIC, 10+ digit runs, phone, email) while keeping currency numbers untouched.
- **Verification:** `pytest source\tests\test_normalize.py source\tests\test_pii.py` passed (73 passed).
- **Issues / deviations:** None.
- **Next:** STEP 5 — Validators

---

## STEP 5 — Validators                               STATUS: ✅ DONE
- **What was done:** Implemented `validate.py` with 11 consistency checks (detect-only, never mutates values per spec §7.6) and full unit tests.
- **How it was done:** Checks for required keys, enum validity, units vs meter readings (±1), charges sum, taxes sum, bill composition, payable sanity, date sequence, plausibility, and null overload (>6 scalar nulls).
- **Verification:** `pytest source\tests\test_validate.py` passed (15 passed: gold passes cleanly, all mutations trigger expected issues).
- **Issues / deviations:** None.
- **Next:** STEP 6 — Imaging

---

## STEP 6 — Imaging                                  STATUS: ✅ DONE
- **What was done:** Implemented `imaging.py` for image preprocessing (EXIF transpose, OpenCV deskew between 0.5° and 15° with safe fallback, Lanczos resize/upscale, CLAHE contrast normalization, lossless PNG encoding) and `make_tiles` (4 overlapping zoomed crops for repair pass).
- **How it was done:** Deskew uses OpenCV Hough lines / minAreaRect; wrapped in try/except so it never crashes; verified on all 5 training bills.
- **Verification:** Ran `test_imaging.py` on `KESC_0008.png`, `KESC_0004.png`, `LESCO_0005.png`, `LESCO_0006.png`, `IESCO_0004.jpg` — all 5 processed cleanly without errors, previews saved to `runs/preview/`.
- **Issues / deviations:** None.
- **Next:** STEP 7 — Prompts

---

## STEP 7 — Prompts                                  STATUS: ✅ DONE
- **What was done:** Created all 5 prompt templates in `source/billdecoder/prompts/` with `<!-- version: 1 -->` headers: `level1_system.md`, `level1_repair.md`, `facts_system.md`, `qa_plan_system.md`, `qa_answer_system.md`.
- **How it was done:** Extracted exact prompt guidelines from spec §8; verified prompt header versioning integrates with cache key calculation in `cache.py`.
- **Verification:** Prompts present on disk and parsed by `cache.py`.
- **Issues / deviations:** None.
- **Next:** STEP 8 — Level 1 extractor (+repair)

---

## STEP 8 — Level 1 extractor (+repair)              STATUS: ✅ DONE
- **What was done:** Implemented `extract_level1.py` and `cache.py`.
- **How it was done:** Pipeline runs preprocess → Call A (Gemini vision) → normalize → PII guard → validate → optional repair pass with zoom tiles if validation issues detected → choose best candidate. Disk cache uses SHA-256 keys.
- **Verification:** Ran `python source/run.py decode --bill data/train/bills/KESC_0008.png`: 0 errors, 0 warnings, exact match on all 18 fields. (repaired=False).
- **Issues / deviations:** None.
- **Next:** STEP 9 & 10 — Facts extractor & evaluation scripts

---

## STEP 9 — Evaluate on training bills               STATUS: ✅ DONE
- **What was done:** Implemented `source/scripts/evaluate.py` to compare predictions against gold standard JSON files with exact text/date matches and numerical ±1 tolerances.
- **How it was done:** Wrote field-by-field scoring matching grader criteria; prints confusion matrix and accuracy scores.
- **Verification:** Ran `python source/scripts/evaluate.py --pred runs/preview/KESC_0008.json --gold data/gold`: 18/18 fields matched exactly (100.0% accuracy across all scalars and list amounts).
- **Issues / deviations:** None.
- **Next:** STEP 10 — Facts extractor

---

## STEP 10 — Facts extractor                         STATUS: ✅ DONE
- **What was done:** Implemented `extract_facts.py` (Stage S5).
- **How it was done:** Call B with `facts_system.md` extracting usage history, billing history, line items with rate/units, percent split, balance lines, message board; normalizes numbers and dates; scrubs PII from text fields.
- **Verification:** Live extraction on `KESC_0008`: returned exactly 13 usage-history values (April 2025 … April 2026) and percent split `83.39% / 16.61%` (energy_or_charges_pct=83.39, taxes_pct=16.61).
- **Issues / deviations:** None.
- **Next:** STEP 11 — Metrics & safe calculator

---

## STEP 11 — Metrics & safe calculator               STATUS: ✅ DONE
- **What was done:** Implemented `metrics.py` (precomputed derived metrics) and `safecalc.py` (AST-restricted expression evaluator) with full unit test coverage.
- **How it was done:** `metrics.py` computes tax shares, per-unit costs, late fees, date deltas, and usage history statistics in pure Python; `safecalc.py` parses expressions into AST, whitelists functions (`sum`, `min`, `max`, `round`, `mean`, `count_if`), and strictly blocks attribute access, `__import__`, lambdas, and dunder attributes.
- **Verification:** `pytest source\tests\test_safecalc.py` passed (16 passed: injection attempts blocked, DoD KESC_0008 tax share ≈ 16.6% and months above 200 = 2 verified).
- **Issues / deviations:** None.
- **Next:** STEP 12 — Q&A engine

---

## STEP 12 — Q&A engine                              STATUS: ✅ DONE
- **What was done:** Implemented `qa.py` (Stage S7–S10: plan → compute → write → verify) and `test_qa_verifier.py`.
- **How it was done:** Batches 12 questions into 2 LLM calls; executes planned expressions via `safecalc.py`; verifies answers for non-empty text, numeric grounding, absence of Urdu/Arabic characters, PII scrubbing, and mandatory estimate indicators; provides honest deterministic fallback templates.
- **Verification:** Live Q&A verified on `KESC_0008`:
  1. "How much of my bill is taxes?" → "Taxes make up approximately 16.6% of your current bill, totaling PKR 569.62. This includes sales tax (GST) of PKR 520.21, electricity duty (ED) of PKR 29.41, and municipal tax (MUCT) of PKR 20.00."
  2. "How many months in my history went above 200 units?" → "In your usage history, 2 months exceeded 200 units. Specifically, consumption reached 239.0 units in July 2025 and 203.0 units in August 2025."
- **Issues / deviations:** Added question numbers to grounding whitelist so user-stated query thresholds (e.g. 200) pass numeric verification cleanly.
- **Next:** STEP 13 & 14 — Batch pipeline

---

## STEP 13 — CSV I/O                                 STATUS: ✅ DONE
- **What was done:** Implemented `csv_io.py` and unit tests in `test_csv_io.py`.
- **How it was done:** Handles reading templates with BOM tolerance (`utf-8-sig`); atomically writes output CSVs using temporary file swap; encodes single-line JSON with strictly ordered keys per §3.3; handles RFC 4180 quote doubling.
- **Verification:** `pytest source\tests\test_csv_io.py` passed (4 passed).
- **Issues / deviations:** None.
- **Next:** STEP 14 — Pipeline orchestrator

---

## STEP 14 — Pipeline orchestrator                   STATUS: ✅ DONE
- **What was done:** Implemented `pipeline.py` and unit tests in `test_pipeline.py`.
- **How it was done:** Coordinates multi-threaded batch processing with thread-pool concurrency (`MAX_CONCURRENCY`); enforces per-bill fault isolation so missing or corrupted bill images trigger safe fallbacks instead of crashing the batch; saves incremental partial progress to `runs/<ts>/`.
- **Verification:** `pytest source\tests\test_pipeline.py` passed (corrupt and missing images processed gracefully).
- **Issues / deviations:** None.
- **Next:** STEP 15 — CLI

---

## STEP 15 — CLI                                     STATUS: ✅ DONE
- **What was done:** Wired all CLI commands in `source/billdecoder/cli.py` and `source/run.py` (`smoke-test`, `decode`, `batch`, `check`, `evaluate`).
- **How it was done:** Added UTF-8 console output reconfiguration for Windows terminals; connected arguments to `pipeline.run_batch`, `check_submission`, and `evaluate`.
- **Verification:** `python source/run.py --help` runs successfully with zero errors.
- **Issues / deviations:** None.
- **Next:** STEP 16 — Streamlit UI

---

## STEP 16 — Streamlit UI                            STATUS: ✅ DONE
- **What was done:** Built `source/app.py` per spec §11 ("Bill Decoder: Light Up Your Bill") with Women Tech Quest event branding.
- **How it was done:** Implemented Ink-Navy theme (#0B1220) with electric amber (#FFB703) and teal accents; added "Women Tech Quest · Build Track" header badge, subtle footer ("Compete. Create. Connect. • Utility Bill Decoder • Women Tech Quest · Build Track"), and About tab challenge note. 4 tabs: 🔍 Decode, 💬 Ask, 📦 Batch, ℹ️ About.
- **Verification:** Verified app import, layout structure, and branding badges.
- **Issues / deviations:** None.
- **Next:** STEP 17 — Docs & pins

---

## STEP 17 — Docs & pins                             STATUS: ✅ DONE
- **What was done:** Created `source/README.md` with complete setup instructions, CLI commands, architecture summary, and AI usage statement; pinned all dependencies in `source/requirements.txt`.
- **How it was done:** Formatted README strictly matching §13 requirements and H8 rule.
- **Verification:** File present and verified against spec.
- **Issues / deviations:** None.
- **Next:** STEP 18 — Compliance audit

---

## STEP 18 — Compliance audit                        STATUS: ✅ DONE
- **What was done:** Executed automated codebase scan for prohibited terms, unauthorized LLM SDK imports, Pro model IDs, and hardcoded API keys.
- **How it was done:** Grepped across `source/` for `textract`, `analyzeexpense`, `mindee`, `prebuilt-invoice`, `azure`, `openai`, `anthropic`, `gemini-*-pro`, `AIza*`.
- **Verification:** Audit results:
  | Check | Target | Findings | Status |
  |---|---|---|---|
  | Prohibited services | textract, analyzeexpense, mindee, prebuilt-invoice, azure | 0 imports/calls (only in test assertions and README compliance statements) | ✅ PASS |
  | Unauthorized LLMs | openai, anthropic imports | 0 findings | ✅ PASS |
  | Pro model IDs | gemini-*-pro | 0 findings (only Flash-Lite allowed) | ✅ PASS |
  | Hardcoded API keys | AIza[0-9A-Za-z_-]{35} | 0 findings | ✅ PASS |
- **Issues / deviations:** None.
- **Next:** STEP 19 — Packaging scripts

---

## STEP 19 & 20 — Packaging & Full Rehearsal         STATUS: ✅ DONE
- **What was done:** Implemented `scripts/check_submission.py` and `scripts/package_submission.py`; performed dry run packaging rehearsal.
- **How it was done:** `check_submission.py` validates row counts, column headers, valid UTF-8, and PII freedom; `package_submission.py` performs automated secret scanning, enforces exclusions (`.env`, `.venv`, `.cache`, `runs`, `data`), and verifies ZIP size ≤ 15 MB.
- **Verification:** Ran `python source/scripts/package_submission.py` — created `your-submission.zip` (0.08 MB, secret scan passed, valid structure matching §3.11).
- **Issues / deviations:** None.
- **Full test suite:** 162 pytest unit tests passing.
