"""Reminder Center — Live due/missed queue, snooze controls, and browser notifications."""

from __future__ import annotations

import html
from datetime import date, datetime

import streamlit as st

import database as db
import reminder
import ui

ui.setup_page("Reminder Center", icon="🔔")

ui.render_hero(
    "🔔 Reminder Center",
    "Stay ahead of due and overdue doses with live auto-checks, snooze timers, in-app toasts, and browser Notification API alerts.",
)

st.markdown('<div class="medi-section-title">Browser Notification & Sound Alerts</div>', unsafe_allow_html=True)
reminder.render_browser_notification_controls()

with st.expander("⚙️ Alert Timing Preferences"):
    s_col1, s_col2, s_col3, s_col4 = st.columns(4)
    grace_val = int(db.get_setting("grace_minutes", "30"))
    snooze_val = int(db.get_setting("snooze_minutes", "15"))
    browser_val = db.get_setting("browser_notifications", "1") == "1"
    sound_val = db.get_setting("sound_alerts", "1") == "1"

    with s_col1:
        new_grace = st.number_input("Grace window (min)", min_value=5, max_value=180, value=grace_val, step=5)
    with s_col2:
        new_snooze = st.number_input("Default snooze (min)", min_value=5, max_value=120, value=snooze_val, step=5)
    with s_col3:
        new_browser = st.toggle("Browser popups", value=browser_val)
    with s_col4:
        new_sound = st.toggle("Chime sound", value=sound_val)

    c_save, c_test = st.columns([1, 2])
    with c_save:
        if st.button("Save Alert Settings", type="primary"):
            db.set_setting("grace_minutes", new_grace)
            db.set_setting("snooze_minutes", new_snooze)
            db.set_setting("browser_notifications", "1" if new_browser else "0")
            db.set_setting("sound_alerts", "1" if new_sound else "0")
            st.success("Alert settings saved!")
            st.rerun()
    with c_test:
        if st.button("🔄 Check Due Reminders & Re-alert Now"):
            st.session_state.pop("sent_alert_keys", None)
            sched_now = reminder.build_daily_schedule()
            count = reminder.dispatch_due_alerts(sched_now, force=True)
            if count == 0:
                st.toast("All clear — no due or missed doses right now!", icon="✅")

st.markdown("")


def _render_reminder_queue(df_slice, section_key: str, allow_actions: bool = True) -> None:
    today_iso = date.today().isoformat()
    snooze_min = int(db.get_setting("snooze_minutes", "15"))

    for _, row in df_slice.iterrows():
        med_id = int(row["medicine_id"])
        hhmm = row["scheduled_time"]
        k = f"rem_{section_key}_{med_id}_{hhmm}"

        with st.container(border=True):
            col_info, col_badge, col_act = st.columns([2.8, 1.3, 2.0], vertical_alignment="center")
            with col_info:
                st.markdown(
                    f"""
                    <div class="medi-card-title">💊 {html.escape(row['name'])} &nbsp;<span style="font-weight:500;color:#64748B;">{html.escape(row['dosage'])}</span></div>
                    <div class="medi-card-meta">
                      🕒 <strong>{html.escape(row['time_label'])}</strong> • {html.escape(row['instructions'])} • {html.escape(row['urgency'])}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with col_badge:
                st.markdown(ui.status_badge_html(row["status"]), unsafe_allow_html=True)
            with col_act:
                if allow_actions:
                    b1, b2, b3 = st.columns(3)
                    with b1:
                        if st.button("✓ Take", key=f"{k}_t", type="primary", width="stretch"):
                            db.log_dose(med_id, today_iso, hhmm, "Taken", note="Logged from Reminder Center")
                            st.toast(f"Marked {row['name']} as Taken!", icon="✅")
                            st.rerun()
                    with b2:
                        if st.button(f"+{snooze_min}m", key=f"{k}_s", help=f"Snooze {snooze_min} minutes", width="stretch"):
                            wake = reminder.snooze_dose(med_id, today_iso, hhmm, snooze_min)
                            st.toast(f"Snoozed until {reminder.format_time_12h(wake)}", icon="⏰")
                            st.rerun()
                    with b3:
                        if st.button("Skip", key=f"{k}_k", width="stretch"):
                            db.log_dose(med_id, today_iso, hhmm, "Skipped", note="Skipped from Reminder Center")
                            st.rerun()
                else:
                    if row.get("action_time"):
                        st.caption(f"Logged at {str(row['action_time'])[11:16]}")
                    if row.get("log_id") is not None and st.button("Undo", key=f"{k}_u", width="stretch"):
                        db.delete_dose_log(int(row["log_id"]))
                        st.rerun()


@st.fragment(run_every=60)
def live_reminders_panel() -> None:
    now = datetime.now()
    schedule_df = reminder.build_daily_schedule(now.date(), now)
    reminder.dispatch_due_alerts(schedule_df)

    st.caption(f"Auto-checking reminders every 60s • Last checked: {now.strftime('%I:%M:%S %p')}")

    if schedule_df.empty:
        ui.render_empty_state(
            "🔔",
            "No reminders scheduled today",
            "Add a medicine to automatically generate timed reminders here.",
        )
        return

    due_df = schedule_df[schedule_df["status"] == "Due Now"]
    missed_df = schedule_df[schedule_df["status"] == "Missed"]
    snoozed_df = schedule_df[schedule_df["status"] == "Snoozed"]
    upcoming_df = schedule_df[schedule_df["status"] == "Upcoming"]
    done_df = schedule_df[schedule_df["status"].isin(["Taken", "Skipped"])]

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        ui.render_kpi_card("Due Now", str(len(due_df)), "Action needed", "#B45309" if not due_df.empty else "#0F766E")
    with k2:
        ui.render_kpi_card("Missed / Overdue", str(len(missed_df)), "Past grace window", "#991B1B" if not missed_df.empty else "#0F766E")
    with k3:
        ui.render_kpi_card("Snoozed", str(len(snoozed_df)), "Paused briefly", "#5B21B6")
    with k4:
        ui.render_kpi_card("Upcoming Today", str(len(upcoming_df)), f"{len(done_df)} already completed", "#0369A1")

    st.markdown("")
    t1, t2, t3, t4 = st.tabs(
        [
            f"⏰ Due & Overdue ({len(due_df) + len(missed_df)})",
            f"zz Snoozed ({len(snoozed_df)})",
            f"◔ Upcoming ({len(upcoming_df)})",
            f"✓ Completed ({len(done_df)})",
        ]
    )

    with t1:
        if due_df.empty and missed_df.empty:
            ui.render_empty_state("🎉", "All caught up!", "You have no due or missed doses right now.")
        else:
            if not due_df.empty:
                st.markdown("**Due Now**")
                _render_reminder_queue(due_df, "due")
            if not missed_df.empty:
                st.markdown("**Missed / Overdue**")
                _render_reminder_queue(missed_df, "missed")

    with t2:
        if snoozed_df.empty:
            st.info("No snoozed reminders.")
        else:
            _render_reminder_queue(snoozed_df, "snoozed")

    with t3:
        if upcoming_df.empty:
            st.info("No more upcoming reminders for today.")
        else:
            _render_reminder_queue(upcoming_df, "upcoming")

    with t4:
        if done_df.empty:
            st.info("No completed doses yet today.")
        else:
            _render_reminder_queue(done_df, "done", allow_actions=False)


live_reminders_panel()