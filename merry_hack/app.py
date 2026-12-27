"""MediReminder — Main landing page and quick navigation hub."""

from __future__ import annotations

import html
from datetime import date

import streamlit as st

import database as db
import reminder
import ui

ui.setup_page("Home", icon="💊")

patient_name = db.get_setting("patient_name", "Alex Morgan")
today = date.today()
schedule_df = reminder.build_daily_schedule(today)

total_doses = len(schedule_df)
taken_doses = int((schedule_df["status"] == "Taken").sum()) if not schedule_df.empty else 0
due_doses = int((schedule_df["status"] == "Due Now").sum()) if not schedule_df.empty else 0
upcoming_doses = int((schedule_df["status"] == "Upcoming").sum()) if not schedule_df.empty else 0
missed_doses = int((schedule_df["status"] == "Missed").sum()) if not schedule_df.empty else 0
active_meds = len(db.get_medicines(active_only=True))
adherence_pct = round((taken_doses / total_doses) * 100) if total_doses > 0 else 0

ui.render_hero(
    "💊 MediReminder",
    f"Welcome back, {patient_name} — {today.strftime('%A, %B %d, %Y')} • Smart medication tracking, timely alerts & caregiver peace of mind.",
)

reminder.dispatch_due_alerts(schedule_df)

c1, c2, c3, c4 = st.columns(4)
with c1:
    ui.render_kpi_card("Active Medicines", str(active_meds), f"{total_doses} doses scheduled today", "#0F766E")
with c2:
    ui.render_kpi_card("Taken Today", str(taken_doses), f"{adherence_pct}% daily progress", "#166534")
with c3:
    ui.render_kpi_card("Due / Upcoming", str(due_doses + upcoming_doses), f"{due_doses} due now • {upcoming_doses} later", "#0369A1")
with c4:
    ui.render_kpi_card("Missed / Overdue", str(missed_doses), "Review in Reminder Center" if missed_doses else "All caught up!", "#991B1B" if missed_doses else "#0F766E")

st.markdown("")
st.progress(taken_doses / total_doses if total_doses else 0.0, text=f"Today's medication progress: {taken_doses} of {total_doses} doses completed")

if not schedule_df.empty:
    next_due = schedule_df[schedule_df["status"].isin(["Due Now", "Upcoming", "Missed"])].head(1)
    if not next_due.empty:
        row = next_due.iloc[0]
        badge = ui.status_badge_html(row["status"])
        st.markdown(
            f"""
            <div class="medi-card" style="border-left: 4px solid #0F766E; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
              <div>
                <div class="medi-card-title">Next Attention Needed: {html.escape(row['name'])} ({html.escape(row['dosage'])})</div>
                <div class="medi-card-meta">Scheduled at <strong>{html.escape(row['time_label'])}</strong> • {html.escape(row['instructions'])} • {html.escape(row['urgency'])}</div>
              </div>
              <div>{badge}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

st.markdown('<div class="medi-section-title">Explore MediReminder</div>', unsafe_allow_html=True)

nav_items = [
    ("pages/1_Dashboard.py", "📊 Home Dashboard", "Today's schedule, progress ring, and one-click logging."),
    ("pages/2_Add_Medicine.py", "➕ Add Medicine", "Schedule new prescriptions with multiple daily times."),
    ("pages/3_My_Medicines.py", "💊 My Medicines", "Search, edit, pause/resume, or delete saved medicines."),
    ("pages/4_Reminders.py", "🔔 Reminder Center", "Live auto-check, browser popups, snooze & overdue alerts."),
    ("pages/5_History.py", "🗂️ History", "Filterable dose history, corrections, and CSV export."),
    ("pages/6_Reports.py", "📈 Reports", "Interactive Plotly weekly adherence charts and streaks."),
    ("pages/7_Caregiver_Dashboard.py", "👥 Caregiver Dashboard", "Permission-gated status sharing for family & clinicians."),
]

for idx in range(0, len(nav_items), 3):
    cols = st.columns(3)
    for col, (page_path, title, desc) in zip(cols, nav_items[idx : idx + 3]):
        with col:
            with st.container(border=True):
                st.page_link(page_path, label=title)
                st.caption(desc)

with st.expander("⚙️ Demo Data & Quick Settings"):
    col_a, col_b = st.columns([2, 1], vertical_alignment="bottom")
    with col_a:
        new_name = st.text_input("Display Name", value=patient_name, key="home_patient_name")
        if st.button("Save Name"):
            db.set_setting("patient_name", new_name.strip() or "Alex Morgan")
            st.success("Profile name updated!")
            st.rerun()
    with col_b:
        if st.button("🔄 Reset Demo Data", type="secondary"):
            db.reset_demo_data()
            st.session_state.pop("sent_alert_keys", None)
            st.success("Demo data restored!")
            st.rerun()