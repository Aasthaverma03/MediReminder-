"""Caregiver Dashboard — Permission-gated shared status view and access management."""

from __future__ import annotations

import html
from datetime import date, timedelta

import plotly.graph_objects as go
import streamlit as st

import database as db
import reminder
import ui

ui.setup_page("Caregiver Dashboard", icon="👥")

ui.render_hero(
    "👥 Caregiver Dashboard",
    "Share live medication status securely with trusted family members or clinicians using access codes and granular permissions.",
)

sharing_enabled = db.get_setting("caregiver_sharing_enabled", "1") == "1"
patient_name = db.get_setting("patient_name", "Alex Morgan")

tab_view, tab_manage = st.tabs(["🔐 Caregiver Portal (Read-Only)", "⚙️ Patient Sharing Permissions"])

with tab_view:
    if not sharing_enabled:
        st.warning("Caregiver sharing is currently paused by the patient. Enable it in **Patient Sharing Permissions**.")
    else:
        active_caregiver = st.session_state.get("verified_caregiver")

        if not active_caregiver:
            with st.container(border=True):
                st.markdown("**Enter your Caregiver Access Code**")
                st.caption("Demo codes: `CARE-2026` (Sarah Morgan — Full Alerts & Reports) • `DOC-2026` (Dr. Raj Mehta — View Status)")
                with st.form("caregiver_login_form"):
                    code_input = st.text_input("Access Code", placeholder="e.g., CARE-2026", type="password")
                    unlock = st.form_submit_button("🔓 Unlock Shared View", type="primary")
                if unlock:
                    profile = db.verify_caregiver_access(code_input)
                    if profile:
                        st.session_state["verified_caregiver"] = profile
                        st.success(f"Welcome, {profile['name']}!")
                        st.rerun()
                    else:
                        st.error("Invalid or revoked access code. Please verify with the patient.")
        else:
            refreshed = [c for c in db.get_caregivers() if c["id"] == active_caregiver["id"] and c["is_enabled"]]
            if not refreshed:
                st.session_state.pop("verified_caregiver", None)
                st.warning("Your caregiver access has been revoked or updated.")
                st.rerun()

            caregiver = refreshed[0]
            perm = caregiver["permission_level"]

            top_l, top_r = st.columns([3, 1], vertical_alignment="center")
            with top_l:
                st.markdown(
                    f"""
                    <div class="medi-card" style="border-left:4px solid #0F766E;">
                      <div class="medi-card-title">Viewing {html.escape(patient_name)}'s Shared Status</div>
                      <div class="medi-card-meta">
                        Signed in as <strong>{html.escape(caregiver['name'])}</strong> ({html.escape(caregiver['relationship'])}) •
                        Permission: <span class="medi-badge badge-shared">{html.escape(perm)}</span>
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with top_r:
                if st.button("🔒 Sign Out", width="stretch"):
                    st.session_state.pop("verified_caregiver", None)
                    st.rerun()

            today_df = reminder.build_daily_schedule(date.today(), include_private=False)
            total = len(today_df)
            taken = int((today_df["status"] == "Taken").sum()) if total else 0
            missed = int((today_df["status"] == "Missed").sum()) if total else 0
            due_now = int((today_df["status"] == "Due Now").sum()) if total else 0

            k1, k2, k3 = st.columns(3)
            with k1:
                ui.render_kpi_card("Shared Doses Today", str(total), "Private medicines hidden", "#0F766E")
            with k2:
                ui.render_kpi_card("Taken Today", str(taken), f"{round(taken / total * 100) if total else 0}% complete", "#166534")
            with k3:
                ui.render_kpi_card("Needs Attention", str(missed + due_now), f"{missed} missed • {due_now} due now", "#991B1B" if missed else "#0F766E")

            if missed > 0 and caregiver["notify_missed"]:
                st.error(f"Alert: {patient_name} has **{missed}** missed/overdue shared dose{'s' if missed != 1 else ''} today.")

            st.markdown('<div class="medi-section-title">Today\'s Shared Schedule</div>', unsafe_allow_html=True)
            if today_df.empty:
                st.info("No shared medicines scheduled today.")
            else:
                for _, row in today_df.iterrows():
                    st.markdown(
                        f"""
                        <div class="medi-card" style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                          <div>
                            <div class="medi-card-title">💊 {html.escape(row['name'])} ({html.escape(row['dosage'])})</div>
                            <div class="medi-card-meta">🕒 {html.escape(row['time_label'])} • {html.escape(row['instructions'])} • {html.escape(row['urgency'])}</div>
                          </div>
                          <div>{ui.status_badge_html(row['status'])}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

            if perm in ("View Status & History", "Full Alerts & Reports"):
                st.markdown('<div class="medi-section-title">Recent 7-Day Shared History</div>', unsafe_allow_html=True)
                hist_df = db.get_logs_df(date.today() - timedelta(days=6), date.today(), include_private=False)
                if hist_df.empty:
                    st.info("No shared history logs in the last 7 days.")
                else:
                    show_df = hist_df[["scheduled_date", "scheduled_time", "name", "dosage", "status"]].copy()
                    show_df["Time"] = show_df["scheduled_time"].apply(reminder.format_time_12h)
                    st.dataframe(
                        show_df[["scheduled_date", "Time", "name", "dosage", "status"]].rename(
                            columns={"scheduled_date": "Date", "name": "Medicine", "dosage": "Dosage", "status": "Status"}
                        ),
                        width="stretch",
                        hide_index=True,
                    )
            else:
                st.info("History and weekly charts are hidden under **View Status** permission.")

            if perm == "Full Alerts & Reports":
                st.markdown('<div class="medi-section-title">7-Day Shared Adherence Trend</div>', unsafe_allow_html=True)
                rep = reminder.compute_adherence_report(
                    date.today() - timedelta(days=6), date.today(), include_private=False
                )
                daily_df = rep["daily_df"]
                if not daily_df.empty:
                    fig = go.Figure()
                    fig.add_bar(name="Taken", x=daily_df["date"], y=daily_df["Taken"], marker_color="#10B981")
                    fig.add_bar(name="Missed", x=daily_df["date"], y=daily_df["Missed"], marker_color="#EF4444")
                    fig.update_layout(
                        barmode="stack",
                        height=280,
                        margin=dict(t=20, b=25, l=15, r=15),
                        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(248,250,252,0.7)",
                    )
                    st.plotly_chart(fig, width="stretch")

with tab_manage:
    st.markdown('<div class="medi-section-title">Global Sharing Switch</div>', unsafe_allow_html=True)
    new_global = st.toggle(
        "Allow permitted caregivers to access my shared medication status",
        value=sharing_enabled,
    )
    if new_global != sharing_enabled:
        db.set_setting("caregiver_sharing_enabled", "1" if new_global else "0")
        st.toast("Global caregiver sharing updated.", icon="✅")
        st.rerun()

    st.caption("Tip: You can also mark individual medicines as **Private** in **Add Medicine** or **My Medicines** so they are never shown to caregivers.")

    st.markdown('<div class="medi-section-title">Invite a New Caregiver</div>', unsafe_allow_html=True)
    with st.form("add_caregiver_form", clear_on_submit=True):
        fc1, fc2, fc3 = st.columns(3)
        with fc1:
            cg_name = st.text_input("Caregiver Name *", placeholder="e.g., Jordan Lee")
        with fc2:
            cg_rel = st.text_input("Relationship *", placeholder="e.g., Spouse, Nurse")
        with fc3:
            cg_contact = st.text_input("Email / Phone", placeholder="optional")

        fc4, fc5 = st.columns([2, 1])
        with fc4:
            cg_perm = st.selectbox("Permission Level", db.PERMISSION_LEVELS, index=1)
        with fc5:
            cg_notify = st.toggle("Missed-dose alerts", value=True)

        create_cg = st.form_submit_button("➕ Generate Access Code & Add", type="primary")

    if create_cg:
        if not cg_name.strip() or not cg_rel.strip():
            st.error("Name and relationship are required.")
        else:
            _, raw_code = db.add_caregiver(
                name=cg_name,
                relationship=cg_rel,
                contact=cg_contact,
                permission_level=cg_perm,
                notify_missed=cg_notify,
            )
            st.success(f"Added **{cg_name.strip()}**! Share this one-time access code securely: `{raw_code}`")

    st.markdown('<div class="medi-section-title">Authorized Caregivers</div>', unsafe_allow_html=True)
    caregivers = db.get_caregivers()
    if not caregivers:
        st.info("No caregivers added yet.")
    else:
        for cg in caregivers:
            cg_id = int(cg["id"])
            status_badge = (
                '<span class="medi-badge badge-taken">Enabled</span>'
                if cg["is_enabled"]
                else '<span class="medi-badge badge-missed">Revoked</span>'
            )
            with st.container(border=True):
                cc1, cc2, cc3 = st.columns([2.2, 1.8, 1.2], vertical_alignment="center")
                with cc1:
                    st.markdown(
                        f"""
                        <div class="medi-card-title">{html.escape(cg['name'])} &nbsp;<span style="font-weight:500;color:#64748B;">({html.escape(cg['relationship'])})</span> {status_badge}</div>
                        <div class="medi-card-meta">Code: <code>{html.escape(cg['code_hint'])}</code> • {html.escape(cg['contact'] or 'No contact saved')}</div>
                        """,
                        unsafe_allow_html=True,
                    )
                with cc2:
                    p_idx = db.PERMISSION_LEVELS.index(cg["permission_level"])
                    new_perm = st.selectbox(
                        "Permission",
                        db.PERMISSION_LEVELS,
                        index=p_idx,
                        key=f"cg_perm_{cg_id}",
                        label_visibility="collapsed",
                    )
                    new_notify = st.checkbox("Missed alerts", value=bool(cg["notify_missed"]), key=f"cg_not_{cg_id}")
                    if new_perm != cg["permission_level"] or new_notify != bool(cg["notify_missed"]):
                        db.update_caregiver_permission(cg_id, new_perm, new_notify)
                        st.toast(f"Updated permissions for {cg['name']}.", icon="✅")
                        st.rerun()
                with cc3:
                    b_tog, b_del = st.columns(2)
                    with b_tog:
                        if st.button("Revoke" if cg["is_enabled"] else "Enable", key=f"cg_tog_{cg_id}", width="stretch"):
                            db.set_caregiver_enabled(cg_id, not bool(cg["is_enabled"]))
                            st.rerun()
                    with b_del:
                        if st.button("Remove", key=f"cg_del_{cg_id}", width="stretch"):
                            db.delete_caregiver(cg_id)
                            st.toast(f"Removed {cg['name']}.", icon="🗑️")
                            st.rerun()