# Utility Bill Decoder

**Smart Pakistani electricity bill analyzer & plain-English Q&A assistant.**

_Decode K-Electric, LESCO, and IESCO bills into structured data. Ask questions and get verified rupee-accurate answers._

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.65-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)](https://streamlit.io)
[![Gemini AI](https://img.shields.io/badge/Google-Gemini%20Flash--Lite-4285F4?style=flat-square&logo=google&logoColor=white)](https://aistudio.google.com)
[![OpenCV](https://img.shields.io/badge/OpenCV-Preprocessing-5C3EE8?style=flat-square&logo=opencv&logoColor=white)](https://opencv.org)
[![Pydantic](https://img.shields.io/badge/Pydantic-v2-E92063?style=flat-square&logo=pydantic&logoColor=white)](https://docs.pydantic.dev)
[![Tests](https://img.shields.io/badge/pytest-162%20passing-2EA44F?style=flat-square&logo=pytest&logoColor=white)](#testing)

---

## Overview

Pakistani electricity bills are dense, bilingual (English/Urdu), and packed with tariff slabs, fuel price adjustments (FPA), quarterly adjustments, and multiple government taxes. **Utility Bill Decoder** turns messy bill photos, scans, and screenshots into clean, validated JSON and plain-English financial explanations.

It supports bills from **K-Electric (KE)**, **LESCO**, and **IESCO** — combining multimodal Gemini vision with deterministic OpenCV image preprocessing, strict Pydantic schemas, cross-field consistency validation, and an AST-sandboxed Python calculator so the AI never hallucinates arithmetic.

---

## Features

### Multimodal Bill Extraction (Level 1)
Extracts 19 structured fields (`provider`, `tariff`, `sanctioned_load_kw`, `bill_month`, dates, meter readings, `units_consumed`, categorized `charges` & `taxes`, `current_bill`, `arrears`, and due/after-due payable totals) into strict `Level1` Pydantic models (`extra="forbid"`). Missing or obscured fields return `null` rather than guesses.

### Resilient Image Preprocessing & Zoom Repair
- Automatically fixes EXIF orientation, estimates and corrects tilt/skew (0.5°–15°) with OpenCV, upscales low-resolution scans via Lanczos resampling, and enhances faded print using CLAHE contrast normalization.
- Runs 11 detect-only consistency checks (meter delta vs. billed units, charge sums, tax sums, payable sanity, date ordering). When discrepancies appear, a single targeted repair pass re-reads 4 overlapping high-resolution zoomed tiles.

### Grounded Q&A with AST-Sandboxed Math (Level 2)
Ask natural questions like *"How much of my bill is taxes?"* or *"How many months went above 200 units?"*:
1. **Facts Extraction:** Captures 13-month usage/billing history, tariff slabs, and bill split percentages.
2. **Derived Metrics:** Precomputes tax shares, per-unit averages, late-payment surcharges, and usage trends in Python.
3. **Safe Calculator (`safecalc.py`):** Executes planned expressions inside a restricted AST sandbox (`sum`, `min`, `max`, `round`, `mean`, `count_if`) — blocking attribute access, imports, and code injection.
4. **Numeric Grounding Verifier:** Ensures final English answers match computed values, contain no Urdu/Arabic script leakage, and clearly label estimates.

### Privacy-First PII Scrubbing
Automatically strips and masks CNICs, phone numbers, emails, and 10+ digit account/reference runs before data leaves the pipeline, while preserving legitimate currency amounts and unit counts.

### Interactive Dashboard & Batch Pipeline
- **Streamlit UI (`source/app.py`):** Four-tab workspace (**Decode Bill**, **Ask Questions**, **Batch Processing**, **Architecture & About**) with KPI cards, itemized charge/tax breakdowns, and JSON inspection.
- **Fault-Tolerant Batch CLI:** Concurrent thread-pool execution (`MAX_CONCURRENCY`), per-bill error isolation, SHA-256 on-disk caching, token-bucket rate limiting (`<= 12 RPM`), incremental checkpoints in `runs/`, and RFC 4180 CSV export.

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                  Input Bill Image (.png / .jpg)                      │
│               K-Electric (KE) · LESCO · IESCO                        │
└──────────────────────────────────┬───────────────────────────────────┘
                                   │
                                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│  1. Preprocessing (imaging.py)                                       │
│     EXIF Transpose → OpenCV Deskew → Lanczos Resize → CLAHE          │
└──────────────────────────────────┬───────────────────────────────────┘
                                   │
          ┌────────────────────────┴────────────────────────┐
          ▼                                                 ▼
┌──────────────────────────────┐            ┌──────────────────────────┐
│  2. Level 1 Extraction       │            │  3. Facts Extraction     │
│  Gemini Vision + Pydantic    │            │  13-mo history & slabs   │
│  Normalize · PII · Validate  │            └─────────────┬────────────┘
│  ↳ Zoom-tile repair if needed│                          │
└──────────────┬───────────────┘                          │
               └───────────────────┬──────────────────────┘
                                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│  4. Metrics & Sandboxed Q&A (metrics.py · safecalc.py · qa.py)       │
│     Plan → Restricted AST Eval → Plain-English Answer → Grounding    │
└──────────────────────────────────┬───────────────────────────────────┘
                                   │
          ┌────────────────────────┴────────────────────────┐
          ▼                                                 ▼
┌──────────────────────────────┐            ┌──────────────────────────┐
│  Streamlit Web Dashboard     │            │  CLI & Batch CSV Output  │
│  source/app.py               │            │  level1.csv · level2.csv │
└──────────────────────────────┘            └──────────────────────────┘
```

| Layer | Technology |
|---|---|
| **Language & Runtime** | Python 3.11+ (built on Python 3.12) |
| **Web UI** | Streamlit (`source/app.py`) |
| **AI / Vision** | Google Gemini API (`google-genai` SDK) — `gemini-3.5-flash-lite` (primary), `gemini-3.1-flash-lite` (fallback) |
| **Image Processing** | OpenCV (`opencv-python-headless`), Pillow, NumPy |
| **Validation & Schemas** | Pydantic v2, custom AST sandbox (`safecalc.py`) |
| **Caching & Resilience** | SHA-256 disk cache (`.cache/`), token-bucket rate limiter, exponential backoff |
| **Testing** | `pytest` (162 unit & integration tests) |

---

## Getting Started

### Prerequisites

| Requirement | Details |
|---|---|
| **Python** | 3.11 or higher |
| **Google AI Studio** | [Gemini API key](https://aistudio.google.com/) |

---

### 1. Clone the repository

```bash
git clone https://github.com/Areeba-Riazz/utility-bill-decoder.git
cd utility-bill-decoder
```

---

### 2. Create a virtual environment & install dependencies

```bash
python -m venv source/.venv

# Windows
source\.venv\Scripts\activate

# Linux / macOS
source source/.venv/bin/activate

pip install -r source/requirements.txt
```

---

### 3. Configure environment variables

```bash
# Windows (PowerShell)
Copy-Item source\.env.example source\.env

# Linux / macOS
cp source/.env.example source/.env
```

Open `source/.env` and set your Google AI Studio API key:

```env
MODEL_PROVIDER=google
MODEL_NAME=gemini-3.5-flash-lite
FALLBACK_MODEL_NAME=gemini-3.1-flash-lite
API_KEY=your-api-key-here
```

> **Note:** Never commit `source/.env` or expose your real `API_KEY`. It is excluded via `.gitignore`.

---

### 4. Run the Streamlit UI

```bash
streamlit run source/app.py
```

The dashboard opens at `http://localhost:8501`.

---

## CLI Usage

All CLI commands can be run directly from the repository root via `source/run.py`:

```bash
# 1. Verify API key, model allowlist, and JSON vision mode
python source/run.py smoke-test

# 2. Decode a single bill (and optionally ask a question)
python source/run.py decode --bill train/bills/KESC_0008.png
python source/run.py decode --bill train/bills/KESC_0008.png --ask "How much of my bill is taxes?"

# 3. Run batch extraction & Q&A across a directory
python source/run.py batch \
  --bills test/bills \
  --level1-template test/csv/level1.csv \
  --level2-template test/csv/level2.csv \
  --output-dir output

# 4. Validate generated CSV outputs
python source/run.py check --output-dir output --expected-bills 10
```

| Command | Description |
|---|---|
| `smoke-test` | Verifies `.env`, model allowlist, text call, and image+JSON mode |
| `decode` | Runs Level 1 extraction (and optional `--ask` Q&A) on one bill image |
| `batch` | Processes a directory of bills into `level1.csv` and `level2.csv` |
| `check` | Validates CSV headers, row counts, UTF-8 encoding, and PII rules |
| `evaluate` | Compares predicted `level1.csv` / JSON outputs against gold JSON files |

---

## Testing

```bash
python -m pytest source/tests -q
```

The suite (`162` tests) covers:
- **Config & Allowlist:** Environment parsing and strict Flash-Lite model enforcement
- **Schemas & CSV I/O:** Strict Pydantic v2 field ordering, BOM handling, atomic RFC 4180 writes
- **Normalization & PII:** Currency/`CR` credit parsing, day-first dates, CNIC/phone/digit masking
- **Validation & Repair:** All 11 cross-consistency rules and repair candidate selection
- **Safe Calculator & Q&A:** AST injection blocking, numeric grounding, and fallback templates
- **LLM Client & Pipeline:** Retry/fallback behavior, fault isolation on corrupt/missing images

---

## Project Structure

```
utility-bill-decoder/
├── source/
│   ├── app.py                   # Streamlit dashboard (Decode, Ask, Batch, About)
│   ├── run.py                   # CLI entry point
│   ├── requirements.txt         # Pinned Python dependencies
│   ├── .env.example             # Environment variable template
│   ├── billdecoder/
│   │   ├── config.py            # Settings & model allowlist enforcement
│   │   ├── schemas.py           # Strict Pydantic v2 models (Level1, Facts, QA)
│   │   ├── imaging.py           # EXIF fix, OpenCV deskew, CLAHE, zoom tiling
│   │   ├── extract_level1.py    # Level 1 multimodal extractor + repair loop
│   │   ├── extract_facts.py     # 13-month history & tariff facts extractor
│   │   ├── normalize.py         # Currency, date, provider, and enum normalizers
│   │   ├── pii.py               # CNIC, phone, email, and digit-run scrubber
│   │   ├── validate.py          # 11 detect-only consistency checks
│   │   ├── metrics.py           # Pure-Python derived bill metrics
│   │   ├── safecalc.py          # Restricted AST arithmetic evaluator
│   │   ├── qa.py                # Q&A planner, generator, and verifier
│   │   ├── csv_io.py            # Template reader & atomic RFC 4180 CSV writer
│   │   ├── cache.py             # SHA-256 prompt-versioned disk cache
│   │   ├── pipeline.py          # Concurrent batch orchestrator
│   │   ├── cli.py               # CLI subcommands
│   │   ├── llm/                 # Gemini client & token-bucket rate limiter
│   │   └── prompts/             # Versioned system prompts
│   ├── scripts/                 # Submission check, evaluation, and packaging utilities
│   └── tests/                   # 162 pytest unit & pipeline tests
├── train/                       # Sample training bill images (KE, LESCO, IESCO)
├── test/                        # Sample test bill images & CSV templates
├── output/                      # Generated Level 1 & Level 2 CSV outputs
└── demo/                        # Demo screen recording
```

---

## Security & AI Usage

- **API Keys:** Keep real credentials exclusively inside `source/.env` (gitignored); only commit `source/.env.example`.
- **PII Protection:** Personal identifiers (names, addresses, CNICs, phone numbers, meter/account numbers) are scrubbed from all outputs.
- **Runtime Models:** Google Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`) with automatic fallback to Gemini 3.1 Flash-Lite (`gemini-3.1-flash-lite`) via the official `google-genai` SDK. No third-party OCR or invoice-extraction APIs are used.

---

*This project was built as part of the Women Tech Quest 2026 competition by 10Pearls — Utility Bill Decoder.*
