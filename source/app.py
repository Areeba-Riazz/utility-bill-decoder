"""
app.py — Interactive Streamlit Dashboard for Utility Bill Decoder.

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
import csv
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
from ui.theme import get_theme_css
from ui.layout import render_header, render_sidebar, render_steps
from ui.components import (
    amount_due_card,
    charge_name,
    due_date_status,
    format_bill_date,
    format_money,
    kv_table,
    money_breakdown_bar,
    plain_issue_message,
    provider_name,
    status_pill,
    warning_row,
)

# Page configuration
st.set_page_config(
    page_title="Bill Decoder · Pakistan",
    page_icon="🇵🇰",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(get_theme_css(), unsafe_allow_html=True)


def init_session():
    if "decoded_bill" not in st.session_state:
        st.session_state.decoded_bill = None
    if "bill_image_bytes" not in st.session_state:
        st.session_state.bill_image_bytes = None
    if "bill_name" not in st.session_state:
        st.session_state.bill_name = ""
    if "user_question" not in st.session_state:
        st.session_state.user_question = ""
    if "question_answer" not in st.session_state:
        st.session_state.question_answer = None
    if "answered_question" not in st.session_state:
        st.session_state.answered_question = ""


init_session()

render_header()
render_sidebar()

# Tabs
TAB_DECODE_LABEL = "Decode Bill"
TAB_ASK_LABEL = "Ask Questions"
STATUS_REVIEW = "Needs review"
STATUS_EXTRACTED = "Extracted"
LEVEL1_CSV = "level1.csv"
LEVEL2_CSV = "level2.csv"


def go_to_decode_tab() -> None:
    st.session_state["main_tabs"] = TAB_DECODE_LABEL


def ask_suggested_question(question: str) -> None:
    st.session_state["user_question"] = question
    st.session_state["question_answer"] = None
    st.session_state["answered_question"] = ""
    st.session_state["main_tabs"] = TAB_ASK_LABEL


tab_decode, tab_ask, tab_batch, tab_about = st.tabs([
    TAB_DECODE_LABEL,
    TAB_ASK_LABEL,
    "Batch",
    "About",
], key="main_tabs", on_change="rerun", default=TAB_DECODE_LABEL)


# ---------------------------------------------------------------------------
# TAB 1: DECODE
# ---------------------------------------------------------------------------
with tab_decode:
    decoded = st.session_state.decoded_bill

    if not decoded:
        left, center, right = st.columns([1, 4, 1])
        with center:
            st.markdown("""
            <section class="welcome-panel">
                <div class="welcome-copy">
                    <span class="welcome-kicker">A clearer way to understand your bill</span>
                    <h1>Your electricity bill, made simple.</h1>
                    <p>See what you owe, where your money goes, and what the numbers mean — all from one clear photo.</p>
                    <div class="provider-chips" aria-label="Supported providers">
                        <span>IESCO</span><span>LESCO</span><span>K-Electric</span>
                    </div>
                </div>
                <div class="bill-illustration" aria-hidden="true">
                    <div class="bill-illustration-top"><span></span><span></span><span></span></div>
                    <div class="bill-illustration-title">MONTHLY BILL</div>
                    <div class="bill-illustration-total">PKR <b>—</b></div>
                    <div class="bill-illustration-lines"><i></i><i></i><i></i></div>
                    <div class="bill-illustration-stamp">CLEAR<br>AT A GLANCE</div>
                </div>
            </section>
            <div class="benefit-grid">
                <div class="benefit-card"><span class="benefit-icon">01</span><div><strong>Know what is due</strong><small>Amount, units and due date together</small></div></div>
                <div class="benefit-card"><span class="benefit-icon">02</span><div><strong>Understand each charge</strong><small>Taxes and adjustments in plain words</small></div></div>
                <div class="benefit-card"><span class="benefit-icon">03</span><div><strong>Ask with confidence</strong><small>Answers grounded in your bill</small></div></div>
            </div>
            """, unsafe_allow_html=True)

            st.markdown('<div class="section-divider"><span>START WITH A BILL</span></div>', unsafe_allow_html=True)
            with st.container(border=True, key="upload-section"):
                st.markdown("### Upload a photo or scan")
                st.caption("A straight, well-lit image works best. Your personal identifiers are excluded from results.")
                uploaded_file = st.file_uploader(
                    "Drop your bill photo here or browse",
                    type=["png", "jpg", "jpeg"],
                    help="PNG or JPG, up to 200MB.",
                )

            repo_root = Path(__file__).resolve().parent.parent
            sample_dir = repo_root / "train" / "bills"
            if not sample_dir.exists():
                sample_dir = repo_root / "data" / "train" / "bills"
            sample_paths = sorted(
                path for path in sample_dir.iterdir()
                if sample_dir.exists() and path.is_file() and path.suffix.lower() in (".png", ".jpg", ".jpeg")
            ) if sample_dir.exists() else []

            selected_sample = None
            if sample_paths:
                st.markdown('<div class="section-divider"><span>OR EXPLORE A SAMPLE</span></div>', unsafe_allow_html=True)
                st.markdown("### No bill handy? Take a look around")
                st.caption("Choose a demo bill to see how the breakdown works.")

                def sample_label(path: Path) -> str:
                    stem = path.stem
                    if stem.startswith("KESC"):
                        provider = "K-Electric"
                    elif stem.startswith("LESCO"):
                        provider = "LESCO"
                    elif stem.startswith("IESCO"):
                        provider = "IESCO"
                    else:
                        provider = "Sample"
                    return f"{provider} · {stem}"

                selected_sample = st.radio(
                    "Sample bills",
                    options=[None, *sample_paths],
                    format_func=lambda path: "Choose a sample" if path is None else sample_label(path),
                    horizontal=True,
                    label_visibility="collapsed",
                )

            active_image_bytes = None
            active_bill_name = ""
            if uploaded_file:
                active_image_bytes = uploaded_file.read()
                active_bill_name = Path(uploaded_file.name).stem
            elif selected_sample is not None:
                active_image_bytes = selected_sample.read_bytes()
                active_bill_name = selected_sample.stem

            if active_image_bytes:
                st.image(active_image_bytes, caption=f"Selected bill: {active_bill_name}", use_container_width=True)
                decode_btn = st.button("Decode Bill", type="primary", use_container_width=True)
                if decode_btn:
                    with st.spinner("Reading your bill and checking the numbers..."):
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
                            st.session_state.question_answer = None
                            st.session_state.answered_question = ""
                            st.success("Bill decoded successfully.")
                            st.rerun()
                        except Exception as e:
                            st.error(f"We couldn't read this bill. Please try a clearer image. Details: {e}")

            st.markdown('<div class="section-divider"><span>THREE SIMPLE STEPS</span></div>', unsafe_allow_html=True)
            render_steps()
    else:
        l1: Level1 = decoded["l1"]
        left, right = st.columns([1, 1.85], gap="large")

        with left:
            with st.container(border=True, key="bill-preview"):
                st.image(
                    st.session_state.bill_image_bytes,
                    caption=f"Bill preview · {st.session_state.bill_name}",
                    use_container_width=True,
                )
                if st.button("Replace bill", use_container_width=True):
                    st.session_state.decoded_bill = None
                    st.session_state.bill_image_bytes = None
                    st.session_state.bill_name = ""
                    st.session_state.question_answer = None
                    st.session_state.answered_question = ""
                    st.rerun()

        with right:
            bill_month = format_bill_date(l1.bill_month)
            provider = provider_name(l1.provider)
            issues = decoded.get("issues", [])
            pill = status_pill(STATUS_REVIEW, "warn", "!") if issues else status_pill(STATUS_EXTRACTED, "ok", "✓")
            st.markdown(
                f'<div class="summary-row"><span class="summary-provider">{provider}</span>'
                f'<span class="summary-month">{bill_month}</span>{pill}</div>',
                unsafe_allow_html=True,
            )
            with st.expander("What was checked?", expanded=False):
                st.caption(f"Extraction pass: {'Targeted recheck' if decoded.get('repaired') else 'Standard review'} · {len(issues)} item(s) flagged for review.")

            amount_due = l1.payable_within_due_date if l1.payable_within_due_date is not None else l1.current_bill
            due_label, due_tone, due_icon = due_date_status(l1.due_date)
            current_bill_label = None
            if (
                l1.current_bill is not None
                and amount_due is not None
                and abs(l1.current_bill - amount_due) > 0.01
            ):
                current_bill_label = format_money(l1.current_bill)
            due_card = amount_due_card(
                format_money(amount_due),
                f"{l1.units_consumed:g} kWh" if l1.units_consumed is not None else "Units not shown",
                format_bill_date(l1.due_date),
                due_label,
                due_tone,
                due_icon,
                current_bill_label,
            )
            st.markdown(due_card, unsafe_allow_html=True)

            st.markdown("### Where your money goes")
            energy_total = sum(item.amount for item in l1.charges if item.type == "energy")
            other_charges = sum(item.amount for item in l1.charges if item.type != "energy")
            tax_total = l1.total_taxes if l1.total_taxes is not None else sum(item.amount for item in l1.taxes)
            st.markdown(money_breakdown_bar(energy_total, tax_total, other_charges), unsafe_allow_html=True)

            charge_rows = [
                (charge_name(item.type), format_money(item.amount), item.type)
                for item in l1.charges
            ]
            tax_rows = [
                (charge_name(item.type), format_money(item.amount), item.type)
                for item in l1.taxes
            ]
            charge_total = format_money(l1.total_charges)
            tax_total_label = format_money(l1.total_taxes)
            charge_col, tax_col = st.columns(2, gap="medium")
            with charge_col:
                st.markdown("### Electricity charges")
                if charge_rows:
                    st.markdown(kv_table(charge_rows, ("Total charges", charge_total)), unsafe_allow_html=True)
                else:
                    st.caption("No itemized electricity charges were found.")
            with tax_col:
                st.markdown("### Taxes & duties")
                if tax_rows:
                    st.markdown(kv_table(tax_rows, ("Total taxes", tax_total_label)), unsafe_allow_html=True)
                else:
                    st.markdown(kv_table([], ("Total taxes", tax_total_label)), unsafe_allow_html=True)

            if issues:
                st.markdown("### Things to double-check")
                issue_markup = "".join(warning_row(plain_issue_message(issue)) for issue in issues)
                st.markdown(f'<div class="detail-card">{issue_markup}</div>', unsafe_allow_html=True)

            st.markdown("### Questions you can ask")
            suggested_cols = st.columns(2)
            suggested_questions = ["Why is my bill high?", "What taxes am I paying?"]
            for index, question in enumerate(suggested_questions):
                suggested_cols[index].button(
                    question,
                    key=f"decode_suggestion_{index}",
                    use_container_width=True,
                    on_click=ask_suggested_question,
                    args=(question,),
                )

            with st.expander("View structured bill data", expanded=False):
                st.code(format_level1_json(l1), language="json")


# ---------------------------------------------------------------------------
# TAB 2: ASK QUESTIONS
# ---------------------------------------------------------------------------
with tab_ask:
    st.subheader("Ask questions about your bill")
    decoded = st.session_state.decoded_bill

    if not decoded:
        st.markdown(
            '<div class="detail-card"><strong>Add a bill to get started</strong>'
            '<p class="muted-copy">Your answers will be grounded in the bill you upload or select.</p></div>',
            unsafe_allow_html=True,
        )
        st.button("Go to Decode Bill", type="primary", on_click=go_to_decode_tab)
    else:
        l1: Level1 = decoded["l1"]
        m = decoded["metrics"]
        facts = decoded["facts"]

        st.caption("Based on the bill you uploaded. Choose a suggestion or write your own question.")
        quick_qs = [
            "How much of my bill is taxes?",
            "What is my average cost per unit?",
            "How much extra will I pay if I miss the due date?",
            "What was my highest-usage month?",
        ]
        cols = st.columns(len(quick_qs))
        for idx, qq in enumerate(quick_qs):
            if cols[idx].button(qq, use_container_width=True):
                st.session_state.user_question = qq
                st.session_state.question_answer = None
                st.session_state.answered_question = ""

        user_query = st.text_input(
            "Or enter your question:",
            key="user_question",
            placeholder="For example: How much of my bill is taxes?",
        )
        if st.button("Get answer", type="primary"):
            if not user_query.strip():
                st.warning("Enter a question or choose one of the suggestions above.")
            else:
                with st.spinner("Finding an answer from your bill..."):
                    try:
                        qa_engine = QAEngine()
                        ans_list = qa_engine.answer_questions(
                            questions=[{"question_id": "Q_USER", "question": user_query.strip()}],
                            level1=l1,
                            facts=facts,
                            metrics=m,
                        )
                        st.session_state.question_answer = (
                            ans_list[0].answer if ans_list else "Unable to generate an answer."
                        )
                    except Exception:
                        st.session_state.question_answer = generate_fallback_answer(
                            "Q_USER", user_query.strip(), l1, m
                        )
                    st.session_state.answered_question = user_query.strip()

        if st.session_state.question_answer:
            with st.chat_message("assistant"):
                st.markdown(f"**{st.session_state.answered_question}**")
                st.markdown(st.session_state.question_answer)
                st.caption("Based on your uploaded bill")


# ---------------------------------------------------------------------------
# TAB 3: BATCH PROCESSING
# ---------------------------------------------------------------------------
with tab_batch:
    st.subheader("Process a folder of bills")
    st.markdown("Run the same bill-reading workflow across a directory and download the generated CSV files.")

    with st.container(border=True):
        st.markdown("#### Batch inputs")
        st.caption("Choose the directory and templates already available in your project.")
        repo_root = Path(__file__).resolve().parent.parent
        b_bills = st.text_input("Bills directory", value=str(repo_root / "train" / "bills"))
        b_l1 = st.text_input("Level 1 template", value=str(repo_root / "test" / "csv" / LEVEL1_CSV))
        b_l2 = st.text_input("Level 2 template", value=str(repo_root / "test" / "csv" / LEVEL2_CSV))
        b_out = st.text_input("Output folder", value=str(repo_root / "output"))

    report = None
    if st.button("Run batch", type="primary"):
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
            st.success(f"Batch complete — {report.total_bills} bills processed in {report.total_duration_seconds:.1f}s.")
        except Exception as e:
            st.error(f"Batch couldn't be completed. Check the selected folders and try again. Details: {e}")

    if report is not None:
        summary_cols = st.columns(3)
        summary_cols[0].metric("Bills processed", report.total_bills)
        summary_cols[1].metric("Completed", report.successful_bills)
        needs_attention = sum(
            bool(item.get("error") or item.get("issues"))
            for item in report.bill_reports
        )
        summary_cols[2].metric("Needs review", needs_attention)

        level1_path = Path(b_out) / LEVEL1_CSV
        table_rows = []
        report_by_id = {item.get("bill_id"): item for item in report.bill_reports}
        if level1_path.exists():
            with level1_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
                for row in csv.DictReader(csv_file):
                    try:
                        bill_data = json.loads(row.get("json", "{}"))
                    except (TypeError, json.JSONDecodeError):
                        bill_data = {}
                    bill_id = row.get("bill_id", "")
                    bill_report = report_by_id.get(bill_id, {})
                    has_issues = bool(bill_report.get("issues")) or bool(bill_report.get("error"))
                    amount_due_value = bill_data.get("payable_within_due_date")
                    if amount_due_value is None:
                        amount_due_value = bill_data.get("current_bill")
                    table_rows.append({
                        "Bill": bill_id,
                        "Provider": provider_name(bill_data.get("provider")),
                        "Amount due": format_money(amount_due_value),
                        "Due date": format_bill_date(bill_data.get("due_date")),
                        "Status": STATUS_REVIEW if has_issues else STATUS_EXTRACTED,
                    })

        if table_rows:
            st.markdown("### Bill results")
            st.dataframe(table_rows, hide_index=True, use_container_width=True)

        download_cols = st.columns(2)
        for col, filename, label in (
            (download_cols[0], LEVEL1_CSV, "Download bill details"),
            (download_cols[1], LEVEL2_CSV, "Download answers"),
        ):
            file_path = Path(b_out) / filename
            if file_path.is_file():
                col.download_button(
                    label,
                    data=file_path.read_bytes(),
                    file_name=filename,
                    mime="text/csv",
                    use_container_width=True,
                )


# ---------------------------------------------------------------------------
# TAB 4: ABOUT
# ---------------------------------------------------------------------------
with tab_about:
    st.subheader("About Bill Decoder")
    st.markdown("""
    Bill Decoder turns a photo of a Pakistani electricity bill into a clearer summary of charges, taxes, units, and due dates. You can ask questions using the extracted bill details. Personal identifiers are masked from outputs.
    """)
    with st.expander("How bill reading works", expanded=False):
        st.markdown("""
        <div class="architecture-flow" aria-label="Bill image to grounded bill summary">
            <span>Bill photo</span><b>→</b><span>Prepare image</span><b>→</b>
            <span>Read details</span><b>→</b><span>Check totals</span><b>→</b><span>Explain clearly</span>
        </div>
        """, unsafe_allow_html=True)
        st.markdown("""
        1. **Prepare the image** so printed details are easier to inspect.
        2. **Read and validate bill fields** with a multimodal model and structured checks.
        3. **Calculate summaries in code** and verify answers against extracted values.
        """)
    with st.expander("Privacy and safeguards", expanded=False):
        st.markdown("""
        Personal identifiers such as CNIC, phone numbers, names, addresses, and account or meter numbers are excluded from outputs. Arithmetic is evaluated in a restricted expression sandbox, and unclear bill values are not intentionally guessed.
        """)
    with st.expander("Technical details", expanded=False):
        st.markdown("""
        - Providers: K-Electric, LESCO, and IESCO.
        - Model provider: Google Gemini Flash-Lite, with the configured fallback model.
        - Outputs: structured bill details and grounded plain-language answers.
        - Submission files: RFC 4180 CSV format.
        """)

