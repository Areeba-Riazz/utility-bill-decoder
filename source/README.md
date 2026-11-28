# Utility Bill Decoder (WTQ Build Track)

Reads K-Electric (KE), LESCO, and IESCO Pakistani electricity bill images, extracts structured non-identifying JSON data (Level 1), and answers customer questions in clear, friendly English with verified arithmetic (Level 2).

---

## Requirements
- Python 3.12 (Python 3.11+ supported)
- Google AI Studio API key 

---

## Setup
```bash
# Clone or navigate to the repository:
cd utility-bill-decoder

# Create and activate virtual environment:
python -m venv source/.venv
# On Windows:
source\.venv\Scripts\activate
# On Linux/macOS:
source source/.venv/bin/activate

pip install -r source/requirements.txt
cp source/.env.example source/.env     # Then put your API key in source/.env (never commit or share .env)
```

---

## Command Execution Guide
Commands can be executed either from the **repository root** (recommended) or from within the **`source/`** directory.

### Running from the Repository Root (Standard):
```bash
# 1. Verify key and model
python source/run.py smoke-test

# 2. Decode a single bill
python source/run.py decode --bill data/train/bills/KESC_0008.png
python source/run.py decode --bill data/train/bills/KESC_0008.png --ask "How much of my bill is taxes?"

# 3. Main graded batch command
python source/run.py batch \
  --bills data/test/bills \
  --level1-template data/test/csv/level1.csv \
  --level2-template data/test/csv/level2.csv \
  --output-dir output

# 4. Validate output submission CSVs
python source/run.py check --output-dir output

# 5. Interactive UI
streamlit run source/app.py
```

### Running from within the `source/` Directory:
```bash
cd source
python run.py smoke-test
python run.py decode --bill ../data/train/bills/KESC_0008.png
python run.py batch \
  --bills ../data/test/bills \
  --level1-template ../data/test/csv/level1.csv \
  --level2-template ../data/test/csv/level2.csv \
  --output-dir ../output
python run.py check --output-dir ../output
streamlit run app.py
```

---

## How It Works
The pipeline follows a resilient multi-stage architecture:
1. **Preprocessing (`imaging.py`):** Fixes EXIF rotation, estimates deskew angles (0.5°–15°) via OpenCV, normalizes contrast with CLAHE, and generates zoomed crops.
2. **Level 1 Extraction (`extract_level1.py`):** Uses Gemini Flash-Lite vision with structured JSON schema.
3. **Normalization & PII Scrubbing (`normalize.py`, `pii.py`):** Formats currencies, dates, negative credit balances (`CR`), and scrubs personal identifiers (CNIC, phone, 10+ digit runs).
4. **Validation & Targeted Repair (`validate.py`):** Detect-only validator checks 11 cross-consistency rules (units vs meter readings, charge sums, tax sums). If inconsistencies are flagged, a single repair pass re-reads high-resolution zoomed tiles.
5. **Facts Extraction (`extract_facts.py`):** Extracts 13-month usage history, billing history, and printed slab rates for Level 2 Q&A.
6. **Derived Metrics (`metrics.py`):** Computes tax shares, per-unit costs, and historical statistics in pure Python.
7. **Level 2 Q&A (`qa.py`, `safecalc.py`):** Plans questions, evaluates expressions in a restricted AST sandbox, writes English answers, and validates numeric grounding.

---

## Key Design Decisions
- **Model where it adds value, code everywhere else:** Gemini performs multimodal vision reading and natural language generation. Code handles arithmetic, validation, rate limiting, and formatting.
- **Detect-only validation:** Validators detect inconsistencies and request targeted visual re-reads; they never silently mutate or force printed amounts to match.
- **Null over guessing:** If a field is covered by grey boxes or unreadable, `null` is returned honestly.
- **Safe expression sandbox:** Calculations are executed through a restricted AST evaluator (`safecalc.py`) preventing arithmetic hallucinations and code injection.
- **On-disk caching & rate-limiting:** SHA-256 caching (`cache.py`) prevents duplicate API calls and stays well within the free-tier quota (<= 12 requests/minute).

---

## Project Structure
```
wtq-bill-decoder/
├── output/
│   ├── level1.csv
│   └── level2.csv
├── source/
│   ├── README.md
│   ├── .env.example
│   ├── requirements.txt
│   ├── run.py
│   ├── app.py
│   ├── billdecoder/
│   │   ├── config.py
│   │   ├── schemas.py
│   │   ├── imaging.py
│   │   ├── normalize.py
│   │   ├── pii.py
│   │   ├── validate.py
│   │   ├── extract_level1.py
│   │   ├── extract_facts.py
│   │   ├── metrics.py
│   │   ├── safecalc.py
│   │   ├── qa.py
│   │   ├── csv_io.py
│   │   ├── cache.py
│   │   ├── pipeline.py
│   │   └── cli.py
│   ├── scripts/
│   │   ├── check_submission.py
│   │   ├── package_submission.py
│   │   └── evaluate.py
│   └── tests/
└── demo/
```

---

## AI Usage Statement
- **Models used at runtime:**
  - Primary: Google Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`)
  - Fallback: Google Gemini 3.1 Flash-Lite (`gemini-3.1-flash-lite`)
- **APIs:** Google Gemini API via official `google-genai` Python SDK
- **Services:** Google AI Studio
- **OCR / invoice-extraction services:** none
- **AI tools used to write the code:** Antigravity
