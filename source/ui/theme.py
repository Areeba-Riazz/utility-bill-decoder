"""Theme tokens and shared responsive styles for the Streamlit dashboard."""


def get_theme_css() -> str:
    """Return the single shared stylesheet for light and system-dark palettes."""
    return """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    :root {
        color-scheme: light;
        --brand-950: #082f24;
        --brand-900: #0b3d2e;
        --brand-800: #14543e;
        --brand-700: #1c6b4c;
        --brand-soft: #e8f2eb;
        --accent: #b77813;
        --ink: #17251e;
        --muted: #52645a;
        --page: #f4f7f3;
        --surface: #ffffff;
        --surface-raised: #fbfdfb;
        --line: #d7e1d9;
        --success: #17663b;
        --warning: #8a5700;
        --error: #a12c2c;
        --shadow: 0 8px 26px rgba(13, 49, 34, .07);
    }

    @media (prefers-color-scheme: dark) {
        :root {
            color-scheme: dark;
            --brand-950: #071a13;
            --brand-900: #d8eee0;
            --brand-800: #a9dec0;
            --brand-700: #88c8a4;
            --brand-soft: #20372a;
            --accent: #f0c65b;
            --ink: #e8efe9;
            --muted: #b0bdb4;
            --page: #101914;
            --surface: #18231c;
            --surface-raised: #1d2b22;
            --line: #36483d;
            --success: #a6dfb7;
            --warning: #f1ca73;
            --error: #ffaaa4;
            --shadow: 0 8px 26px rgba(0, 0, 0, .18);
        }
    }

    html, body, [class*="css"], button, input, textarea { font-family: Inter, sans-serif; }
    html, body, [data-testid="stAppViewContainer"], .stApp { background: var(--page) !important; color: var(--ink) !important; }
    [data-testid="stMainBlockContainer"] { max-width: 1440px; padding: 1.25rem 2rem 5.5rem; }
    [data-testid="stHeader"] { background: color-mix(in srgb, var(--page) 94%, transparent) !important; }
    [data-testid="stSidebar"] { background: var(--surface-raised) !important; border-right: 1px solid var(--line); }
    [data-testid="stSidebar"] [data-testid="stSidebarContent"] { min-width: 0; padding: 1rem; overflow-x: hidden; }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
    [data-testid="stSidebar"] [data-testid="stCaptionContainer"],
    [data-testid="stSidebar"] label { color: var(--ink) !important; }
    [data-testid="stAppViewContainer"] [data-testid="stMarkdownContainer"] p,
    [data-testid="stAppViewContainer"] [data-testid="stText"],
    [data-testid="stAppViewContainer"] label { color: var(--ink); }
    [data-testid="stCaptionContainer"] { color: var(--muted) !important; }
    h1, h2, h3, h4 { color: var(--ink) !important; letter-spacing: -.025em; }
    [data-testid="stHeaderActionElements"], [data-testid="stDecoration"] { display: none !important; }
    [data-testid="stMainMenu"], [data-testid="stMainMenuButton"] { display: none !important; }

    [data-testid="stTabs"] [role="tablist"] { display:flex !important; align-items:center !important; gap:.55rem !important; padding:.5rem !important; margin:.4rem 0 1.15rem !important; overflow-x:auto !important; flex-wrap:nowrap !important; border:1px solid var(--line) !important; border-radius:16px !important; background:var(--surface-raised) !important; box-shadow:var(--shadow) !important; }
    [data-testid="stTabs"] [data-testid="stTab"] { display:flex !important; flex:0 0 auto !important; align-items:center !important; justify-content:center !important; min-height:2.75rem !important; padding:.65rem 1rem !important; border:1px solid var(--line) !important; border-radius:11px !important; background:var(--surface) !important; color:var(--muted) !important; font-size:.92rem !important; font-weight:700 !important; white-space:nowrap !important; box-shadow:0 1px 2px rgba(0,0,0,.035) !important; transition:background .16s ease,border-color .16s ease,color .16s ease,box-shadow .16s ease !important; }
    [data-testid="stTabs"] [data-testid="stTab"] p { color:inherit !important; font-size:inherit !important; font-weight:inherit !important; }
    [data-testid="stTabs"] [data-testid="stTab"]:hover { border-color:var(--brand-700) !important; color:var(--brand-900) !important; background:var(--brand-soft) !important; }
    [data-testid="stTabs"] [data-testid="stTab"][aria-selected="true"] { color:var(--brand-900) !important; background:var(--brand-soft) !important; border-color:var(--brand-700) !important; box-shadow:inset 0 0 0 1px var(--brand-700),0 3px 9px rgba(8,47,36,.1) !important; }
    [data-testid="stTabs"] .react-aria-SelectionIndicator { display:none !important; }

    [data-testid="stFileUploader"] section { background: var(--surface) !important; border: 1px dashed var(--brand-700) !important; border-radius: 16px; }
    [data-testid="stFileUploader"] section * { color: var(--ink) !important; }
    [data-testid="stFileUploader"] button { background: var(--brand-soft) !important; color: var(--brand-900) !important; border: 1px solid var(--line) !important; }
    [data-testid="stFileUploader"] button:hover { border-color: var(--brand-700) !important; }
    [data-testid="stElementContainer"]:has(> [data-testid="stRadio"]) { width:100% !important; align-self:stretch !important; }
    [data-testid="stRadio"] { width:100% !important; max-width:none !important; }
    [data-testid="stRadioGroup"] { display:grid !important; width:100% !important; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:.65rem; }
    [data-testid="stRadioGroup"] > div { min-width:0; }
    [data-testid="stRadioOption"] { display:flex !important; align-items:center; width:100%; min-width:0; min-height:56px; padding:.7rem .85rem; border:1px solid var(--line); border-radius:14px; background:var(--surface); }
    [data-testid="stRadioOption"]:hover { border-color:var(--brand-700); }
    [data-testid="stRadioOption"][data-selected="true"] { border-color:var(--brand-700); background:var(--brand-soft); box-shadow:0 0 0 1px var(--brand-700); }
    [data-testid="stRadioOption"] p { overflow-wrap:anywhere; font-size:.86rem; }

    [data-baseweb="input"] > div, [data-baseweb="select"] > div,
    [data-testid="stTextInput"] input, [data-testid="stNumberInput"] input,
    [data-testid="stTextArea"] textarea { background: var(--surface) !important; color: var(--ink) !important; border-color: var(--line) !important; }
    [data-testid="stTextInput"] input::placeholder, [data-testid="stTextArea"] textarea::placeholder { color: var(--muted) !important; }
    [data-baseweb="popover"], [data-baseweb="menu"], [role="listbox"] { background: var(--surface) !important; border-color: var(--line) !important; }
    [role="option"], [role="option"] * { color: var(--ink) !important; }
    [role="option"][aria-selected="true"] { background: var(--brand-soft) !important; }

    [data-testid="stButton"] button { min-height: 2.7rem; border-radius: 12px; background: var(--surface) !important; color: var(--brand-900) !important; border: 1px solid var(--line) !important; font-weight: 600; white-space: normal; }
    [data-testid="stButton"] button[kind="primary"] { background: var(--brand-800) !important; color: #fff !important; border-color: var(--brand-800) !important; }
    [data-testid="stButton"] button:focus-visible, input:focus-visible, textarea:focus-visible, [role="tab"]:focus-visible { outline: 3px solid var(--accent) !important; outline-offset: 2px; }

    [data-testid="stVerticalBlockBorderWrapper"], [data-testid="stExpander"] { background: var(--surface) !important; border-color: var(--line) !important; border-radius: 16px; }
    [data-testid="stAlert"] { color: var(--ink) !important; }
    [data-testid="stAlert"] p, [data-testid="stAlert"] [data-testid="stMarkdownContainer"] { color: inherit !important; }
    [data-testid="stMetric"] { background: var(--surface); border: 1px solid var(--line); border-radius: 16px; }
    [data-testid="stChatMessage"] { border: 1px solid var(--line); border-radius: 16px; background: var(--surface); padding: 1rem; }
    [data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] p { overflow-wrap: anywhere; line-height: 1.6; }
    [data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: 14px; overflow: hidden; }

    .app-header { display:flex; align-items:center; justify-content:space-between; gap:1rem; margin:.2rem 0 1.3rem; padding:.75rem 0; }
    .app-wordmark { color:var(--brand-900); font-size:1.25rem; font-weight:800; letter-spacing:-.03em; }
    .app-tagline { color:var(--muted); font-size:.9rem; margin-left:.7rem; }
    .privacy-badge { display:inline-flex; align-items:center; gap:.45rem; color:var(--success); background:var(--brand-soft); border:1px solid var(--line); padding:.48rem .75rem; border-radius:999px; font-size:.8rem; font-weight:700; white-space:nowrap; }
    .welcome-panel { position:relative; display:grid; grid-template-columns:minmax(0,1.35fr) minmax(150px,.65fr); align-items:center; gap:1.5rem; overflow:hidden; padding:1.8rem 2rem; margin:.25rem 0 1rem; border:1px solid color-mix(in srgb,var(--brand-700) 25%,var(--line)); border-radius:22px; background:radial-gradient(circle at 92% 10%,color-mix(in srgb,var(--accent) 15%,transparent),transparent 28%),linear-gradient(130deg,var(--brand-soft),var(--surface)); box-shadow:var(--shadow); }
    .welcome-copy { min-width:0; position:relative; z-index:1; }
    .welcome-kicker { color:var(--brand-800); font-size:.78rem; font-weight:800; letter-spacing:.08em; text-transform:uppercase; }
    .welcome-panel h1 { max-width:15ch; margin:.5rem 0; color:var(--brand-950) !important; font-size:clamp(1.7rem,3.2vw,2.55rem); line-height:1.1; }
    .welcome-panel p { max-width:52ch; margin:0; color:var(--muted) !important; font-size:.98rem; line-height:1.6; }
    .provider-chips { display:flex; flex-wrap:wrap; gap:.45rem; margin-top:1rem; }
    .provider-chips span { padding:.34rem .62rem; border:1px solid var(--line); border-radius:999px; background:var(--surface); color:var(--brand-900); font-size:.75rem; font-weight:700; }
    .bill-illustration { position:relative; justify-self:center; width:min(100%,190px); min-height:175px; padding:1.25rem 1rem; transform:rotate(3deg); border:1px solid color-mix(in srgb,var(--brand-700) 25%,var(--line)); border-radius:15px; background:var(--surface); box-shadow:0 18px 34px rgba(8,47,36,.14); }
    .bill-illustration:after { content:''; position:absolute; inset:auto -1px -8px; height:18px; background:radial-gradient(circle at 9px 0,var(--surface) 8px,transparent 8.5px) 0 0/18px 18px repeat-x; }
    .bill-illustration-top { display:flex; gap:4px; padding-bottom:.8rem; border-bottom:1px solid var(--line); }
    .bill-illustration-top span { width:7px; height:7px; border-radius:50%; background:var(--brand-700); opacity:.55; }
    .bill-illustration-title { margin-top:.8rem; color:var(--muted); font-size:.58rem; font-weight:800; letter-spacing:.13em; }
    .bill-illustration-total { margin:.25rem 0 .75rem; color:var(--brand-900); font-size:.9rem; font-weight:700; }
    .bill-illustration-total b { font-size:1.65rem; }
    .bill-illustration-lines { display:grid; gap:.38rem; width:70%; }
    .bill-illustration-lines i { height:5px; border-radius:99px; background:var(--brand-soft); }
    .bill-illustration-lines i:nth-child(2) { width:75%; } .bill-illustration-lines i:nth-child(3) { width:88%; }
    .bill-illustration-stamp { position:absolute; right:.8rem; bottom:1rem; padding:.38rem; transform:rotate(-8deg); border:1px solid var(--brand-700); border-radius:6px; color:var(--brand-800); font-size:.48rem; font-weight:900; letter-spacing:.08em; text-align:center; }
    .benefit-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:.7rem; margin:0 0 1.3rem; }
    .benefit-card { display:flex; align-items:center; gap:.7rem; min-width:0; padding:.75rem .85rem; border:1px solid var(--line); border-radius:14px; background:var(--surface); }
    .benefit-icon { display:grid; place-items:center; flex:0 0 2rem; height:2rem; border-radius:10px; background:var(--brand-soft); color:var(--brand-800); font-size:.7rem; font-weight:900; }
    .benefit-card strong { display:block; color:var(--ink); font-size:.82rem; }
    .benefit-card small { display:block; margin-top:.12rem; color:var(--muted); font-size:.74rem; line-height:1.35; }
    .section-divider { display:flex; align-items:center; gap:.8rem; margin:1.35rem 0 .8rem; color:var(--muted); font-size:.7rem; font-weight:800; letter-spacing:.12em; }
    .section-divider:after { content:''; height:1px; flex:1; background:var(--line); }
    .st-key-upload-section { padding:1.1rem 1.2rem !important; background:var(--surface-raised) !important; }
    .st-key-upload-section [data-testid="stFileUploader"] section { min-height:92px; }
    .hero { position:relative; overflow:hidden; padding:2rem 2.25rem; margin:0 0 1.5rem; border:1px solid rgba(255,255,255,.12); border-radius:22px; color:#fff; background:radial-gradient(circle at 88% 18%,rgba(215,168,62,.2),transparent 25%),linear-gradient(120deg,#082f24,#0d4935 62%,#176145); box-shadow:var(--shadow); }
    .hero h1 { color:#fff !important; font-size:clamp(2rem,4vw,2.7rem); line-height:1.15; margin:.45rem 0 .6rem; }
    .hero-eyebrow { color:#f0cf75; font-size:.75rem; font-weight:700; letter-spacing:.13em; text-transform:uppercase; }
    .hero-copy { max-width:65ch; color:#e4eee8 !important; font-size:1rem; line-height:1.6; margin:0; }
    .hero-note { display:inline-flex; gap:.4rem; margin-top:1rem; color:#fff0c4 !important; font-size:.84rem; font-weight:600; }
    .hero a { display:none !important; }

    .step-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:1rem; margin:1.25rem 0; }
    .architecture-flow { display:flex; flex-wrap:wrap; align-items:center; justify-content:center; gap:.6rem; padding:1rem; margin:.5rem 0 1rem; border:1px solid var(--line); border-radius:14px; background:var(--surface-raised); }
    .architecture-flow span { padding:.55rem .75rem; border:1px solid var(--line); border-radius:10px; background:var(--surface); color:var(--brand-900); font-size:.875rem; font-weight:700; }
    .architecture-flow b { color:var(--muted); }
    .step-card { display:flex; align-items:center; gap:.75rem; min-width:0; min-height:76px; padding:1rem; border:1px solid var(--line); border-radius:16px; background:var(--surface); box-shadow:var(--shadow); }
    .step-number { display:grid; place-items:center; flex:0 0 2.25rem; height:2.25rem; border-radius:12px; color:var(--brand-900); background:var(--brand-soft); font-weight:800; }
    .step-copy { min-width:0; } .step-copy strong { display:block; color:var(--ink); font-size:.92rem; } .step-copy small { display:block; color:var(--muted); font-size:.875rem; margin-top:.15rem; }
    .sample-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:.65rem; }
    .sample-chip { display:flex; flex-direction:column; gap:.2rem; min-width:0; padding:.8rem 1rem; border:1px solid var(--line); border-radius:14px; background:var(--surface); color:var(--ink); }
    .sample-chip strong { color:var(--brand-900); } .sample-chip small { color:var(--muted); }
    .metric-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:1rem; align-items:stretch; }
    .metric-card, .hero-card { background:var(--surface); border:1px solid var(--line); border-radius:16px; padding:1.15rem; box-shadow:var(--shadow); min-width:0; }
    .metric-card { min-height:108px; } .metric-label { color:var(--muted); font-size:.8rem; margin-bottom:.45rem; }
    .metric-value { color:var(--brand-900); font-size:clamp(1.05rem,2vw,1.65rem); font-weight:800; font-variant-numeric:tabular-nums; white-space:nowrap; }
    .hero-card { background:linear-gradient(135deg,#0b3d2e,#14543e); color:#fff; }
    .hero-card * { color:#fff; } .hero-card .hero-card-label { opacity:.82; font-size:.85rem; } .hero-card .hero-card-value { font-size:clamp(1.6rem,4vw,2.4rem); font-weight:800; font-variant-numeric:tabular-nums; white-space:nowrap; }
    .status-pill { display:inline-flex; align-items:center; gap:.35rem; padding:.35rem .65rem; border-radius:999px; font-size:.78rem; font-weight:700; white-space:nowrap; }
    .status-ok { color:var(--success); background:var(--brand-soft); } .status-warn { color:var(--warning); background:color-mix(in srgb,var(--warning) 14%,var(--surface)); } .status-error { color:var(--error); background:color-mix(in srgb,var(--error) 12%,var(--surface)); }
    .kv-table { width:100%; border-collapse:collapse; } .kv-table td { padding:.65rem .2rem; border-bottom:1px solid var(--line); } .kv-table td:first-child { min-width:0; color:var(--ink); } .kv-table td:last-child { text-align:right; white-space:nowrap; font-variant-numeric:tabular-nums; color:var(--ink); } .kv-table tr:last-child td { font-weight:800; border-bottom:0; }
    .table-scroll { width:100%; overflow-x:auto; }
    .results-layout { display:grid; grid-template-columns:minmax(240px, .35fr) minmax(0, .65fr); gap:1.5rem; align-items:start; }
    .preview-card, .detail-card { min-width:0; padding:1rem; border:1px solid var(--line); border-radius:16px; background:var(--surface); box-shadow:var(--shadow); }
    .preview-card img { object-fit:contain !important; max-height:72vh; }
    [data-testid="stAppViewContainer"] .st-key-bill-preview { position:sticky !important; top:1rem !important; }
    .st-key-bill-preview img { object-fit:contain !important; max-height:72vh !important; }
    .summary-row { display:flex; flex-wrap:wrap; align-items:center; gap:.65rem; margin-bottom:1rem; }
    .summary-provider { color:var(--brand-900); font-weight:800; }
    .summary-month { color:var(--muted); }
    .result-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:1rem; align-items:stretch; }
    .amount-due-card { position:relative; overflow:hidden; min-width:0; padding:1.35rem; border-radius:18px; color:#fff; background:linear-gradient(130deg,#0b3d2e,#176145); box-shadow:var(--shadow); }
    .amount-due-card * { color:#fff; }
    .amount-due-label { font-size:.85rem; opacity:.86; }
    .amount-due-value { margin:.35rem 0 .75rem; font-size:clamp(1.7rem,3vw,2.4rem); line-height:1.15; font-weight:800; font-variant-numeric:tabular-nums; white-space:nowrap; }
    .amount-due-meta { display:flex; flex-wrap:wrap; align-items:center; gap:.65rem 1rem; font-size:.88rem; }
    .amount-due-meta .status-pill { background:rgba(255,255,255,.13); }
    .amount-due-meta .status-ok { color:#c7ead2; } .amount-due-meta .status-warn { color:#ffe0a3; } .amount-due-meta .status-error { color:#ffb4ad; }
    .money-bar { display:flex; width:100%; height:14px; overflow:hidden; border-radius:999px; background:var(--surface-raised); }
    .money-segment { display:block; min-width:2px; height:100%; }
    .money-legend { display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:.65rem; margin-top:.85rem; }
    .money-legend-item { display:grid; grid-template-columns:12px minmax(0,1fr) auto; align-items:center; gap:.45rem; color:var(--muted); font-size:.84rem; }
    .money-legend-item strong { color:var(--ink); font-variant-numeric:tabular-nums; white-space:nowrap; }
    .money-dot { width:10px; height:10px; border-radius:50%; }
    .warning-row { display:flex; gap:.7rem; align-items:flex-start; padding:.75rem 0; border-bottom:1px solid var(--line); }
    .warning-row:last-child { border-bottom:0; }
    .warning-icon { display:grid; place-items:center; flex:0 0 1.4rem; height:1.4rem; border-radius:50%; color:var(--warning); background:color-mix(in srgb,var(--warning) 15%,var(--surface)); font-weight:800; }
    .muted-copy { color:var(--muted); }
    .long-copy { max-width:65ch; overflow-wrap:anywhere; line-height:1.6; } .numeric { white-space:nowrap; font-variant-numeric:tabular-nums; }
    @media (max-width:760px) {
        [data-testid="stMainBlockContainer"] { padding:1rem 1rem 6rem; }
        .app-header { align-items:flex-start; flex-direction:column; gap:.45rem; }
        .app-tagline { display:block; margin:.2rem 0 0; }
        .hero { padding:1.4rem; border-radius:18px; }
        .welcome-panel { grid-template-columns:minmax(0,1fr) 120px; gap:.65rem; padding:1.3rem; border-radius:18px; }
        .bill-illustration { width:112px; min-height:143px; padding:.85rem .7rem; }
        .bill-illustration-stamp { right:.55rem; bottom:.75rem; font-size:.4rem; }
        .benefit-grid { grid-template-columns:1fr; gap:.5rem; }
        .step-grid { grid-template-columns:1fr; gap:.6rem; }
        .metric-grid { grid-template-columns:repeat(2,minmax(0,1fr)); }
        .results-layout { grid-template-columns:1fr; }
        .preview-card img { max-height:55vh; }
        [data-testid="stAppViewContainer"] .st-key-bill-preview { position:static !important; }
    }
    @media (max-width:420px) {
        .welcome-panel { grid-template-columns:1fr; }
        .bill-illustration { display:none; }
        .welcome-panel h1 { max-width:13ch; }
        .metric-grid { grid-template-columns:1fr; }
        .metric-value { font-size:1.2rem; }
        [data-testid="stTabs"] [role="tablist"] { gap:.35rem !important; padding:.35rem !important; }
        [data-testid="stTabs"] [data-testid="stTab"] { min-height:2.55rem !important; padding:.55rem .75rem !important; font-size:.83rem !important; }
    }
    </style>
    """
