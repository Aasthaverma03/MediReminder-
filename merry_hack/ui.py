"""Shared styling, branding, and reusable UI helpers for MediReminder."""

from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path

import streamlit as st

import database as db
import reminder

LOGO_PATH = Path(__file__).resolve().parent / "assets" / "logo.png"

CUSTOM_CSS = """
<style>
  .block-container {
    padding-top: 1.4rem;
    padding-bottom: 2.5rem;
    max-width: 1240px;
  }
  .medi-hero {
    background: linear-gradient(125deg, #0F766E 0%, #14B8A6 100%);
    color: #FFFFFF;
    padding: 1.5rem 1.8rem;
    border-radius: 18px;
    margin-bottom: 1.25rem;
    box-shadow: 0 10px 25px -12px rgba(15, 118, 110, 0.45);
  }
  .medi-hero h1 {
    color: #FFFFFF !important;
    margin: 0 !important;
    font-size: 1.9rem !important;
    font-weight: 700 !important;
    letter-spacing: -0.02em;
  }
  .medi-hero p {
    color: rgba(255, 255, 255, 0.92);
    margin: 0.35rem 0 0 0;
    font-size: 0.98rem;
  }
  .medi-kpi {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 14px;
    padding: 1rem 1.15rem;
    box-shadow: 0 2px 10px rgba(15, 23, 42, 0.04);
    height: 100%;
  }
  .medi-kpi-label {
    color: #64748B;
    font-size: 0.82rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    margin-bottom: 0.25rem;
  }
  .medi-kpi-value {
    color: #0F172A;
    font-size: 1.85rem;
    font-weight: 700;
    line-height: 1.15;
  }
  .medi-kpi-sub {
    color: #64748B;
    font-size: 0.8rem;
    margin-top: 0.25rem;
  }
  .medi-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 14px;
    padding: 0.95rem 1.15rem;
    margin-bottom: 0.65rem;
    box-shadow: 0 1px 6px rgba(15, 23, 42, 0.03);
  }
  .medi-card-title {
    font-size: 1.05rem;
    font-weight: 700;
    color: #0F172A;
    margin-bottom: 0.15rem;
  }
  .medi-card-meta {
    font-size: 0.86rem;
    color: #475569;
  }
  .medi-badge {
    display: inline-block;
    padding: 0.2rem 0.62rem;
    border-radius: 999px;
    font-size: 0.76rem;
    font-weight: 600;
    letter-spacing: 0.01em;
    white-space: nowrap;
  }
  .badge-taken { background: #DCFCE7; color: #166534; }
  .badge-due { background: #FEF3C7; color: #92400E; }
  .badge-upcoming { background: #E0F2FE; color: #075985; }
  .badge-missed { background: #FEE2E2; color: #991B1B; }
  .badge-snoozed { background: #EDE9FE; color: #5B21B6; }
  .badge-skipped { background: #F1F5F9; color: #475569; }
  .badge-private { background: #FCE7F3; color: #9D174D; }
  .badge-shared { background: #CCFBF1; color: #115E59; }
  .medi-section-title {
    font-size: 1.1rem;
    font-weight: 700;
    color: #0F172A;
    margin: 0.85rem 0 0.5rem 0;
  }
  .sidebar-note {
    font-size: 0.78rem;
    color: #64748B;
    background: #FFFFFF;
    border: 1px solid #CCFBF1;
    border-radius: 10px;
    padding: 0.65rem 0.75rem;
    margin-top: 0.5rem;
  }
</style>
"""


def setup_page(title: str, icon: str = "💊") -> None:
    """Configure Streamlit page, initialize DB, apply theme CSS, and draw sidebar."""
    page_icon = str(LOGO_PATH) if LOGO_PATH.exists() else icon
    st.set_page_config(
        page_title=f"{title} • MediReminder",
        page_icon=page_icon,
        layout="wide",
        initial_sidebar_state="expanded",
    )
    db.init_db(seed_demo=True)
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    render_sidebar()


def render_sidebar() -> None:
    """Render shared branding and live daily progress summary in the sidebar."""
    with st.sidebar:
        if LOGO_PATH.exists():
            col_logo, col_txt = st.columns([1, 3], vertical_alignment="center")
            with col_logo:
                st.image(str(LOGO_PATH), width=48)
            with col_txt:
                st.markdown("**MediReminder**")
                st.caption("Smart Medication Companion")
        else:
            st.markdown("### 💊 MediReminder")
            st.caption("Smart Medication Companion")

        st.divider()

        patient_name = db.get_setting("patient_name", "Alex Morgan")
        today_df = reminder.build_daily_schedule()
        total = len(today_df)
        taken = int((today_df["status"] == "Taken").sum()) if not today_df.empty else 0
        due_now = int((today_df["status"] == "Due Now").sum()) if not today_df.empty else 0
        missed = int((today_df["status"] == "Missed").sum()) if not today_df.empty else 0
        pct = (taken / total) if total > 0 else 0.0

        st.markdown(f"**Profile:** {html.escape(patient_name)}")
        st.caption(datetime.now().strftime("%a, %b %d, %Y • %I:%M %p"))
        st.progress(pct, text=f"Today: {taken}/{total} doses taken")

        if due_now > 0:
            st.warning(f"⏰ {due_now} dose{'s' if due_now != 1 else ''} due now", icon=None)
        if missed > 0:
            st.error(f"⚠️ {missed} missed/overdue today", icon=None)

        st.markdown(
            """
            <div class="sidebar-note">
              <strong>Hackathon Demo Tip</strong><br/>
              Caregiver codes:<br/>
              <code>CARE-2026</code> (Full)<br/>
              <code>DOC-2026</code> (Status only)
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_hero(title: str, subtitle: str) -> None:
    """Render a gradient hero banner."""
    st.markdown(
        f"""
        <div class="medi-hero">
          <h1>{html.escape(title)}</h1>
          <p>{html.escape(subtitle)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str, sub: str = "", accent: str = "#0F172A") -> None:
    """Render a clean elevated KPI metric card."""
    st.markdown(
        f"""
        <div class="medi-kpi">
          <div class="medi-kpi-label">{html.escape(label)}</div>
          <div class="medi-kpi-value" style="color:{accent};">{html.escape(value)}</div>
          <div class="medi-kpi-sub">{html.escape(sub)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def status_badge_html(status: str) -> str:
    """Return an HTML pill badge for a dose status."""
    mapping = {
        "Taken": ("badge-taken", "✓ Taken"),
        "Due Now": ("badge-due", "⏰ Due Now"),
        "Upcoming": ("badge-upcoming", "◔ Upcoming"),
        "Missed": ("badge-missed", "✕ Missed"),
        "Snoozed": ("badge-snoozed", "zz Snoozed"),
        "Skipped": ("badge-skipped", "↷ Skipped"),
    }
    css_class, label = mapping.get(status, ("badge-skipped", status))
    return f'<span class="medi-badge {css_class}">{html.escape(label)}</span>'


def privacy_badge_html(shared: bool) -> str:
    """Return a caregiver sharing badge."""
    if shared:
        return '<span class="medi-badge badge-shared">👥 Shared</span>'
    return '<span class="medi-badge badge-private">🔒 Private</span>'


def render_empty_state(icon: str, title: str, message: str) -> None:
    """Render a gentle empty state box."""
    st.markdown(
        f"""
        <div class="medi-card" style="text-align:center; padding:2rem 1rem;">
          <div style="font-size:2rem; margin-bottom:0.4rem;">{icon}</div>
          <div class="medi-card-title">{html.escape(title)}</div>
          <div class="medi-card-meta">{html.escape(message)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )