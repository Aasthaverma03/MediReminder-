"""Add Medicine — Create new medication schedules with one or more daily reminders."""

from __future__ import annotations

from datetime import date, time, timedelta

import streamlit as st

import database as db
import reminder
import ui

ui.setup_page("Add Medicine", icon="➕")

ui.render_hero(
    "➕ Add Medicine",
    "Add a prescription or supplement with custom dosage, multiple daily reminder times, and privacy controls.",
)

doses_per_day = st.radio(
    "How many times per day?",
    options=[1, 2, 3, 4],
    horizontal=True,
    index=0,
    help="You can pick a separate reminder time for each daily dose.",
)

default_times = [time(8, 0), time(13, 0), time(18, 0), time(21, 0)]

with st.form("add_medicine_form", clear_on_submit=False):
    col1, col2 = st.columns(2)
    with col1:
        name = st.text_input("Medicine Name *", placeholder="e.g., Amoxicillin")
        dosage = st.text_input("Dosage *", placeholder="e.g., 500 mg, 1 tablet, 5 mL")
        form = st.selectbox("Form", db.MEDICINE_FORMS, index=0)
        category = st.selectbox("Category", db.MEDICINE_CATEGORIES, index=0)

    with col2:
        instructions = st.selectbox("Instructions", db.INSTRUCTION_OPTIONS, index=0)
        start_date = st.date_input("Start Date *", value=date.today())
        end_date = st.date_input("End Date *", value=date.today() + timedelta(days=30))
        share_with_caregiver = st.toggle(
            "Share status with permitted caregivers",
            value=True,
            help="Turn off to keep this medicine completely private from the Caregiver Dashboard.",
        )

    st.markdown("**Reminder Time(s)**")
    time_cols = st.columns(doses_per_day)
    selected_times: list[time] = []
    for i, t_col in enumerate(time_cols):
        with t_col:
            selected_times.append(
                st.time_input(
                    f"Dose {i + 1}",
                    value=default_times[i],
                    key=f"add_time_{i}",
                )
            )

    notes = st.text_area(
        "Notes (optional)",
        placeholder="e.g., Avoid dairy products for 2 hours, refill due in 2 weeks...",
        height=80,
    )

    submitted = st.form_submit_button("💾 Save Medicine", type="primary")

if submitted:
    errors: list[str] = []
    if not name.strip():
        errors.append("Medicine name is required.")
    if not dosage.strip():
        errors.append("Dosage is required.")
    if end_date < start_date:
        errors.append("End date must be on or after the start date.")

    formatted_times = sorted({t.strftime("%H:%M") for t in selected_times})
    if not formatted_times:
        errors.append("Please select at least one reminder time.")

    if errors:
        for err in errors:
            st.error(err)
    else:
        med_id = db.add_medicine(
            name=name,
            dosage=dosage,
            reminder_times=formatted_times,
            start_date=start_date,
            end_date=end_date,
            form=form,
            category=category,
            instructions=instructions,
            share_with_caregiver=share_with_caregiver,
            notes=notes,
        )
        time_labels = ", ".join(reminder.format_time_12h(t) for t in formatted_times)
        st.success(
            f"**{name.strip()} ({dosage.strip()})** saved (ID #{med_id}) — Reminders at **{time_labels}**."
        )
        st.balloons()
        st.page_link("pages/1_Dashboard.py", label="📊 Go to Home Dashboard")
        st.page_link("pages/3_My_Medicines.py", label="💊 View All Medicines")