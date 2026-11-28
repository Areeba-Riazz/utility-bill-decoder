"""
app.py — Interactive Streamlit Dashboard: 'Bill Decoder: Light Up Your Bill' (§11).

Tabs:
1. 🔍 Decode — Upload / sample bill, preview, live stage marks, KPI cards, charges/taxes tables, raw JSON.
2. 💬 Ask — Interactive Q&A on decoded bill with suggested question chips & calculation expanders.
3. 📦 Batch — Batch directory processing with progress bar and CSV downloads.
4. ℹ️ About — Architecture, model allowlist, and privacy assurances.
"""
from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path
from PIL import Image
import streamlit as st

# Add source directory to sys.path
sys.path.insert(0, str(Path(__file__).parent))

from billdecoder.config import get_settings
from billdecoder.csv_io import format_level1_json
from billdecoder.extract_facts import extract_facts
from billdecoder.extract_level1 import extract_level1
from billdecoder.imaging import preprocess
from billdecoder.metrics import compute_metrics
from billdecoder.pipeline import run_batch
from billdecoder.qa import QAEngine, generate_fallback_answer
from billdecoder.schemas import Level1, QAAnswerItem

# Page configuration
st.set_page_config(
    page_title="Bill Decoder · Light Up Your Bill",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom Styling (Ink-navy, surface cards, electric amber, teal accents)
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }
    
    code, pre {
        font-family: 'JetBrains Mono', monospace !important;
    }
    
    .stApp {
        background-color: #0B1220;
        color: #E6EAF2;
    }
    
    .metric-card {
        background-color: #121A2C;
        border: 1px solid rgba(255, 183, 3, 0.2);
        border-radius: 12px;
        padding: 16px;
        text-align: center;
        box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
        margin-bottom: 12px;
    }
    .metric-card:hover {
        border-color: #FFB703;
        box-shadow: 0 4px 16px rgba(255, 183, 3, 0.15);
    }
    .metric-value {
        font-size: 24px;
        font-weight: 700;
        color: #FFB703;
        font-family: 'JetBrains Mono', monospace;
    }
    .metric-label {
        font-size: 13px;
        color: #94A3B8;
        margin-top: 4px;
        text-transform: uppercase;
        letter-spacing: 0.5px;
    }
    
    .chip {
        display: inline-block;
        padding: 3px 8px;
        font-size: 11px;
        font-weight: 600;
        border-radius: 6px;
        margin-right: 6px;
        text-transform: uppercase;
    }
    .chip-energy { background-color: #1E3A8A; color: #93C5FD; }
    .chip-tax { background-color: #4C1D95; color: #DDD6FE; }
    .chip-fpa { background-color: #78350F; color: #FDE68A; }
    .chip-fixed { background-color: #064E3B; color: #A7F3D0; }
    .chip-other { background-color: #374151; color: #D1D5DB; }
    
    .event-badge {
        display: inline-block;
        background: rgba(46, 196, 182, 0.15);
        color: #2EC4B6;
        border: 1px solid rgba(46, 196, 182, 0.4);
        padding: 4px 12px;
        border-radius: 16px;
        font-size: 12px;
        font-weight: 600;
        letter-spacing: 0.5px;
        margin-bottom: 10px;
    }
</style>
""", unsafe_allow_html=True)


def init_session():
    if "decoded_bill" not in st.session_state:
        st.session_state.decoded_bill = None
    if "bill_image_bytes" not in st.session_state:
        st.session_state.bill_image_bytes = None
    if "bill_name" not in st.session_state:
        st.session_state.bill_name = ""


init_session()

# Top Header Banner
st.markdown('<div class="event-badge">⚡ Women Tech Quest · Build Track</div>', unsafe_allow_html=True)
st.title("Bill Decoder: Light Up Your Bill")
st.caption("Upload a Pakistani electricity bill. Understand every rupee with grounded calculations.")

# Sidebar
with st.sidebar:
    st.markdown('<div class="event-badge">Women Tech Quest</div>', unsafe_allow_html=True)
    st.markdown("### ⚡ **Bill Decoder**")
    st.markdown("*Upload an electricity bill. Understand every rupee.*")
    st.divider()

    st.markdown("#### **Runtime Status**")
    try:
        cfg = get_settings()
        st.success(f"**Model:** `{cfg.model_name}`")
        st.caption(f"Fallback: `{cfg.fallback_model_name}`")
        st.caption(f"Key: `{cfg.api_key_masked}`")
    except Exception as e:
        st.error(f"Config check: {e}")

    st.divider()
    st.markdown("#### 🔒 **Privacy Guarantee**")
    st.caption("Personal identifiers (CNIC, names, addresses, account & meter numbers) are strictly excluded from all outputs.")

# Tabs
tab_decode, tab_ask, tab_batch, tab_about = st.tabs([
    "🔍 Decode Bill",
    "💬 Ask Questions",
    "📦 Batch Processing",
    "ℹ️ Architecture & About",
])


# ---------------------------------------------------------------------------
# TAB 1: DECODE
# ---------------------------------------------------------------------------
with tab_decode:
    col_input, col_display = st.columns([1, 2])

    with col_input:
        st.subheader("Bill Input")
        uploaded_file = st.file_uploader("Upload bill image", type=["png", "jpg", "jpeg"])

        train_dir = Path("data/train/bills")
        sample_options = ["None"]
        if train_dir.exists():
            sample_options += [f.name for f in train_dir.iterdir() if f.is_file() and f.suffix.lower() in (".png", ".jpg", ".jpeg")]

        selected_sample = st.selectbox("Or choose a sample bill:", sample_options)

        active_image_bytes = None
        active_bill_name = ""

        if uploaded_file:
            active_image_bytes = uploaded_file.read()
            active_bill_name = Path(uploaded_file.name).stem
        elif selected_sample != "None":
            sample_path = train_dir / selected_sample
            active_image_bytes = sample_path.read_bytes()
            active_bill_name = sample_path.stem

        if active_image_bytes:
            st.image(active_image_bytes, caption=f"Selected: {active_bill_name}", use_container_width=True)
            decode_btn = st.button("⚡ Decode Bill", type="primary", use_container_width=True)
            if decode_btn:
                with st.spinner("Preprocessing & analyzing bill..."):
                    try:
                        # Write to temp file for processing
                        tmp_img = Path("runs/temp_bill.png")
                        tmp_img.parent.mkdir(parents=True, exist_ok=True)
                        tmp_img.write_bytes(active_image_bytes)

                        l1_res, issues, repaired = extract_level1(tmp_img, bill_id=active_bill_name)
                        facts_res = extract_facts(tmp_img, bill_id=active_bill_name)
                        metrics_res = compute_metrics(l1_res, facts_res)

                        st.session_state.decoded_bill = {
                            "l1": l1_res,
                            "facts": facts_res,
                            "metrics": metrics_res,
                            "issues": issues,
                            "repaired": repaired,
                        }
                        st.session_state.bill_name = active_bill_name
                        st.session_state.bill_image_bytes = active_image_bytes
                        st.success("✅ Bill decoded successfully!")
                    except Exception as e:
                        st.error(f"Decode error: {e}")

    with col_display:
        st.subheader("Decoded Information")
        decoded = st.session_state.decoded_bill

        if not decoded:
            st.info("Upload or select a bill and click **Decode Bill** to view extracted data.")
        else:
            l1: Level1 = decoded["l1"]
            m = decoded["metrics"]

            # Stage mark indicators
            st.markdown(
                f"✅ **Level 1 Extracted** · {'🔧 Repaired' if decoded['repaired'] else '✔ Single pass'} · "
                f"Issues: `{len(decoded['issues'])}` · Provider: **{l1.provider or 'Unknown'}**"
            )

            # KPI Grid
            k1, k2, k3, k4 = st.columns(4)
            with k1:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-value">PKR {l1.current_bill:,.2f}</div>
                    <div class="metric-label">Current Bill</div>
                </div>
                """ if l1.current_bill else "<div class='metric-card'><div class='metric-value'>-</div><div class='metric-label'>Current Bill</div></div>", unsafe_allow_html=True)
            with k2:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-value">{l1.units_consumed:g}</div>
                    <div class="metric-label">Units Billed</div>
                </div>
                """ if l1.units_consumed else "<div class='metric-card'><div class='metric-value'>-</div><div class='metric-label'>Units Billed</div></div>", unsafe_allow_html=True)
            with k3:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-value">PKR {l1.payable_within_due_date:,.0f}</div>
                    <div class="metric-label">Payable by Due Date</div>
                </div>
                """ if l1.payable_within_due_date else "<div class='metric-card'><div class='metric-value'>-</div><div class='metric-label'>Payable on time</div></div>", unsafe_allow_html=True)
            with k4:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-value">{l1.due_date or 'N/A'}</div>
                    <div class="metric-label">Due Date</div>
                </div>
                """, unsafe_allow_html=True)

            # Charges & Taxes breakdown
            c_col, t_col = st.columns(2)
            with c_col:
                st.markdown("#### ⚡ Electricity Charges")
                if l1.charges:
                    for ch in l1.charges:
                        st.markdown(f"- **{ch.type}**: PKR {ch.amount:,.2f}")
                    st.markdown(f"**Total Charges:** PKR {l1.total_charges or 0:,.2f}")
                else:
                    st.caption("No charges line items found.")

            with t_col:
                st.markdown("#### 🏛️ Taxes & Government Duties")
                if l1.taxes:
                    for tx in l1.taxes:
                        st.markdown(f"- **{tx.type}**: PKR {tx.amount:,.2f}")
                    st.markdown(f"**Total Taxes:** PKR {l1.total_taxes or 0:,.2f}")
                else:
                    st.caption(f"Total taxes printed: PKR {l1.total_taxes or 0:,.2f}")

            # Raw JSON Expander
            with st.expander("📄 View & Copy Structured JSON (Level 1)", expanded=False):
                json_str = format_level1_json(l1)
                st.code(json_str, language="json")


# ---------------------------------------------------------------------------
# TAB 2: ASK QUESTIONS
# ---------------------------------------------------------------------------
with tab_ask:
    st.subheader("💬 Ask Your Bill")
    decoded = st.session_state.decoded_bill

    if not decoded:
        st.warning("Please decode a bill in the **Decode** tab first.")
    else:
        l1: Level1 = decoded["l1"]
        m = decoded["metrics"]
        facts = decoded["facts"]

        st.markdown("Quick questions:")
        quick_qs = [
            "How much of my bill is taxes?",
            "What is my average cost per unit?",
            "How much extra will I pay if I miss the due date?",
            "What was my highest-usage month?",
        ]
        chosen_q = None
        cols = st.columns(len(quick_qs))
        for idx, qq in enumerate(quick_qs):
            if cols[idx].button(qq, use_container_width=True):
                chosen_q = qq

        user_query = st.text_input("Or enter your question:", value=chosen_q or "")
        if st.button("Answer Question", type="primary") and user_query:
            with st.spinner("Finding answer from bill data..."):
                try:
                    qa_engine = QAEngine()
                    ans_list = qa_engine.answer_questions(
                        questions=[{"question_id": "Q_USER", "question": user_query}],
                        level1=l1,
                        facts=facts,
                        metrics=m,
                    )
                    ans_text = ans_list[0].answer if ans_list else "Unable to generate an answer."
                    st.markdown("### Answer")
                    st.info(ans_text)
                except Exception as ex:
                    # Fallback answer
                    fb = generate_fallback_answer("Q_USER", user_query, l1, m)
                    st.info(fb)


# ---------------------------------------------------------------------------
# TAB 3: BATCH PROCESSING
# ---------------------------------------------------------------------------
with tab_batch:
    st.subheader("📦 Batch Processing")
    st.markdown("Process entire directories of bills and generate graded CSV submissions.")

    b_bills = st.text_input("Bills Directory:", value="data/train/bills")
    b_l1 = st.text_input("Level 1 Template:", value="data/dev/csv/level1.csv")
    b_l2 = st.text_input("Level 2 Template:", value="data/dev/csv/level2.csv")
    b_out = st.text_input("Output Directory:", value="output")

    if st.button("▶️ Run Batch", type="primary"):
        prog_bar = st.progress(0, text="Starting batch...")
        status_box = st.empty()

        def on_event(ev_name: str, payload: dict):
            if ev_name == "bill_started":
                status_box.markdown(f"Processing bill: **{payload.get('bill_id')}**...")
            elif ev_name == "bill_done":
                status_box.markdown(f"✔ Finished bill **{payload.get('bill_id')}**")

        try:
            report = run_batch(
                bills_dir=b_bills,
                level1_template_path=b_l1,
                level2_template_path=b_l2,
                output_dir=b_out,
                on_event=on_event,
            )
            prog_bar.progress(100, text="Batch Complete!")
            st.success(f"Batch completed! Processed {report.total_bills} bills in {report.total_duration_seconds:.1f}s.")
        except Exception as e:
            st.error(f"Batch failed: {e}")


# ---------------------------------------------------------------------------
# TAB 4: ABOUT
# ---------------------------------------------------------------------------
with tab_about:
    st.subheader("ℹ️ Architecture & Compliance")
    st.markdown("""
    **WTQ Utility Bill Decoder** is an agentic, fault-tolerant system built for the **Women Tech Quest · Build Track** challenge.
    It reads electricity bills from **K-Electric (KE)**, **LESCO**, and **IESCO**, extracts structured data, and answers customer questions with grounded arithmetic.
    
    ### Core Principles
    - **Multimodal Reading with Google Gemini Flash-Lite:** `gemini-3.5-flash-lite` (primary) and `gemini-3.1-flash-lite` (fallback).
    - **Zero Prohibited Services:** No Azure Prebuilt Invoice, AWS Textract, or Mindee.
    - **AST-Sandboxed Calculations:** Arithmetic is executed through a restricted Python AST evaluator (`safecalc.py`).
    - **PII Scrubbed:** Automated masking of CNIC, phone numbers, and long numeric runs.
    - **Strict Submission Formats:** Generated outputs match official templates with double-quoted RFC 4180 CSV compliance.
    """)

# Subtle Event Footer
st.markdown("""
<div style="text-align: center; margin-top: 50px; padding: 20px 0; border-top: 1px solid rgba(255,255,255,0.08); color: #64748B; font-size: 13px;">
    <em>Compete. Create. Connect.</em> &nbsp;•&nbsp; <strong>Utility Bill Decoder</strong> &nbsp;•&nbsp; Women Tech Quest · Build Track
</div>
""", unsafe_allow_html=True)
