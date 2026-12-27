"""Reminder evaluation, adherence analytics, and browser alert helpers."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd
import streamlit as st

import database as db


def _embed_html(html_content: str, height: int = 72) -> None:
    """Embed interactive HTML/JS using st.iframe on newer Streamlit, with legacy fallback."""
    if hasattr(st, "iframe"):
        st.iframe(html_content, height=height)
    else:
        import streamlit.components.v1 as components
        components.html(html_content, height=height)


def format_time_12h(hhmm: str) -> str:
    """Convert 'HH:MM' 24-hour time to readable '08:00 AM' format."""
    try:
        return datetime.strptime(hhmm.strip()[:5], "%H:%M").strftime("%I:%M %p")
    except ValueError:
        return hhmm


def _time_slot_label(hhmm: str) -> str:
    """Group a reminder time into Morning, Afternoon, Evening, or Night."""
    try:
        hour = int(hhmm.split(":")[0])
    except (ValueError, IndexError):
        return "Other"
    if 5 <= hour < 12:
        return "Morning"
    if 12 <= hour < 17:
        return "Afternoon"
    if 17 <= hour < 21:
        return "Evening"
    return "Night"


def _human_delta(minutes: int) -> str:
    """Format a signed minute difference as a short human-readable string."""
    abs_min = abs(minutes)
    if abs_min < 1:
        return "right now"
    hours, mins = divmod(abs_min, 60)
    parts: list[str] = []
    if hours:
        parts.append(f"{hours}h")
    if mins or not parts:
        parts.append(f"{mins}m")
    span = " ".join(parts)
    if minutes > 0:
        return f"In {span}"
    return f"Overdue {span}"


def build_daily_schedule(
    target_date: date | None = None,
    now: datetime | None = None,
    grace_minutes: int | None = None,
    include_private: bool = True,
) -> pd.DataFrame:
    """Build the evaluated medication schedule for a single date."""
    now = now or datetime.now()
    target_date = target_date or now.date()
    if grace_minutes is None:
        grace_minutes = int(db.get_setting("grace_minutes", "30"))

    meds = db.get_medicines(active_only=True, include_private=include_private)
    logs = db.get_logs_for_range(target_date, target_date, include_private=include_private)
    log_map = {(row["medicine_id"], row["scheduled_time"]): row for row in logs}

    target_str = target_date.isoformat()
    rows: list[dict[str, Any]] = []

    for med in meds:
        start_d = date.fromisoformat(med["start_date"])
        end_d = date.fromisoformat(med["end_date"])
        if not (start_d <= target_date <= end_d):
            continue

        for hhmm in med["times_list"]:
            hour, minute = map(int, hhmm.split(":"))
            sched_dt = datetime.combine(target_date, datetime.min.time()).replace(
                hour=hour, minute=minute
            )
            delta_min = int(round((sched_dt - now).total_seconds() / 60))
            log = log_map.get((med["id"], hhmm))

            snooze_until = None
            action_time = None
            note = ""
            log_id = None
            is_logged = False

            if log:
                is_logged = True
                log_id = log["log_id"]
                status = log["status"]
                action_time = log.get("action_time")
                snooze_until = log.get("snooze_until")
                note = log.get("note", "")

                if status == "Taken":
                    urgency = "Completed"
                elif status == "Skipped":
                    urgency = "Skipped"
                elif status == "Missed":
                    urgency = "Marked missed"
                elif status == "Snoozed":
                    if snooze_until and target_date == now.date():
                        try:
                            sh, sm = map(int, snooze_until.split(":"))
                            snooze_dt = datetime.combine(
                                target_date, datetime.min.time()
                            ).replace(hour=sh, minute=sm)
                            s_delta = int(round((snooze_dt - now).total_seconds() / 60))
                            if s_delta <= 0:
                                status = "Due Now"
                                urgency = f"Snooze ended ({format_time_12h(snooze_until)})"
                            else:
                                urgency = f"Snoozed until {format_time_12h(snooze_until)}"
                        except ValueError:
                            urgency = f"Snoozed ({snooze_until})"
                    else:
                        urgency = "Snoozed"
                else:
                    urgency = status
            else:
                if target_date < now.date():
                    status = "Missed"
                    urgency = "No record logged"
                elif target_date > now.date():
                    status = "Upcoming"
                    urgency = f"Scheduled {format_time_12h(hhmm)}"
                else:
                    if delta_min > 15:
                        status = "Upcoming"
                        urgency = _human_delta(delta_min)
                    elif -grace_minutes <= delta_min <= 15:
                        status = "Due Now"
                        urgency = "Due now" if delta_min >= -1 else _human_delta(delta_min)
                    else:
                        status = "Missed"
                        urgency = _human_delta(delta_min)

            rows.append(
                {
                    "medicine_id": med["id"],
                    "name": med["name"],
                    "dosage": med["dosage"],
                    "form": med["form"],
                    "category": med["category"],
                    "instructions": med["instructions"],
                    "share_with_caregiver": bool(med["share_with_caregiver"]),
                    "notes": med["notes"],
                    "scheduled_date": target_str,
                    "scheduled_time": hhmm,
                    "time_label": format_time_12h(hhmm),
                    "slot": _time_slot_label(hhmm),
                    "scheduled_dt": sched_dt,
                    "minutes_delta": delta_min,
                    "status": status,
                    "urgency": urgency,
                    "is_logged": is_logged,
                    "log_id": log_id,
                    "action_time": action_time,
                    "snooze_until": snooze_until,
                    "note": note,
                }
            )

    if not rows:
        return pd.DataFrame(
            columns=[
                "medicine_id",
                "name",
                "dosage",
                "form",
                "category",
                "instructions",
                "share_with_caregiver",
                "notes",
                "scheduled_date",
                "scheduled_time",
                "time_label",
                "slot",
                "scheduled_dt",
                "minutes_delta",
                "status",
                "urgency",
                "is_logged",
                "log_id",
                "action_time",
                "snooze_until",
                "note",
            ]
        )

    df = pd.DataFrame(rows).sort_values(["scheduled_time", "name"]).reset_index(drop=True)
    return df


def compute_adherence_report(
    start_date: date,
    end_date: date,
    medicine_id: int | None = None,
    include_private: bool = True,
) -> dict[str, Any]:
    """Aggregate adherence statistics across a date range for charts and reports."""
    now = datetime.now()
    grace = int(db.get_setting("grace_minutes", "30"))
    meds = db.get_medicines(active_only=False, include_private=include_private)
    if medicine_id is not None:
        meds = [m for m in meds if m["id"] == medicine_id]

    logs = db.get_logs_for_range(start_date, end_date, include_private=include_private)
    if medicine_id is not None:
        logs = [r for r in logs if r["medicine_id"] == medicine_id]
    log_map = {
        (r["medicine_id"], r["scheduled_date"], r["scheduled_time"]): r for r in logs
    }

    all_rows: list[dict[str, Any]] = []
    current_d = start_date
    while current_d <= end_date:
        day_str = current_d.isoformat()
        for med in meds:
            m_start = date.fromisoformat(med["start_date"])
            m_end = date.fromisoformat(med["end_date"])
            if not (m_start <= current_d <= m_end):
                continue
            for hhmm in med["times_list"]:
                log = log_map.get((med["id"], day_str, hhmm))
                hour, minute = map(int, hhmm.split(":"))
                sched_dt = datetime.combine(current_d, datetime.min.time()).replace(
                    hour=hour, minute=minute
                )
                delta_min = int(round((sched_dt - now).total_seconds() / 60))

                if log:
                    status = log["status"]
                elif not med["is_active"]:
                    continue
                elif current_d < now.date():
                    status = "Missed"
                elif current_d > now.date():
                    status = "Upcoming"
                elif delta_min < -grace:
                    status = "Missed"
                else:
                    status = "Upcoming"

                all_rows.append(
                    {
                        "date": day_str,
                        "medicine_id": med["id"],
                        "name": med["name"],
                        "dosage": med["dosage"],
                        "category": med["category"],
                        "scheduled_time": hhmm,
                        "time_label": format_time_12h(hhmm),
                        "slot": _time_slot_label(hhmm),
                        "status": status,
                    }
                )
        current_d += timedelta(days=1)

    detail_df = pd.DataFrame(all_rows)
    if detail_df.empty:
        return {
            "total_due": 0,
            "taken": 0,
            "missed": 0,
            "skipped": 0,
            "snoozed": 0,
            "upcoming": 0,
            "adherence_pct": 0.0,
            "current_streak": 0,
            "best_streak": 0,
            "daily_df": pd.DataFrame(),
            "by_medicine_df": pd.DataFrame(),
            "by_slot_df": pd.DataFrame(),
            "detail_df": detail_df,
        }

    counts = detail_df["status"].value_counts().to_dict()
    taken = int(counts.get("Taken", 0))
    missed = int(counts.get("Missed", 0))
    skipped = int(counts.get("Skipped", 0))
    snoozed = int(counts.get("Snoozed", 0))
    upcoming = int(counts.get("Upcoming", 0))
    total_due = taken + missed + skipped + snoozed
    adherence_pct = round((taken / total_due) * 100, 1) if total_due > 0 else 0.0

    daily_rows: list[dict[str, Any]] = []
    for day_str, grp in detail_df.groupby("date", sort=True):
        vc = grp["status"].value_counts().to_dict()
        d_taken = int(vc.get("Taken", 0))
        d_missed = int(vc.get("Missed", 0))
        d_skipped = int(vc.get("Skipped", 0))
        d_snoozed = int(vc.get("Snoozed", 0))
        d_due = d_taken + d_missed + d_skipped + d_snoozed
        d_pct = round((d_taken / d_due) * 100, 1) if d_due > 0 else None
        daily_rows.append(
            {
                "date": day_str,
                "Taken": d_taken,
                "Missed": d_missed,
                "Skipped": d_skipped,
                "Snoozed": d_snoozed,
                "Due": d_due,
                "Adherence": d_pct,
            }
        )
    daily_df = pd.DataFrame(daily_rows)

    completed_days = daily_df[daily_df["Due"] > 0].copy()
    best_streak = 0
    running = 0
    for pct in completed_days["Adherence"]:
        if pct is not None and pct >= 80.0:
            running += 1
            best_streak = max(best_streak, running)
        else:
            running = 0

    current_streak = 0
    for pct in reversed(completed_days["Adherence"].tolist()):
        if pct is not None and pct >= 80.0:
            current_streak += 1
        else:
            break

    med_rows: list[dict[str, Any]] = []
    for med_name, grp in detail_df.groupby("name", sort=True):
        vc = grp["status"].value_counts().to_dict()
        m_taken = int(vc.get("Taken", 0))
        m_due = m_taken + int(vc.get("Missed", 0)) + int(vc.get("Skipped", 0)) + int(vc.get("Snoozed", 0))
        m_pct = round((m_taken / m_due) * 100, 1) if m_due > 0 else 0.0
        med_rows.append(
            {
                "Medicine": med_name,
                "Taken": m_taken,
                "Missed": int(vc.get("Missed", 0)),
                "Skipped": int(vc.get("Skipped", 0)),
                "Due": m_due,
                "Adherence": m_pct,
            }
        )
    by_medicine_df = pd.DataFrame(med_rows).sort_values("Adherence", ascending=True)

    slot_order = ["Morning", "Afternoon", "Evening", "Night", "Other"]
    slot_rows: list[dict[str, Any]] = []
    for slot_name in slot_order:
        grp = detail_df[detail_df["slot"] == slot_name]
        if grp.empty:
            continue
        vc = grp["status"].value_counts().to_dict()
        s_taken = int(vc.get("Taken", 0))
        s_due = s_taken + int(vc.get("Missed", 0)) + int(vc.get("Skipped", 0)) + int(vc.get("Snoozed", 0))
        slot_rows.append(
            {
                "Slot": slot_name,
                "Taken": s_taken,
                "Missed": int(vc.get("Missed", 0)),
                "Skipped": int(vc.get("Skipped", 0)),
                "Due": s_due,
                "Adherence": round((s_taken / s_due) * 100, 1) if s_due > 0 else 0.0,
            }
        )
    by_slot_df = pd.DataFrame(slot_rows)

    return {
        "total_due": total_due,
        "taken": taken,
        "missed": missed,
        "skipped": skipped,
        "snoozed": snoozed,
        "upcoming": upcoming,
        "adherence_pct": adherence_pct,
        "current_streak": current_streak,
        "best_streak": best_streak,
        "daily_df": daily_df,
        "by_medicine_df": by_medicine_df,
        "by_slot_df": by_slot_df,
        "detail_df": detail_df,
    }


def snooze_dose(
    medicine_id: int,
    scheduled_date: str,
    scheduled_time: str,
    snooze_minutes: int | None = None,
) -> str:
    """Snooze a dose relative to now and return the new HH:MM wake-up time."""
    if snooze_minutes is None:
        snooze_minutes = int(db.get_setting("snooze_minutes", "15"))
    wake_dt = datetime.now() + timedelta(minutes=snooze_minutes)
    wake_hhmm = wake_dt.strftime("%H:%M")
    db.log_dose(
        medicine_id=medicine_id,
        scheduled_date=scheduled_date,
        scheduled_time=scheduled_time,
        status="Snoozed",
        snooze_until=wake_hhmm,
        note=f"Snoozed {snooze_minutes} min",
    )
    return wake_hhmm


def trigger_browser_notification(
    title: str,
    body: str,
    tag: str = "medireminder",
    play_sound: bool = False,
) -> None:
    """Fire a browser Web Notification (and optional gentle chime) via sandboxed JS."""
    title_js = json.dumps(title)
    body_js = json.dumps(body)
    tag_js = json.dumps(tag)
    sound_js = "true" if play_sound else "false"

    _embed_html(
        f"""
        <script>
        (function() {{
          const title = {title_js};
          const body = {body_js};
          const tag = {tag_js};
          const playSound = {sound_js};

          if (playSound) {{
            try {{
              const AudioCtx = window.AudioContext || window.webkitAudioContext;
              if (AudioCtx) {{
                const ctx = new AudioCtx();
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                osc.type = "sine";
                osc.frequency.setValueAtTime(587.33, ctx.currentTime);
                osc.frequency.exponentialRampToValueAtTime(880, ctx.currentTime + 0.18);
                gain.gain.setValueAtTime(0.08, ctx.currentTime);
                gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.45);
                osc.connect(gain);
                gain.connect(ctx.destination);
                osc.start();
                osc.stop(ctx.currentTime + 0.46);
              }}
            }} catch (e) {{}}
          }}

          try {{
            if ("Notification" in window && Notification.permission === "granted") {{
              new Notification(title, {{ body: body, tag: tag }});
            }}
          }} catch (e) {{}}
        }})();
        </script>
        """,
        height=1,
    )


def render_browser_notification_controls() -> None:
    """Render an interactive widget to enable and test browser Notification API alerts."""
    _embed_html(
        """
        <div style="font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
                    display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
                    padding: 12px 14px; border-radius: 12px;
                    background: #F0FDFA; border: 1px solid #99F6E4;">
          <button id="enableBtn" style="background:#0F766E; color:#fff; border:none;
                  padding:8px 14px; border-radius:8px; cursor:pointer; font-weight:600; font-size:13px;">
            🔔 Enable Browser Alerts
          </button>
          <button id="testBtn" style="background:#FFFFFF; color:#0F766E; border:1px solid #0F766E;
                  padding:8px 14px; border-radius:8px; cursor:pointer; font-weight:600; font-size:13px;">
            ▶ Send Test Alert
          </button>
          <span id="statusText" style="font-size:13px; color:#334155;"></span>
        </div>
        <script>
        (function() {
          const statusEl = document.getElementById("statusText");
          const enableBtn = document.getElementById("enableBtn");
          const testBtn = document.getElementById("testBtn");

          function updateStatus() {
            if (!("Notification" in window)) {
              statusEl.textContent = "Browser notifications unavailable here (in-app toast alerts remain active).";
              statusEl.style.color = "#92400E";
              enableBtn.disabled = true;
              enableBtn.style.opacity = "0.6";
              return;
            }
            const perm = Notification.permission;
            if (perm === "granted") {
              statusEl.textContent = "Browser alerts are enabled.";
              statusEl.style.color = "#065F46";
            } else if (perm === "denied") {
              statusEl.textContent = "Browser alerts blocked by browser settings (in-app alerts remain active).";
              statusEl.style.color = "#991B1B";
            } else {
              statusEl.textContent = "Permission not requested yet.";
              statusEl.style.color = "#334155";
            }
          }

          function playChime() {
            try {
              const AudioCtx = window.AudioContext || window.webkitAudioContext;
              if (!AudioCtx) return;
              const ctx = new AudioCtx();
              const osc = ctx.createOscillator();
              const gain = ctx.createGain();
              osc.type = "sine";
              osc.frequency.setValueAtTime(587.33, ctx.currentTime);
              osc.frequency.exponentialRampToValueAtTime(880, ctx.currentTime + 0.18);
              gain.gain.setValueAtTime(0.09, ctx.currentTime);
              gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.45);
              osc.connect(gain);
              gain.connect(ctx.destination);
              osc.start();
              osc.stop(ctx.currentTime + 0.46);
            } catch (e) {}
          }

          enableBtn.addEventListener("click", async () => {
            if (!("Notification" in window)) return;
            try {
              await Notification.requestPermission();
            } catch (e) {
              statusEl.textContent = "Iframe blocked permission prompt; allow notifications in your browser bar.";
              statusEl.style.color = "#92400E";
              return;
            }
            updateStatus();
          });

          testBtn.addEventListener("click", () => {
            playChime();
            if ("Notification" in window && Notification.permission === "granted") {
              new Notification("MediReminder Test Alert", {
                body: "Time to take your scheduled medication!",
                tag: "medireminder-test-" + Date.now()
              });
              statusEl.textContent = "Test notification & chime sent!";
              statusEl.style.color = "#065F46";
            } else {
              statusEl.textContent = "Played chime! Enable browser notifications for system popups.";
              statusEl.style.color = "#0F766E";
            }
          });

          updateStatus();
        })();
        </script>
        """,
        height=72,
    )


def dispatch_due_alerts(schedule_df: pd.DataFrame, force: bool = False) -> int:
    """Emit in-app toasts and optional browser notifications for due/missed doses."""
    if schedule_df.empty:
        return 0

    browser_enabled = db.get_setting("browser_notifications", "1") == "1"
    sound_enabled = db.get_setting("sound_alerts", "1") == "1"
    sent_keys: set[str] = st.session_state.setdefault("sent_alert_keys", set())

    actionable = schedule_df[schedule_df["status"].isin(["Due Now", "Missed"])]
    fired = 0
    for _, row in actionable.iterrows():
        key = f"{row['scheduled_date']}|{row['medicine_id']}|{row['scheduled_time']}|{row['status']}"
        if not force and key in sent_keys:
            continue
        sent_keys.add(key)
        fired += 1

        if row["status"] == "Due Now":
            msg = f"Due now: {row['name']} ({row['dosage']}) • {row['instructions']}"
            st.toast(msg, icon="⏰")
            if browser_enabled and fired == 1:
                trigger_browser_notification(
                    "MediReminder • Dose Due",
                    f"{row['name']} ({row['dosage']}) — {row['time_label']}",
                    tag=key,
                    play_sound=sound_enabled,
                )
        else:
            msg = f"Missed: {row['name']} ({row['dosage']}) scheduled at {row['time_label']}"
            st.toast(msg, icon="⚠️")

    return fired