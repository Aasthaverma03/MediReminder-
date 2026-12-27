"""Home Dashboard — Today's medicine schedule, progress chart, and quick actions."""

from __future__ import annotations

import html
from datetime import date, datetime

import plotly.graph_objects as go
import streamlit as st

import database as db
import reminder
import ui

ui.setup_page("Dashboard", icon="📊")

today = date.today()
now = datetime.now()
patient_name = db.get_setting("patient_name", "Alex Morgan")
ui.render_hero(
    "📊 Home Dashboard",
    f"Today's schedule for {patient_name} • {today.strftime('%A, %B %d, %Y')} • Updated {now.strftime('%I:%M %p')}",
)

schedule_df = reminder.build_daily_schedule(today, now)
reminder.dispatch_due_alerts(schedule_df)

total = len(schedule_df)
taken = int((schedule_df["status"] == "Taken").sum()) if not schedule_df.empty else 0
due_now = int((schedule_df["status"] == "Due Now").sum()) if not schedule_df.empty else 0
upcoming = int((schedule_df["status"] == "Upcoming").sum()) if not schedule_df.empty else 0
missed = int((schedule_df["status"] == "Missed").sum()) if not schedule_df.empty else 0
snoozed = int((schedule_df["status"] == "Snoozed").sum()) if not schedule_df.empty else 0
skipped = int((schedule_df["status"] == "Skipped").sum()) if not schedule_df.empty else 0
pct = round((taken / total) * 100, 1) if total > 0 else 0.0

c1, c2, c3, c4 = st.columns(4)
with c1:
    ui.render_kpi_card("Scheduled Today", str(total), f"{taken} completed", "#0F766E")
with c2:
    ui.render_kpi_card("Taken", str(taken), f"{pct:.0f}% adherence today", "#166534")
with c3:
    ui.render_kpi_card("Due / Upcoming", str(due_now + upcoming), f"{due_now} due • {upcoming} upcoming", "#0369A1")
with c4:
    ui.render_kpi_card("Missed", str(missed), f"{snoozed} snoozed • {skipped} skipped", "#991B1B" if missed else "#0F766E")

st.markdown("")
left_col, right_col = st.columns([2.2, 1], gap="large")

with left_col:
    header_l, header_r = st.columns([2, 1], vertical_alignment="center")
    with header_l:
        st.markdown('<div class="medi-section-title">Today\'s Medicine Schedule</div>', unsafe_allow_html=True)
    with header_r:
        slot_filter = st.selectbox(
            "Time of day",
            ["All Slots", "Morning", "Afternoon", "Evening", "Night"],
            label_visibility="collapsed",
        )

    if schedule_df.empty:
        ui.render_empty_state(
            "💊",
            "No doses scheduled for today",
            "Add your first medicine from the Add Medicine page to start tracking your daily schedule.",
        )
        st.page_link("pages/2_Add_Medicine.py", label="➕ Add a Medicine")
    else:
        display_df = schedule_df
        if slot_filter != "All Slots":
            display_df = schedule_df[schedule_df["slot"] == slot_filter]

        if display_df.empty:
            st.info(f"No medicines scheduled for {slot_filter}.")
        else:
            for _, row in display_df.iterrows():
                med_id = int(row["medicine_id"])
                hhmm = row["scheduled_time"]
                key_prefix = f"dash_{med_id}_{hhmm}"

                with st.container(border=True):
                    info_col, status_col, action_col = st.columns([2.7, 1.3, 1.9], vertical_alignment="center")
                    with info_col:
                        privacy_badge = ui.privacy_badge_html(bool(row["share_with_caregiver"]))
                        st.markdown(
                            f"""
                            <div class="medi-card-title">💊 {html.escape(row['name'])} &nbsp;<span style="font-weight:500;color:#64748B;">{html.escape(row['dosage'])}</span> {privacy_badge}</div>
                            <div class="medi-card-meta">
                              🕒 <strong>{html.escape(row['time_label'])}</strong> ({html.escape(row['slot'])}) • {html.escape(row['form'])} • {html.escape(row['instructions'])}
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    with status_col:
                        st.markdown(ui.status_badge_html(row["status"]), unsafe_allow_html=True)
                        st.caption(row["urgency"])
                    with action_col:
                        if row["status"] == "Taken":
                            b1, b2 = st.columns(2)
                            with b1:
                                if row.get("action_time"):
                                    try:
                                        t_done = datetime.strptime(str(row["action_time"]), "%Y-%m-%d %H:%M:%S").strftime("%I:%M %p")
                                        st.caption(f"At {t_done}")
                                    except ValueError:
                                        st.caption("Logged")
                            with b2:
                                if row.get("log_id") is not None and st.button("Undo", key=f"{key_prefix}_undo", width="stretch"):
                                    db.delete_dose_log(int(row["log_id"]))
                                    st.rerun()
                        else:
                            b1, b2, b3 = st.columns(3)
                            with b1:
                                if st.button("✓ Take", key=f"{key_prefix}_take", type="primary", width="stretch"):
                                    db.log_dose(med_id, today, hhmm, "Taken", note="Marked taken on Dashboard")
                                    st.toast(f"Logged {row['name']} as Taken!", icon="✅")
                                    st.rerun()
                            with b2:
                                if st.button("zz", key=f"{key_prefix}_snooze", help="Snooze reminder", width="stretch"):
                                    wake = reminder.snooze_dose(med_id, today.isoformat(), hhmm)
                                    st.toast(f"Snoozed {row['name']} until {reminder.format_time_12h(wake)}", icon="⏰")
                                    st.rerun()
                            with b3:
                                if st.button("Skip", key=f"{key_prefix}_skip", width="stretch"):
                                    db.log_dose(med_id, today, hhmm, "Skipped", note="Skipped from Dashboard")
                                    st.rerun()

with right_col:
    st.markdown('<div class="medi-section-title">Daily Progress</div>', unsafe_allow_html=True)
    with st.container(border=True):
        if total > 0:
            labels = ["Taken", "Due Now", "Upcoming", "Missed", "Snoozed", "Skipped"]
            values = [taken, due_now, upcoming, missed, snoozed, skipped]
            colors = ["#10B981", "#F59E0B", "#38BDF8", "#EF4444", "#8B5CF6", "#94A3B8"]
            filtered = [(l, v, c) for l, v, c in zip(labels, values, colors) if v > 0]

            fig = go.Figure(
                data=[
                    go.Pie(
                        labels=[x[0] for x in filtered],
                        values=[x[1] for x in filtered],
                        hole=0.66,
                        marker=dict(colors=[x[2] for x in filtered]),
                        textinfo="none",
                        hovertemplate="<b>%{label}</b>: %{value} doses (%{percent})<extra></extra>",
                    )
                ]
            )
            fig.update_layout(
                height=260,
                margin=dict(t=10, b=10, l=10, r=10),
                showlegend=True,
                legend=dict(orientation="h", yanchor="top", y=-0.05, xanchor="center", x=0.5),
                annotations=[
                    dict(
                        text=f"<b>{pct:.0f}%</b><br><span style='font-size:12px;color:#64748B;'>Taken</span>",
                        x=0.5,
                        y=0.5,
                        font=dict(size=22, color="#0F172A"),
                        showarrow=False,
                    )
                ],
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
            )
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("Progress ring appears once you schedule a medicine.")

    st.markdown('<div class="medi-section-title">Quick Links</div>', unsafe_allow_html=True)
    with st.container(border=True):
        st.page_link("pages/2_Add_Medicine.py", label="➕ Add New Medicine")
        st.page_link("pages/4_Reminders.py", label="🔔 Open Reminder Center")
        st.page_link("pages/6_Reports.py", label="📈 View Weekly Reports")
        st.page_link("pages/7_Caregiver_Dashboard.py", label="👥 Caregiver Sharing")