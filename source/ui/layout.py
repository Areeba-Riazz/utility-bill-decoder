"""Shared page layout pieces for Utility Bill Decoder."""

from __future__ import annotations

import streamlit as st

from billdecoder.config import get_settings
from ui.components import step_card


def render_header() -> None:
    """Render the compact, consumer-facing wordmark and privacy cue."""
    st.markdown(
        """
        <header class="app-header">
            <div><span class="app-wordmark">Bill Decoder</span>
            <span class="app-tagline">Understand your electricity bill, clearly.</span></div>
            <span class="privacy-badge"><span aria-hidden="true">✓</span> Identifiers are masked</span>
        </header>
        """,
        unsafe_allow_html=True,
    )


def render_steps() -> None:
    """Render the three-step guide in a responsive row."""
    cards = "".join(
        (
            step_card(1, "Add your bill", "Upload a clear photo or scan"),
            step_card(2, "Review the breakdown", "See charges, taxes, and due date"),
            step_card(3, "Ask a question", "Get a clear, grounded answer"),
        )
    )
    st.markdown(f'<div class="step-grid">{cards}</div>', unsafe_allow_html=True)


def render_sidebar() -> None:
    """Render navigation help and privacy copy, without exposing credentials."""
    with st.sidebar:
        st.markdown("### How it works")
        st.markdown(
            "1. **Add a bill** — upload a photo or choose a sample.\n"
            "2. **Review details** — check amounts and due dates.\n"
            "3. **Ask questions** — explore your bill in plain language."
        )
        st.divider()
        st.markdown("### Supported providers")
        st.markdown("IESCO · LESCO · K-Electric")
        st.divider()
        st.markdown("### Privacy guarantee")
        st.caption("Personal identifiers such as CNIC, names, addresses, account numbers, and meter numbers are excluded from outputs.")
        settings = None
        try:
            settings = get_settings()
        except Exception:
            st.warning("Bill reading is not available yet. The app owner needs to configure an API key in Streamlit secrets.")
        with st.expander("Developer info", expanded=False):
            if settings is not None:
                st.caption(f"Primary model: {settings.model_name}")
                st.caption(f"Fallback model: {settings.fallback_model_name}")
