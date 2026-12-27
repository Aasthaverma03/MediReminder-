"""History — Filterable medication dose history, manual logging, and CSV export."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

import database as db
import reminder
import ui

ui.setup_page("History", icon="🗂️")

ui.render_hero(
    "🗂️ Medication History",
    "Review taken, missed, skipped, and snoozed doses over time, correct entries manually, and export records as CSV.",
)

meds = db.get_medicines(active_only=False)
today = date.today()

col_preset, col_range, col_med, col_status = st.columns([1.2, 1.8, 1.5, 1.5])
with col_preset:
    preset = st.selectbox("Quick Range", ["Last 7 Days", "Last 14 Days", "Last 30 Days", "Custom"], index=1)
with col_range:
    if preset == "Last 7 Days":
        default_range = (today - timedelta(days=6), today)
    elif preset == "Last 14 Days":
        default_range = (today - timedelta(days=13), today)
    elif preset == "Last 30 Days":
        default_range = (today - timedelta(days=29), today)
    else:
        default_range = (today - timedelta(days=13), today)

    date_range = st.date_input(
        "Date Range",
        value=default_range,
        max_value=today,
        disabled=(preset != "Custom"),
    )
    if isinstance(date_range, tuple) and len(date_range) == 2:
        start_d, end_d = date_range
    else:
        start_d = end_d = date_range if isinstance(date_range, date) else today

with col_med:
    med_options = ["All Medicines"] + [m["name"] for m in meds]
    med_filter = st.selectbox("Medicine", med_options)
with col_status:
    status_filter = st.multiselect(
        "Status",
        ["Taken", "Missed", "Skipped", "Snoozed"],
        default=["Taken", "Missed", "Skipped", "Snoozed"],
    )

logs_df = db.get_logs_df(start_d, end_d, include_private=True)

if not logs_df.empty:
    if med_filter != "All Medicines":
        logs_df = logs_df[logs_df["name"] == med_filter]
    if status_filter:
        logs_df = logs_df[logs_df["status"].isin(status_filter)]
    else:
        logs_df = logs_df.iloc[0:0]

total_logs = len(logs_df)
taken_n = int((logs_df["status"] == "Taken").sum()) if total_logs else 0
missed_n = int((logs_df["status"] == "Missed").sum()) if total_logs else 0
skipped_n = int((logs_df["status"] == "Skipped").sum()) if total_logs else 0
snoozed_n = int((logs_df["status"] == "Snoozed").sum()) if total_logs else 0

k1, k2, k3, k4 = st.columns(4)
with k1:
    ui.render_kpi_card("Logged Doses", str(total_logs), f"{start_d.isoformat()} to {end_d.isoformat()}", "#0F766E")
with k2:
    ui.render_kpi_card("Taken", str(taken_n), "Completed doses", "#166534")
with k3:
    ui.render_kpi_card("Missed", str(missed_n), "Missed entries", "#991B1B" if missed_n else "#0F766E")
with k4:
    ui.render_kpi_card("Skipped / Snoozed", str(skipped_n + snoozed_n), f"{skipped_n} skipped • {snoozed_n} snoozed", "#475569")

st.markdown("")

with st.expander("➕ Log or Update a Past Dose"):
    if not meds:
        st.info("Add a medicine first before logging history.")
    else:
        with st.form("manual_log_form"):
            mc1, mc2, mc3, mc4 = st.columns(4)
            med_choice_map = {f"{m['name']} ({m['dosage']})": m for m in meds}
            with mc1:
                chosen_label = st.selectbox("Medicine", list(med_choice_map.keys()))
                chosen_med = med_choice_map[chosen_label]
            with mc2:
                log_date = st.date_input("Scheduled Date", value=today, max_value=today)
            with mc3:
                default_hhmm = chosen_med["times_list"][0] if chosen_med["times_list"] else "08:00"
                log_time = st.text_input("Scheduled Time (HH:MM)", value=default_hhmm)
            with mc4:
                log_status = st.selectbox("Status", ["Taken", "Missed", "Skipped"])
            log_note = st.text_input("Note (optional)", placeholder="e.g., Logged retroactively")
            if st.form_submit_button("Save Log Entry", type="primary"):
                valid_times = db.parse_times(log_time)
                if not valid_times:
                    st.error("Please enter a valid 24-hour time in HH:MM format (e.g., 08:00).")
                else:
                    db.log_dose(
                        medicine_id=int(chosen_med["id"]),
                        scheduled_date=log_date,
                        scheduled_time=valid_times[0],
                        status=log_status,
                        note=log_note or "Manual history entry",
                    )
                    st.success(f"Saved {chosen_med['name']} ({log_date.isoformat()} {valid_times[0]}) as **{log_status}**.")
                    st.rerun()

if logs_df.empty:
    ui.render_empty_state(
        "📭",
        "No matching history records",
        "Try widening the date range or selecting different status filters.",
    )
else:
    display_df = logs_df.copy()
    display_df["Time"] = display_df["scheduled_time"].apply(reminder.format_time_12h)
    display_df["Privacy"] = display_df["share_with_caregiver"].apply(lambda v: "Shared" if v else "Private")
    table_df = display_df[
        [
            "scheduled_date",
            "Time",
            "name",
            "dosage",
            "status",
            "Privacy",
            "action_time",
            "note",
        ]
    ].rename(
        columns={
            "scheduled_date": "Date",
            "name": "Medicine",
            "dosage": "Dosage",
            "status": "Status",
            "action_time": "Logged At",
            "note": "Note",
        }
    )

    def _style_status(val: str) -> str:
        palette = {
            "Taken": "background-color: #DCFCE7; color: #166534; font-weight: 600;",
            "Missed": "background-color: #FEE2E2; color: #991B1B; font-weight: 600;",
            "Skipped": "background-color: #F1F5F9; color: #475569; font-weight: 600;",
            "Snoozed": "background-color: #EDE9FE; color: #5B21B6; font-weight: 600;",
        }
        return palette.get(val, "")

    st.dataframe(
        table_df.style.map(_style_status, subset=["Status"]),
        width="stretch",
        hide_index=True,
    )

    csv_bytes = table_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "⬇️ Download History as CSV",
        data=csv_bytes,
        file_name=f"medireminder_history_{start_d.isoformat()}_{end_d.isoformat()}.csv",
        mime="text/csv",
    )