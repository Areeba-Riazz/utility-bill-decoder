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
    page_title="Bill Decoder · Pakistan",
    page_icon="🇵🇰",
    layout="wide",
    initial_sidebar_state="expanded",
)

appearance_mode = st.sidebar.radio(
    "Appearance",
    ["Light", "Dark"],
    horizontal=True,
    key="appearance_mode",
    help="Choose the color theme for the dashboard.",
)

theme_overrides = """
:root {
    color-scheme: light;
    --green-950: #082f24; --green-900: #0b3d2e; --green-800: #14543e;
    --green-700: #1c6b4c; --green-100: #e8f2eb; --gold: #d7a83e;
    --ink: #1c2b24; --muted: #56665c; --paper: #f5f7f2;
    --surface: #ffffff; --line: #d5dfd5;
}
.stApp, [data-testid="stAppViewContainer"] { background: var(--paper) !important; color: var(--ink) !important; }
[data-testid="stHeader"] { background: rgba(245,247,242,.96) !important; }
[data-testid="stSidebar"] { background: #eaf1e9 !important; border-right: 1px solid var(--line) !important; }
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
[data-testid="stSidebar"] label, [data-testid="stSidebar"] [role="radiogroup"] { color: var(--ink) !important; }
[data-testid="stSidebar"] [data-testid="stAlert"] { background: #e0eee2 !important; border: 1px solid #bfd4c2 !important; }
[data-testid="stSidebar"] [data-testid="stAlert"] * { color: #174b31 !important; }
input[type="radio"], input[type="checkbox"] { accent-color: var(--green-700) !important; }
[data-testid="stAppViewContainer"] [data-testid="stMarkdownContainer"] p,
[data-testid="stAppViewContainer"] [data-testid="stText"],
[data-testid="stAppViewContainer"] label,
[data-testid="stAppViewContainer"] [data-testid="stCaptionContainer"] { color: var(--ink) !important; }
[data-testid="stCaptionContainer"] { color: var(--muted) !important; }
h1, h2, h3, h4, [data-testid="stSubheader"] { color: var(--ink) !important; }
.hero h1 { color: #ffffff !important; }
.hero-copy { color: #e4eee8 !important; }
.hero-eyebrow { color: #f0cf75 !important; }
.hero-note { color: #fff0c4 !important; }
[data-testid="stTabs"] button[role="tab"] { color: #526258 !important; }
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] { color: var(--green-800) !important; }
.metric-card, .soft-card, [data-testid="stMetric"], [data-testid="stExpander"],
[data-testid="stVerticalBlockBorderWrapper"] { background: var(--surface) !important; border-color: var(--line) !important; }
.metric-value { color: var(--green-900) !important; }
.metric-label, .section-kicker { color: var(--muted) !important; }
.soft-card strong { color: var(--green-900) !important; }
.app-footer { color: var(--muted) !important; border-color: var(--line) !important; }
[data-testid="stFileUploader"] section { background: var(--surface) !important; border-color: #8aa994 !important; }
[data-testid="stFileUploader"] section * { color: var(--ink) !important; }
[data-testid="stFileUploader"] button { background: var(--green-100) !important; color: var(--green-900) !important; border: 1px solid #9bb9a3 !important; }
[data-testid="stFileUploader"] button:hover { background: #dcebe0 !important; border-color: var(--green-700) !important; }
[data-testid="stSelectbox"] [data-baseweb="select"] > div,
[data-testid="stSelectbox"] [role="combobox"] { background: var(--surface) !important; color: var(--ink) !important; border-color: var(--line) !important; }
[data-testid="stSelectbox"] [role="combobox"] *,
[data-testid="stSelectbox"] [data-baseweb="select"] svg { color: var(--ink) !important; fill: var(--ink) !important; }
[data-baseweb="popover"], [data-baseweb="menu"], [role="listbox"] { background: var(--surface) !important; border-color: var(--line) !important; }
[role="option"], [role="option"] * { color: var(--ink) !important; }
[role="option"][aria-selected="true"] { background: var(--green-100) !important; }
[data-testid="stButton"] button { background: var(--surface) !important; color: var(--green-900) !important; border: 1px solid var(--line) !important; }
[data-testid="stButton"] button[kind="primary"] { background: var(--green-800) !important; color: #ffffff !important; border-color: var(--green-800) !important; }
[data-baseweb="input"] > div, [data-baseweb="select"] > div,
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input,
[data-testid="stTextArea"] textarea { background: var(--surface) !important; color: var(--ink) !important; border-color: var(--line) !important; }
[data-testid="stTextInput"] input::placeholder, [data-testid="stTextArea"] textarea::placeholder { color: #68786d !important; }
[data-testid="stAlert"] { color: var(--ink) !important; }
[data-testid="stAlert"] p { color: inherit !important; }
[data-testid="stAlert"] [data-testid="stMarkdownContainer"] { color: inherit !important; }
""" if appearance_mode == "Light" else """
:root {
    color-scheme: dark;
    --green-950: #071a13; --green-900: #d8eee0; --green-800: #a9dec0;
    --green-700: #88c8a4; --green-100: #20372a; --gold: #e0b84f;
    --ink: #e8efe9; --muted: #b0bdb4; --paper: #101914;
    --surface: #18231c; --line: #36483d;
}
.stApp, [data-testid="stAppViewContainer"] { background: var(--paper) !important; color: var(--ink) !important; }
[data-testid="stHeader"] { background: rgba(16,25,20,.96) !important; }
[data-testid="stSidebar"] { background: #141f18 !important; border-right: 1px solid var(--line) !important; }
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"],
[data-testid="stSidebar"] label, [data-testid="stSidebar"] [role="radiogroup"] { color: var(--ink) !important; }
[data-testid="stSidebar"] [data-testid="stAlert"] { background: #20372a !important; border: 1px solid #3c6348 !important; }
[data-testid="stSidebar"] [data-testid="stAlert"] * { color: #c7ead2 !important; }
input[type="radio"], input[type="checkbox"] { accent-color: var(--green-700) !important; }
[data-testid="stAppViewContainer"] [data-testid="stMarkdownContainer"] p,
[data-testid="stAppViewContainer"] [data-testid="stText"],
[data-testid="stAppViewContainer"] label,
[data-testid="stAppViewContainer"] [data-testid="stCaptionContainer"] { color: var(--ink) !important; }
[data-testid="stCaptionContainer"] { color: var(--muted) !important; }
h1, h2, h3, h4, [data-testid="stSubheader"] { color: var(--ink) !important; }
.hero h1 { color: #ffffff !important; }
.hero-copy { color: #e4eee8 !important; }
.hero-eyebrow { color: #f0cf75 !important; }
.hero-note { color: #fff0c4 !important; }
[data-testid="stTabs"] button[role="tab"] { color: #bdc9c0 !important; }
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] { color: #f0c65b !important; }
.metric-card, .soft-card, [data-testid="stMetric"], [data-testid="stExpander"],
[data-testid="stVerticalBlockBorderWrapper"] { background: var(--surface) !important; border-color: var(--line) !important; }
.metric-value { color: #b8e3c7 !important; }
.metric-label, .section-kicker { color: var(--muted) !important; }
.soft-card strong { color: #b8e3c7 !important; }
.app-footer { color: var(--muted) !important; border-color: var(--line) !important; }
[data-testid="stFileUploader"] section { background: var(--surface) !important; border-color: #668873 !important; }
[data-testid="stFileUploader"] section * { color: var(--ink) !important; }
[data-testid="stFileUploader"] button { background: #20372a !important; color: #e8efe9 !important; border: 1px solid #668873 !important; }
[data-testid="stFileUploader"] button:hover { background: #2b4935 !important; border-color: #88c8a4 !important; }
[data-testid="stSelectbox"] [data-baseweb="select"] > div,
[data-testid="stSelectbox"] [role="combobox"] { background: var(--surface) !important; color: var(--ink) !important; border-color: var(--line) !important; }
[data-testid="stSelectbox"] [role="combobox"] *,
[data-testid="stSelectbox"] [data-baseweb="select"] svg { color: var(--ink) !important; fill: var(--ink) !important; }
[data-baseweb="popover"], [data-baseweb="menu"], [role="listbox"] { background: var(--surface) !important; border-color: var(--line) !important; }
[role="option"], [role="option"] * { color: var(--ink) !important; }
[role="option"][aria-selected="true"] { background: #20372a !important; }
[data-testid="stButton"] button { background: var(--surface) !important; color: var(--ink) !important; border: 1px solid var(--line) !important; }
[data-testid="stButton"] button[kind="primary"] { background: #28714e !important; color: #ffffff !important; border-color: #28714e !important; }
[data-baseweb="input"] > div, [data-baseweb="select"] > div,
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input,
[data-testid="stTextArea"] textarea { background: var(--surface) !important; color: var(--ink) !important; border-color: var(--line) !important; }
[data-testid="stTextInput"] input::placeholder, [data-testid="stTextArea"] textarea::placeholder { color: #b0bdb4 !important; }
[data-testid="stAlert"] { color: var(--ink) !important; }
[data-testid="stAlert"] p { color: inherit !important; }
[data-testid="stAlert"] [data-testid="stMarkdownContainer"] { color: inherit !important; }
"""

# Custom Styling (Pakistan-inspired emerald, ivory, and warm gold)
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');

    :root {
        --green-950: #082f24;
        --green-900: #0b3d2e;
        --green-800: #14543e;
        --green-700: #1c6b4c;
        --green-100: #e8f2eb;
        --gold: #d7a83e;
        --ink: #1c2b24;
        --muted: #64736a;
        --paper: #f5f7f2;
        --surface: #ffffff;
        --line: #e1e8df;
    }

    html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
    h1, h2, h3 { font-family: 'Manrope', sans-serif !important; color: var(--ink); letter-spacing: -0.035em; }
    code, pre { font-family: ui-monospace, 'Cascadia Code', monospace !important; }
    .stApp { background: var(--paper); color: var(--ink); }
    [data-testid="stHeader"] { background: rgba(245, 247, 242, 0.88); }
    [data-testid="stMainBlockContainer"] { max-width: 1440px; padding-top: 2rem; padding-bottom: 1.5rem; }
    [data-testid="stSidebar"] { background: #edf3ed; border-right: 1px solid var(--line); }
    [data-testid="stSidebar"] h3 { color: var(--green-900); }

    .hero {
        position: relative;
        overflow: hidden;
        padding: 2.25rem 2.5rem;
        margin: 0 0 1.8rem;
        border: 1px solid rgba(255,255,255,.12);
        border-radius: 24px;
        color: #fff;
        background: radial-gradient(circle at 88% 18%, rgba(215,168,62,.23), transparent 25%),
                    linear-gradient(120deg, #082f24 0%, #0d4935 62%, #176145 100%);
        box-shadow: 0 18px 44px rgba(8,47,36,.14);
    }
    .hero:after {
        content: ''; position: absolute; right: 7%; top: 50%; transform: translateY(-50%);
        width: 190px; height: 190px; border: 1px solid rgba(255,255,255,.12); border-radius: 50%;
        background: radial-gradient(circle, rgba(215,168,62,.1), transparent 68%);
    }
    .hero-eyebrow { color: #e3c36f; font-size: .76rem; font-weight: 700; letter-spacing: .16em; text-transform: uppercase; }
    .hero h1 { color: #fff !important; font-size: clamp(2rem, 4vw, 3.05rem); line-height: 1.12; margin: .55rem 0 .65rem; }
    .hero-copy { max-width: 720px; color: #d5e5dc; font-size: 1.03rem; line-height: 1.65; margin: 0; }
    .hero-note { display: inline-flex; gap: .45rem; align-items: center; margin-top: 1.2rem; color: #f5e8bd; font-size: .82rem; font-weight: 600; }

    .metric-card {
        background: var(--surface);
        border: 1px solid var(--line);
        border-top: 3px solid var(--gold);
        border-radius: 16px;
        padding: 1.1rem .85rem;
        text-align: left;
        box-shadow: 0 5px 18px rgba(23,54,39,.045);
        margin: .25rem 0 .8rem;
        min-height: 105px;
        transition: transform .18s ease, box-shadow .18s ease;
    }
    .metric-card:hover {
        transform: translateY(-2px);
        box-shadow: 0 10px 24px rgba(23,54,39,.09);
    }
    .metric-value {
        font-size: clamp(1.05rem, 1.5vw, 1.5rem);
        font-weight: 700;
        color: var(--green-900);
        font-family: 'Manrope', sans-serif;
        overflow-wrap: anywhere;
    }
    .metric-label {
        font-size: .7rem;
        color: var(--muted);
        margin-top: .45rem;
        text-transform: uppercase;
        letter-spacing: .09em;
        font-weight: 700;
    }

    .event-badge {
        display: inline-flex; align-items: center; gap: .4rem;
        background: var(--green-100); color: var(--green-800);
        border: 1px solid #d5e5d8; padding: .38rem .72rem;
        border-radius: 999px; font-size: .72rem; font-weight: 700;
        letter-spacing: .04em; margin-bottom: .65rem;
    }
    [data-testid="stTabs"] [role="tablist"] { gap: .45rem; border-bottom: 1px solid var(--line); }
    [data-testid="stTabs"] button[role="tab"] { color: var(--muted); font-weight: 700; padding: .75rem 1rem; }
    [data-testid="stTabs"] button[role="tab"][aria-selected="true"] { color: var(--green-800); border-bottom-color: var(--green-700); }
    [data-testid="stFileUploader"] section { background: var(--surface); border: 1px dashed #9ab6a2; border-radius: 16px; }
    [data-testid="stFileUploader"] section:hover { border-color: var(--green-700); background: #fbfdf9; }
    .stButton > button { border-radius: 11px; font-weight: 700; transition: transform .15s ease, box-shadow .15s ease; }
    .stButton > button[kind="primary"] { background: var(--green-800); border-color: var(--green-800); }
    .stButton > button[kind="primary"]:hover { background: var(--green-900); border-color: var(--green-900); box-shadow: 0 5px 14px rgba(11,61,46,.2); transform: translateY(-1px); }
    [data-testid="stVerticalBlockBorderWrapper"] { border-radius: 16px; border-color: var(--line); background: var(--surface); }
    [data-testid="stExpander"] { border-color: var(--line); border-radius: 12px; }
    [data-testid="stMetric"] { background: var(--surface); padding: 1rem; border: 1px solid var(--line); border-radius: 14px; }
    .section-kicker { color: var(--green-700); font-size: .72rem; font-weight: 800; letter-spacing: .13em; text-transform: uppercase; margin-bottom: -.3rem; }
    .soft-card { background: var(--surface); padding: 1rem 1.2rem; border: 1px solid var(--line); border-radius: 15px; box-shadow: 0 5px 18px rgba(23,54,39,.04); }
    @media (max-width: 700px) {
        [data-testid="stMainBlockContainer"] { padding: 1rem .9rem; }
        .hero { padding: 1.5rem; border-radius: 18px; }
        .hero:after { right: 2%; width: 105px; height: 105px; }
        .hero-copy { max-width: 85%; font-size: .92rem; }
    }
</style>
""", unsafe_allow_html=True)
st.markdown(f"<style>{theme_overrides}</style>", unsafe_allow_html=True)


def init_session():
    if "decoded_bill" not in st.session_state:
        st.session_state.decoded_bill = None
    if "bill_image_bytes" not in st.session_state:
        st.session_state.bill_image_bytes = None
    if "bill_name" not in st.session_state:
        st.session_state.bill_name = ""


init_session()

# Top Header Banner
st.markdown("""
<section class="hero">
    <div class="hero-eyebrow">🇵🇰 Pakistan · Electricity bill insights</div>
    <h1>Make sense of every unit.</h1>
    <p class="hero-copy">A clearer view of your electricity bill. Upload a bill to understand its charges, taxes, and key details—without the jargon.</p>
    <div class="hero-note">✦ &nbsp;Private by design &nbsp;·&nbsp; Clear, grounded explanations</div>
</section>
""", unsafe_allow_html=True)

# Sidebar
with st.sidebar:
    st.markdown('<div class="event-badge">🇵🇰 &nbsp; POWER, MADE CLEAR</div>', unsafe_allow_html=True)
    st.markdown("### Bill Decoder")
    st.caption("Understand the details behind your electricity bill.")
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
        st.markdown('<p class="section-kicker">Start here</p>', unsafe_allow_html=True)
        st.subheader("Bring your bill")
        st.caption("Use a clear photo or scan. PNG and JPG images are supported.")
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
            decode_btn = st.button("Decode Bill", type="primary", use_container_width=True)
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
        st.markdown('<p class="section-kicker">Your breakdown</p>', unsafe_allow_html=True)
        st.subheader("Bill insights")
        decoded = st.session_state.decoded_bill

        if not decoded:
            st.markdown("""
            <div class="soft-card">
                <strong style="color:#0b3d2e;font-size:1.04rem">Your bill, made easier to read.</strong>
                <p style="color:#64736a;margin:.5rem 0 0;line-height:1.65">Once you add a bill, this space will show the amount due, units used, due date, and a clear charges and taxes breakdown.</p>
            </div>
            """, unsafe_allow_html=True)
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
                st.markdown("#### Electricity Charges")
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
    **Utility Bill Decoder** is an agentic, fault-tolerant tool for understanding Pakistani electricity bills.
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
<div class="app-footer" style="text-align: center; margin-top: 50px; padding: 20px 0; border-top: 1px solid; font-size: 13px;">
    <strong>Utility Bill Decoder</strong> &nbsp;•&nbsp; Clear, grounded electricity bill insights
</div>
""", unsafe_allow_html=True)
