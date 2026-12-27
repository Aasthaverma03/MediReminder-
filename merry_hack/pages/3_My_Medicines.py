"""My Medicines — View, search, update, pause/resume, and delete saved medicines."""

from __future__ import annotations

import html
from datetime import date

import streamlit as st

import database as db
import reminder
import ui

ui.setup_page("My Medicines", icon="💊")

ui.render_hero(
    "💊 My Medicines",
    "Manage all active and paused medications, update schedules, control caregiver visibility, or remove completed courses.",
)

meds = db.get_medicines(active_only=False)

if not meds:
    ui.render_empty_state(
        "📭",
        "No medicines saved yet",
        "Add your first medication to manage schedules and reminders.",
    )
    st.page_link("pages/2_Add_Medicine.py", label="➕ Add Medicine")
    st.stop()

f1, f2, f3, f4 = st.columns([2, 1.1, 1.1, 1.1])
with f1:
    search = st.text_input("Search", placeholder="Search name, dosage, or notes...", label_visibility="collapsed")
with f2:
    status_filter = st.selectbox("Status", ["All Status", "Active Only", "Paused Only"], label_visibility="collapsed")
with f3:
    categories = ["All Categories"] + sorted({m["category"] for m in meds})
    cat_filter = st.selectbox("Category", categories, label_visibility="collapsed")
with f4:
    privacy_filter = st.selectbox("Sharing", ["All Visibility", "Shared", "Private"], label_visibility="collapsed")

filtered_meds = []
q = search.strip().lower()
for med in meds:
    if q and q not in f"{med['name']} {med['dosage']} {med['notes']} {med['category']}".lower():
        continue
    if status_filter == "Active Only" and not med["is_active"]:
        continue
    if status_filter == "Paused Only" and med["is_active"]:
        continue
    if cat_filter != "All Categories" and med["category"] != cat_filter:
        continue
    if privacy_filter == "Shared" and not med["share_with_caregiver"]:
        continue
    if privacy_filter == "Private" and med["share_with_caregiver"]:
        continue
    filtered_meds.append(med)

st.caption(f"Showing {len(filtered_meds)} of {len(meds)} saved medicines")

pending_delete = st.session_state.get("confirm_delete_med_id")

for med in filtered_meds:
    med_id = int(med["id"])
    times_pretty = ", ".join(reminder.format_time_12h(t) for t in med["times_list"])
    active_badge = (
        '<span class="medi-badge badge-taken">Active</span>'
        if med["is_active"]
        else '<span class="medi-badge badge-skipped">Paused</span>'
    )
    privacy_badge = ui.privacy_badge_html(bool(med["share_with_caregiver"]))

    with st.container(border=True):
        top_l, top_r = st.columns([3.2, 1.3], vertical_alignment="center")
        with top_l:
            st.markdown(
                f"""
                <div class="medi-card-title">
                  💊 {html.escape(med['name'])} &nbsp;<span style="font-weight:500;color:#64748B;">{html.escape(med['dosage'])} • {html.escape(med['form'])}</span>
                  &nbsp;{active_badge} {privacy_badge}
                </div>
                <div class="medi-card-meta">
                  🕒 {html.escape(times_pretty)} &nbsp;|&nbsp;
                  🍽️ {html.escape(med['instructions'])} &nbsp;|&nbsp;
                  🏷️ {html.escape(med['category'])} &nbsp;|&nbsp;
                  📅 {html.escape(med['start_date'])} → {html.escape(med['end_date'])}
                </div>
                """,
                unsafe_allow_html=True,
            )
            if med.get("notes"):
                st.caption(f"📝 {med['notes']}")

        with top_r:
            btn_a, btn_b = st.columns(2)
            with btn_a:
                toggle_label = "Pause" if med["is_active"] else "Resume"
                if st.button(toggle_label, key=f"toggle_{med_id}", width="stretch"):
                    db.set_medicine_active(med_id, not bool(med["is_active"]))
                    st.toast(f"{med['name']} {'paused' if med['is_active'] else 'resumed'}.", icon="✅")
                    st.rerun()
            with btn_b:
                if st.button("Delete", key=f"del_req_{med_id}", width="stretch"):
                    st.session_state["confirm_delete_med_id"] = med_id
                    st.rerun()

        if pending_delete == med_id:
            st.warning(f"Delete **{med['name']}** and all of its dose history? This cannot be undone.")
            dc1, dc2, _ = st.columns([1, 1, 3])
            with dc1:
                if st.button("Yes, Delete", key=f"del_yes_{med_id}", type="primary", width="stretch"):
                    db.delete_medicine(med_id)
                    st.session_state.pop("confirm_delete_med_id", None)
                    st.toast(f"Deleted {med['name']}.", icon="🗑️")
                    st.rerun()
            with dc2:
                if st.button("Cancel", key=f"del_no_{med_id}", width="stretch"):
                    st.session_state.pop("confirm_delete_med_id", None)
                    st.rerun()

        with st.expander(f"✏️ Edit {med['name']}"):
            with st.form(f"edit_form_{med_id}"):
                ec1, ec2 = st.columns(2)
                with ec1:
                    new_name = st.text_input("Medicine Name", value=med["name"])
                    new_dosage = st.text_input("Dosage", value=med["dosage"])
                    form_idx = db.MEDICINE_FORMS.index(med["form"]) if med["form"] in db.MEDICINE_FORMS else 0
                    new_form = st.selectbox("Form", db.MEDICINE_FORMS, index=form_idx)
                    cat_idx = db.MEDICINE_CATEGORIES.index(med["category"]) if med["category"] in db.MEDICINE_CATEGORIES else 0
                    new_category = st.selectbox("Category", db.MEDICINE_CATEGORIES, index=cat_idx)
                with ec2:
                    inst_idx = db.INSTRUCTION_OPTIONS.index(med["instructions"]) if med["instructions"] in db.INSTRUCTION_OPTIONS else 0
                    new_instructions = st.selectbox("Instructions", db.INSTRUCTION_OPTIONS, index=inst_idx)
                    new_start = st.date_input("Start Date", value=date.fromisoformat(med["start_date"]))
                    new_end = st.date_input("End Date", value=date.fromisoformat(med["end_date"]))
                    new_share = st.toggle("Share with caregivers", value=bool(med["share_with_caregiver"]))
                    new_active = st.toggle("Active schedule", value=bool(med["is_active"]))

                times_str = st.text_input(
                    "Reminder Times (24h comma-separated, e.g. 08:00, 20:00)",
                    value=", ".join(med["times_list"]),
                )
                new_notes = st.text_area("Notes", value=med.get("notes", ""), height=70)
                save_btn = st.form_submit_button("Save Changes", type="primary")

                if save_btn:
                    parsed_times = db.parse_times(times_str)
                    if not new_name.strip() or not new_dosage.strip():
                        st.error("Name and dosage cannot be empty.")
                    elif new_end < new_start:
                        st.error("End date must be on or after the start date.")
                    elif not parsed_times:
                        st.error("Enter at least one valid HH:MM time (e.g., 08:00, 20:30).")
                    else:
                        db.update_medicine(
                            medicine_id=med_id,
                            name=new_name,
                            dosage=new_dosage,
                            reminder_times=parsed_times,
                            start_date=new_start,
                            end_date=new_end,
                            form=new_form,
                            category=new_category,
                            instructions=new_instructions,
                            share_with_caregiver=new_share,
                            is_active=new_active,
                            notes=new_notes,
                        )
                        st.success(f"Updated **{new_name.strip()}**!")
                        st.rerun()