"""SQLite persistence layer for MediReminder."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

import pandas as pd

DB_PATH = Path(__file__).resolve().parent / "medireminder.db"

DEFAULT_SETTINGS: dict[str, str] = {
    "patient_name": "Alex Morgan",
    "grace_minutes": "30",
    "snooze_minutes": "15",
    "browser_notifications": "1",
    "sound_alerts": "1",
    "auto_refresh_seconds": "60",
    "caregiver_sharing_enabled": "1",
}

MEDICINE_FORMS = ["Tablet", "Capsule", "Syrup", "Injection", "Drops", "Inhaler", "Other"]
MEDICINE_CATEGORIES = [
    "General",
    "Heart & BP",
    "Diabetes",
    "Vitamin / Supplement",
    "Antibiotic",
    "Pain Relief",
    "Respiratory",
    "Mental Wellness",
]
INSTRUCTION_OPTIONS = [
    "After food",
    "Before food",
    "With food",
    "Before breakfast",
    "At bedtime",
    "Empty stomach",
    "As directed",
]
PERMISSION_LEVELS = [
    "View Status",
    "View Status & History",
    "Full Alerts & Reports",
]


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with foreign keys enabled and row factory set."""
    conn = sqlite3.connect(DB_PATH, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _hash_access_code(code: str, salt: str | None = None) -> str:
    """Return a salted SHA-256 hash formatted as 'salt$digest'."""
    normalized = code.strip().upper()
    if salt is None:
        salt = secrets.token_hex(8)
    digest = hashlib.sha256(f"{salt}:{normalized}".encode("utf-8")).hexdigest()
    return f"{salt}${digest}"


def _verify_access_code(code: str, stored_hash: str) -> bool:
    """Verify a caregiver access code against a stored salted hash."""
    if "$" not in stored_hash:
        return False
    salt, _ = stored_hash.split("$", 1)
    candidate = _hash_access_code(code, salt)
    return hmac.compare_digest(candidate, stored_hash)


def _mask_code(code: str) -> str:
    """Return a short masked hint for display without exposing the full code."""
    cleaned = code.strip().upper()
    if len(cleaned) <= 4:
        return "••••"
    return f"••••-{cleaned[-4:]}"


def generate_access_code(prefix: str = "CARE") -> str:
    """Generate a readable caregiver share code."""
    token = secrets.token_hex(2).upper()
    return f"{prefix}-{token}"


def serialize_times(times: list[str]) -> str:
    """Normalize and serialize a list of HH:MM times as JSON."""
    unique_sorted = sorted({t.strip()[:5] for t in times if t and len(t.strip()) >= 4})
    return json.dumps(unique_sorted)


def parse_times(raw: str | list[str] | None) -> list[str]:
    """Parse reminder times from JSON string, comma-separated string, or list."""
    if raw is None:
        return []
    if isinstance(raw, list):
        items = [str(x).strip()[:5] for x in raw if str(x).strip()]
    else:
        text = str(raw).strip()
        if not text:
            return []
        try:
            decoded = json.loads(text)
            if isinstance(decoded, list):
                items = [str(x).strip()[:5] for x in decoded if str(x).strip()]
            else:
                items = [str(decoded).strip()[:5]]
        except (json.JSONDecodeError, TypeError):
            items = [part.strip()[:5] for part in text.split(",") if part.strip()]
    valid: list[str] = []
    for item in items:
        try:
            parsed = datetime.strptime(item, "%H:%M")
            valid.append(parsed.strftime("%H:%M"))
        except ValueError:
            continue
    return sorted(set(valid))


def init_db(seed_demo: bool = True) -> None:
    """Create tables if they do not exist and optionally populate starter data."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS medicines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                dosage TEXT NOT NULL,
                form TEXT NOT NULL DEFAULT 'Tablet',
                category TEXT NOT NULL DEFAULT 'General',
                reminder_times TEXT NOT NULL,
                instructions TEXT NOT NULL DEFAULT 'After food',
                start_date TEXT NOT NULL,
                end_date TEXT NOT NULL,
                share_with_caregiver INTEGER NOT NULL DEFAULT 1,
                is_active INTEGER NOT NULL DEFAULT 1,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS dose_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                medicine_id INTEGER NOT NULL,
                scheduled_date TEXT NOT NULL,
                scheduled_time TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('Taken', 'Missed', 'Skipped', 'Snoozed')),
                action_time TEXT,
                snooze_until TEXT,
                note TEXT NOT NULL DEFAULT '',
                UNIQUE(medicine_id, scheduled_date, scheduled_time),
                FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS caregivers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                relationship TEXT NOT NULL,
                contact TEXT NOT NULL DEFAULT '',
                access_code_hash TEXT NOT NULL,
                code_hint TEXT NOT NULL DEFAULT '••••',
                permission_level TEXT NOT NULL CHECK(
                    permission_level IN (
                        'View Status',
                        'View Status & History',
                        'Full Alerts & Reports'
                    )
                ),
                is_enabled INTEGER NOT NULL DEFAULT 1,
                notify_missed INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )

        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO app_settings (key, value) VALUES (?, ?)",
                (key, value),
            )

        med_count = conn.execute("SELECT COUNT(*) FROM medicines").fetchone()[0]
        if seed_demo and med_count == 0:
            _seed_demo_data(conn)


def _seed_demo_data(conn: sqlite3.Connection) -> None:
    """Populate realistic hackathon demo medicines, logs, and caregivers."""
    now = datetime.now()
    today = now.date()
    start_str = (today - timedelta(days=14)).isoformat()
    end_str = (today + timedelta(days=30)).isoformat()

    demo_meds = [
        (
            "Metformin",
            "500 mg",
            "Tablet",
            "Diabetes",
            serialize_times(["08:00", "20:00"]),
            "After food",
            start_str,
            end_str,
            1,
            1,
            "Take with a full glass of water.",
        ),
        (
            "Lisinopril",
            "10 mg",
            "Tablet",
            "Heart & BP",
            serialize_times(["08:30"]),
            "Before breakfast",
            start_str,
            end_str,
            1,
            1,
            "Monitor blood pressure weekly.",
        ),
        (
            "Vitamin D3",
            "1000 IU",
            "Capsule",
            "Vitamin / Supplement",
            serialize_times(["13:00"]),
            "With food",
            start_str,
            end_str,
            1,
            1,
            "Best absorbed with lunch.",
        ),
        (
            "Atorvastatin",
            "20 mg",
            "Tablet",
            "Heart & BP",
            serialize_times(["21:30"]),
            "At bedtime",
            start_str,
            end_str,
            1,
            1,
            "Avoid grapefruit juice.",
        ),
        (
            "Sertraline",
            "50 mg",
            "Tablet",
            "Mental Wellness",
            serialize_times(["09:00"]),
            "After food",
            start_str,
            end_str,
            0,  # Private by default to demonstrate caregiver privacy control
            1,
            "Private prescription — hidden from caregivers unless toggled.",
        ),
    ]

    med_ids: list[tuple[int, list[str]]] = []
    for med in demo_meds:
        cur = conn.execute(
            """
            INSERT INTO medicines (
                name, dosage, form, category, reminder_times, instructions,
                start_date, end_date, share_with_caregiver, is_active, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            med,
        )
        med_ids.append((int(cur.lastrowid), parse_times(med[4])))

    pattern_counter = 0
    for day_offset in range(14, 0, -1):
        day = today - timedelta(days=day_offset)
        day_str = day.isoformat()
        for med_id, times in med_ids:
            for hhmm in times:
                pattern_counter += 1
                hour, minute = map(int, hhmm.split(":"))
                if pattern_counter % 11 == 0:
                    status = "Missed"
                    action_time = None
                    note = "Missed reminder window"
                elif pattern_counter % 17 == 0:
                    status = "Skipped"
                    action_time = datetime.combine(
                        day, datetime.min.time()
                    ).replace(hour=hour, minute=min(minute + 20, 59)).strftime("%Y-%m-%d %H:%M:%S")
                    note = "Skipped intentionally (away from home)"
                else:
                    status = "Taken"
                    delay = (pattern_counter % 14) + 1
                    action_dt = datetime.combine(day, datetime.min.time()).replace(
                        hour=hour, minute=minute
                    ) + timedelta(minutes=delay)
                    action_time = action_dt.strftime("%Y-%m-%d %H:%M:%S")
                    note = ""

                conn.execute(
                    """
                    INSERT OR IGNORE INTO dose_logs (
                        medicine_id, scheduled_date, scheduled_time, status, action_time, note
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (med_id, day_str, hhmm, status, action_time, note),
                )

    today_str = today.isoformat()
    current_minutes = now.hour * 60 + now.minute
    for idx, (med_id, times) in enumerate(med_ids):
        for hhmm in times:
            h, m = map(int, hhmm.split(":"))
            slot_minutes = h * 60 + m
            if slot_minutes < current_minutes - 60 and idx in (0, 1, 4):
                action_dt = datetime.combine(today, datetime.min.time()).replace(
                    hour=h, minute=m
                ) + timedelta(minutes=7)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO dose_logs (
                        medicine_id, scheduled_date, scheduled_time, status, action_time, note
                    ) VALUES (?, ?, ?, 'Taken', ?, 'Taken on time')
                    """,
                    (med_id, today_str, hhmm, action_dt.strftime("%Y-%m-%d %H:%M:%S")),
                )

    caregivers = [
        (
            "Sarah Morgan",
            "Daughter",
            "sarah.morgan@example.com",
            _hash_access_code("CARE-2026"),
            _mask_code("CARE-2026"),
            "Full Alerts & Reports",
            1,
            1,
        ),
        (
            "Dr. Raj Mehta",
            "Primary Physician",
            "dr.mehta@clinic.example",
            _hash_access_code("DOC-2026"),
            _mask_code("DOC-2026"),
            "View Status",
            1,
            0,
        ),
    ]
    conn.executemany(
        """
        INSERT INTO caregivers (
            name, relationship, contact, access_code_hash, code_hint,
            permission_level, is_enabled, notify_missed
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        caregivers,
    )


def reset_demo_data() -> None:
    """Clear all tables and reseed fresh demo data."""
    with get_connection() as conn:
        conn.execute("DELETE FROM dose_logs")
        conn.execute("DELETE FROM medicines")
        conn.execute("DELETE FROM caregivers")
        conn.execute("DELETE FROM app_settings")
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT INTO app_settings (key, value) VALUES (?, ?)",
                (key, value),
            )
        _seed_demo_data(conn)


def get_all_settings() -> dict[str, str]:
    """Return all app settings merged with defaults."""
    settings = dict(DEFAULT_SETTINGS)
    with get_connection() as conn:
        rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
        for row in rows:
            settings[row["key"]] = row["value"]
    return settings


def get_setting(key: str, default: str = "") -> str:
    """Return a single app setting value."""
    with get_connection() as conn:
        row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        if row:
            return str(row["value"])
    return DEFAULT_SETTINGS.get(key, default)


def set_setting(key: str, value: Any) -> None:
    """Persist a single app setting."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO app_settings (key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, str(value)),
        )


def add_medicine(
    name: str,
    dosage: str,
    reminder_times: list[str],
    start_date: date,
    end_date: date,
    form: str = "Tablet",
    category: str = "General",
    instructions: str = "After food",
    share_with_caregiver: bool = True,
    notes: str = "",
) -> int:
    """Insert a new medicine record and return its ID."""
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO medicines (
                name, dosage, form, category, reminder_times, instructions,
                start_date, end_date, share_with_caregiver, is_active, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                name.strip(),
                dosage.strip(),
                form,
                category,
                serialize_times(reminder_times),
                instructions,
                start_date.isoformat(),
                end_date.isoformat(),
                1 if share_with_caregiver else 0,
                notes.strip(),
            ),
        )
        return int(cur.lastrowid)


def get_medicines(
    active_only: bool = False,
    include_private: bool = True,
) -> list[dict[str, Any]]:
    """Fetch medicine records with parsed reminder times."""
    clauses: list[str] = []
    if active_only:
        clauses.append("is_active = 1")
    if not include_private:
        clauses.append("share_with_caregiver = 1")

    sql = "SELECT * FROM medicines"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY is_active DESC, name COLLATE NOCASE ASC"

    with get_connection() as conn:
        rows = conn.execute(sql).fetchall()

    result: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["times_list"] = parse_times(item.get("reminder_times"))
        result.append(item)
    return result


def get_medicine(medicine_id: int) -> dict[str, Any] | None:
    """Fetch a single medicine by ID."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM medicines WHERE id = ?", (medicine_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    item["times_list"] = parse_times(item.get("reminder_times"))
    return item


def update_medicine(
    medicine_id: int,
    name: str,
    dosage: str,
    reminder_times: list[str],
    start_date: date,
    end_date: date,
    form: str,
    category: str,
    instructions: str,
    share_with_caregiver: bool,
    is_active: bool,
    notes: str,
) -> None:
    """Update an existing medicine record."""
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE medicines
            SET name = ?, dosage = ?, form = ?, category = ?, reminder_times = ?,
                instructions = ?, start_date = ?, end_date = ?,
                share_with_caregiver = ?, is_active = ?, notes = ?
            WHERE id = ?
            """,
            (
                name.strip(),
                dosage.strip(),
                form,
                category,
                serialize_times(reminder_times),
                instructions,
                start_date.isoformat(),
                end_date.isoformat(),
                1 if share_with_caregiver else 0,
                1 if is_active else 0,
                notes.strip(),
                medicine_id,
            ),
        )


def set_medicine_active(medicine_id: int, is_active: bool) -> None:
    """Pause or resume a medicine schedule."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE medicines SET is_active = ? WHERE id = ?",
            (1 if is_active else 0, medicine_id),
        )


def delete_medicine(medicine_id: int) -> None:
    """Delete a medicine and cascade-delete its dose logs."""
    with get_connection() as conn:
        conn.execute("DELETE FROM medicines WHERE id = ?", (medicine_id,))


def log_dose(
    medicine_id: int,
    scheduled_date: date | str,
    scheduled_time: str,
    status: str,
    note: str = "",
    snooze_until: str | None = None,
) -> None:
    """Insert or update a dose log entry for a specific medicine/date/time slot."""
    date_str = scheduled_date.isoformat() if isinstance(scheduled_date, date) else str(scheduled_date)
    hhmm = scheduled_time.strip()[:5]
    action_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO dose_logs (
                medicine_id, scheduled_date, scheduled_time, status,
                action_time, snooze_until, note
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(medicine_id, scheduled_date, scheduled_time)
            DO UPDATE SET
                status = excluded.status,
                action_time = excluded.action_time,
                snooze_until = excluded.snooze_until,
                note = excluded.note
            """,
            (medicine_id, date_str, hhmm, status, action_time, snooze_until, note.strip()),
        )


def delete_dose_log(log_id: int) -> None:
    """Remove a specific dose log entry."""
    with get_connection() as conn:
        conn.execute("DELETE FROM dose_logs WHERE id = ?", (log_id,))


def get_logs_for_range(
    start_date: date,
    end_date: date,
    include_private: bool = True,
) -> list[dict[str, Any]]:
    """Fetch dose logs joined with medicine metadata for a date range."""
    sql = """
        SELECT
            dl.id AS log_id,
            dl.medicine_id,
            dl.scheduled_date,
            dl.scheduled_time,
            dl.status,
            dl.action_time,
            dl.snooze_until,
            dl.note,
            m.name,
            m.dosage,
            m.form,
            m.category,
            m.instructions,
            m.share_with_caregiver
        FROM dose_logs dl
        JOIN medicines m ON m.id = dl.medicine_id
        WHERE dl.scheduled_date BETWEEN ? AND ?
    """
    params: list[Any] = [start_date.isoformat(), end_date.isoformat()]
    if not include_private:
        sql += " AND m.share_with_caregiver = 1"
    sql += " ORDER BY dl.scheduled_date DESC, dl.scheduled_time DESC"

    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def get_logs_df(
    start_date: date,
    end_date: date,
    include_private: bool = True,
) -> pd.DataFrame:
    """Return dose logs joined with medicine info as a DataFrame."""
    rows = get_logs_for_range(start_date, end_date, include_private=include_private)
    if not rows:
        return pd.DataFrame(
            columns=[
                "log_id",
                "medicine_id",
                "scheduled_date",
                "scheduled_time",
                "status",
                "action_time",
                "snooze_until",
                "note",
                "name",
                "dosage",
                "form",
                "category",
                "instructions",
                "share_with_caregiver",
            ]
        )
    return pd.DataFrame(rows)


def add_caregiver(
    name: str,
    relationship: str,
    contact: str,
    permission_level: str,
    notify_missed: bool = True,
    custom_code: str | None = None,
) -> tuple[int, str]:
    """Create a caregiver record and return (id, plaintext_access_code_once)."""
    raw_code = (custom_code.strip().upper() if custom_code else generate_access_code())
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO caregivers (
                name, relationship, contact, access_code_hash, code_hint,
                permission_level, is_enabled, notify_missed
            ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                name.strip(),
                relationship.strip(),
                contact.strip(),
                _hash_access_code(raw_code),
                _mask_code(raw_code),
                permission_level,
                1 if notify_missed else 0,
            ),
        )
        return int(cur.lastrowid), raw_code


def get_caregivers() -> list[dict[str, Any]]:
    """Return all caregiver records without exposing code hashes."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, name, relationship, contact, code_hint,
                   permission_level, is_enabled, notify_missed, created_at
            FROM caregivers
            ORDER BY is_enabled DESC, name COLLATE NOCASE ASC
            """
        ).fetchall()
    return [dict(row) for row in rows]


def verify_caregiver_access(code: str) -> dict[str, Any] | None:
    """Validate an access code and return the active caregiver profile if valid."""
    if not code or not code.strip():
        return None
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, name, relationship, contact, access_code_hash,
                   code_hint, permission_level, is_enabled, notify_missed
            FROM caregivers
            WHERE is_enabled = 1
            """
        ).fetchall()
    for row in rows:
        if _verify_access_code(code, row["access_code_hash"]):
            profile = dict(row)
            profile.pop("access_code_hash", None)
            return profile
    return None


def update_caregiver_permission(
    caregiver_id: int,
    permission_level: str,
    notify_missed: bool,
) -> None:
    """Update a caregiver's permission tier and missed-dose alert setting."""
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE caregivers
            SET permission_level = ?, notify_missed = ?
            WHERE id = ?
            """,
            (permission_level, 1 if notify_missed else 0, caregiver_id),
        )


def set_caregiver_enabled(caregiver_id: int, is_enabled: bool) -> None:
    """Enable or revoke a caregiver's access."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE caregivers SET is_enabled = ? WHERE id = ?",
            (1 if is_enabled else 0, caregiver_id),
        )


def delete_caregiver(caregiver_id: int) -> None:
    """Delete a caregiver record."""
    with get_connection() as conn:
        conn.execute("DELETE FROM caregivers WHERE id = ?", (caregiver_id,))