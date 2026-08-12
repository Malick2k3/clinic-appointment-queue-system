from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

from .security import PREFIX, hash_password


SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('Administrator', 'Receptionist', 'Doctor', 'Manager')),
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS doctors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    department_id INTEGER NOT NULL REFERENCES departments(id),
    full_name TEXT NOT NULL,
    license_number TEXT UNIQUE,
    user_id INTEGER REFERENCES users(id),
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS doctor_schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    schedule_date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    CHECK (end_time > start_time)
);

CREATE TABLE IF NOT EXISTS patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_number TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    phone_number TEXT,
    date_of_birth TEXT,
    address TEXT,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS appointments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    scheduled_start TEXT NOT NULL,
    scheduled_end TEXT NOT NULL,
    reason_for_visit TEXT,
    status TEXT NOT NULL CHECK (status IN ('Scheduled', 'CheckedIn', 'Waiting', 'InConsultation', 'Completed', 'Cancelled', 'NoShow')),
    created_at TEXT NOT NULL,
    checked_in_at TEXT,
    started_at TEXT,
    completed_at TEXT,
    cancelled_at TEXT,
    cancellation_reason TEXT,
    CHECK (scheduled_end > scheduled_start)
);

CREATE TABLE IF NOT EXISTS queue_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    appointment_id INTEGER NOT NULL UNIQUE REFERENCES appointments(id),
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    checked_in_at TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('Waiting', 'InConsultation', 'Completed', 'Cancelled')),
    started_at TEXT,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS consultations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    appointment_id INTEGER NOT NULL UNIQUE REFERENCES appointments(id),
    doctor_id INTEGER NOT NULL REFERENCES doctors(id),
    started_at TEXT NOT NULL,
    completed_at TEXT,
    notes TEXT,
    outcome TEXT CHECK (outcome IS NULL OR outcome IN ('Completed', 'FollowUpNeeded', 'Referred'))
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_user_id INTEGER,
    actor_role TEXT,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id INTEGER,
    summary TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_appointments_doctor_time ON appointments(doctor_id, scheduled_start, scheduled_end, status);
CREATE INDEX IF NOT EXISTS idx_queue_doctor_status ON queue_entries(doctor_id, status, checked_in_at);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: str | Path, include_initial_records: bool = True) -> None:
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as conn:
        conn.executescript(SCHEMA)
        initialize_base_records(conn)
        migrate_plaintext_passwords(conn)
        if include_initial_records:
            initialize_initial_records(conn)


def initialize_base_records(conn: sqlite3.Connection) -> None:
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        return
    users = [
        ("admin", "admin", "Aminata Admin", "Administrator"),
        ("reception", "reception", "Rama Reception", "Receptionist"),
        ("doctor", "doctor", "Dr. Diop", "Doctor"),
        ("manager", "manager", "Moussa Manager", "Manager"),
    ]
    for username, password, full_name, role in users:
        conn.execute(
            "INSERT INTO users(username, password_hash, full_name, role) VALUES (?, ?, ?, ?)",
            (username, hash_password(password), full_name, role),
        )
    conn.execute("INSERT INTO departments(name, description) VALUES (?, ?)", ("General Medicine", "General patient consultations"))
    doctor_user_id = conn.execute("SELECT id FROM users WHERE username='doctor'").fetchone()["id"]
    dept_id = conn.execute("SELECT id FROM departments WHERE name='General Medicine'").fetchone()["id"]
    conn.execute(
        "INSERT INTO doctors(department_id, full_name, license_number, user_id) VALUES (?, ?, ?, ?)",
        (dept_id, "Dr. Diop", "DOC-001", doctor_user_id),
    )
    doctor_id = conn.execute("SELECT id FROM doctors WHERE license_number='DOC-001'").fetchone()["id"]
    conn.execute(
        "INSERT INTO doctor_schedules(doctor_id, schedule_date, start_time, end_time) VALUES (?, ?, ?, ?)",
        (doctor_id, "2026-06-18", "09:00", "16:00"),
    )
    conn.execute(
        "INSERT INTO patients(patient_number, full_name, phone_number, date_of_birth, address) VALUES (?, ?, ?, ?, ?)",
        ("P-0001", "Mame Fall", "770000001", "2000-01-15", "Dakar"),
    )


def query_all(conn: sqlite3.Connection, sql: str, params: Iterable = ()) -> list[sqlite3.Row]:
    return list(conn.execute(sql, tuple(params)).fetchall())


def migrate_plaintext_passwords(conn: sqlite3.Connection) -> None:
    rows = conn.execute("SELECT id, password_hash FROM users").fetchall()
    for row in rows:
        current_value = row["password_hash"]
        if not current_value.startswith(f"{PREFIX}$"):
            conn.execute("UPDATE users SET password_hash=? WHERE id=?", (hash_password(current_value), row["id"]))


def initialize_initial_records(conn: sqlite3.Connection) -> None:
    marker = conn.execute(
        """
        SELECT 1 FROM appointments
        WHERE scheduled_start='2026-06-18 12:00:00'
          AND reason_for_visit='Chest discomfort review'
        LIMIT 1
        """
    ).fetchone()
    if marker:
        return

    admin = conn.execute("SELECT id FROM users WHERE username='admin'").fetchone()
    admin_id = admin["id"] if admin else None

    departments = [
        ("Pediatrics", "Child and adolescent consultations"),
        ("Cardiology", "Heart and blood pressure follow-up"),
    ]
    for name, description in departments:
        conn.execute(
            "INSERT OR IGNORE INTO departments(name, description) VALUES (?, ?)",
            (name, description),
        )

    general_id = conn.execute("SELECT id FROM departments WHERE name='General Medicine'").fetchone()["id"]
    pediatrics_id = conn.execute("SELECT id FROM departments WHERE name='Pediatrics'").fetchone()["id"]
    cardiology_id = conn.execute("SELECT id FROM departments WHERE name='Cardiology'").fetchone()["id"]

    doctors = [
        (general_id, "Dr. Diop", "DOC-001"),
        (pediatrics_id, "Dr. Sow", "DOC-002"),
        (cardiology_id, "Dr. Ba", "DOC-003"),
    ]
    for department_id, full_name, license_number in doctors:
        conn.execute(
            """
            INSERT OR IGNORE INTO doctors(department_id, full_name, license_number)
            VALUES (?, ?, ?)
            """,
            (department_id, full_name, license_number),
        )

    doctor_ids = {
        row["license_number"]: row["id"]
        for row in conn.execute("SELECT id, license_number FROM doctors").fetchall()
    }

    schedules = [
        (doctor_ids["DOC-001"], "2026-06-18", "09:00", "16:00"),
        (doctor_ids["DOC-002"], "2026-06-18", "08:30", "13:00"),
        (doctor_ids["DOC-003"], "2026-06-18", "10:00", "15:30"),
        (doctor_ids["DOC-001"], "2026-06-19", "09:00", "16:00"),
        (doctor_ids["DOC-002"], "2026-06-19", "08:30", "13:00"),
    ]
    for doctor_id, date, start, end in schedules:
        exists = conn.execute(
            """
            SELECT 1 FROM doctor_schedules
            WHERE doctor_id=? AND schedule_date=? AND start_time=? AND end_time=?
            LIMIT 1
            """,
            (doctor_id, date, start, end),
        ).fetchone()
        if not exists:
            conn.execute(
                """
                INSERT INTO doctor_schedules(doctor_id, schedule_date, start_time, end_time)
                VALUES (?, ?, ?, ?)
                """,
                (doctor_id, date, start, end),
            )

    patients = [
        ("P-0002", "Awa Ndiaye", "770000002", "1994-04-10", "Medina, Dakar"),
        ("P-0003", "Cheikh Sarr", "770000003", "1988-11-22", "Parcelles Assainies"),
        ("P-0004", "Fatou Gueye", "770000004", "2001-07-03", "Ouakam"),
        ("P-0005", "Ibrahima Kane", "770000005", "1979-02-18", "Pikine"),
        ("P-0006", "Mariama Ba", "770000006", "1968-09-27", "Almadies"),
        ("P-0007", "Moussa Diagne", "770000007", "2012-12-05", "Grand Yoff"),
        ("P-0008", "Khady Fall", "770000008", "1999-05-30", "Yoff"),
    ]
    for patient in patients:
        conn.execute(
            """
            INSERT OR IGNORE INTO patients(patient_number, full_name, phone_number, date_of_birth, address)
            VALUES (?, ?, ?, ?, ?)
            """,
            patient,
        )

    patient_ids = {
        row["patient_number"]: row["id"]
        for row in conn.execute("SELECT id, patient_number FROM patients").fetchall()
    }

    appointments = [
        ("P-0001", "DOC-001", "2026-06-18 09:00:00", "2026-06-18 09:30:00", "General consultation", "Completed", "2026-06-18 08:15:00", "2026-06-18 08:50:00", "2026-06-18 09:05:00", "2026-06-18 09:28:00", None, None),
        ("P-0002", "DOC-001", "2026-06-18 10:00:00", "2026-06-18 10:30:00", "Fever and headache", "Waiting", "2026-06-18 08:20:00", "2026-06-18 09:46:00", None, None, None, None),
        ("P-0003", "DOC-001", "2026-06-18 10:45:00", "2026-06-18 11:15:00", "Follow-up visit", "InConsultation", "2026-06-18 08:25:00", "2026-06-18 10:31:00", "2026-06-18 10:48:00", None, None, None),
        ("P-0004", "DOC-001", "2026-06-18 11:30:00", "2026-06-18 12:00:00", "Routine check-up", "Scheduled", "2026-06-18 08:30:00", None, None, None, None, None),
        ("P-0005", "DOC-002", "2026-06-18 09:00:00", "2026-06-18 09:30:00", "Child vaccination review", "Completed", "2026-06-18 08:35:00", "2026-06-18 08:55:00", "2026-06-18 09:02:00", "2026-06-18 09:22:00", None, None),
        ("P-0006", "DOC-003", "2026-06-18 10:30:00", "2026-06-18 11:00:00", "Blood pressure follow-up", "Cancelled", "2026-06-18 08:40:00", None, None, None, "2026-06-18 09:10:00", "Patient requested cancellation"),
        ("P-0007", "DOC-002", "2026-06-18 11:00:00", "2026-06-18 11:30:00", "Cough and sore throat", "NoShow", "2026-06-18 08:45:00", None, None, None, None, None),
        ("P-0008", "DOC-003", "2026-06-18 12:00:00", "2026-06-18 12:30:00", "Chest discomfort review", "Scheduled", "2026-06-18 08:50:00", None, None, None, None, None),
    ]

    appointment_ids: list[tuple[int, str]] = []
    for patient_number, license_number, start, end, reason, status, created_at, checked_in_at, started_at, completed_at, cancelled_at, cancellation_reason in appointments:
        exists = conn.execute(
            """
            SELECT id FROM appointments
            WHERE patient_id=? AND doctor_id=? AND scheduled_start=? AND scheduled_end=?
            """,
            (patient_ids[patient_number], doctor_ids[license_number], start, end),
        ).fetchone()
        if exists:
            appointment_ids.append((exists["id"], status))
            continue
        cur = conn.execute(
            """
            INSERT INTO appointments(
                patient_id, doctor_id, scheduled_start, scheduled_end, reason_for_visit, status,
                created_at, checked_in_at, started_at, completed_at, cancelled_at, cancellation_reason
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                patient_ids[patient_number],
                doctor_ids[license_number],
                start,
                end,
                reason,
                status,
                created_at,
                checked_in_at,
                started_at,
                completed_at,
                cancelled_at,
                cancellation_reason,
            ),
        )
        appointment_ids.append((cur.lastrowid, status))

    for appointment_id, status in appointment_ids:
        appointment = conn.execute("SELECT * FROM appointments WHERE id=?", (appointment_id,)).fetchone()
        if status in ("Waiting", "InConsultation", "Completed"):
            queue_exists = conn.execute("SELECT 1 FROM queue_entries WHERE appointment_id=?", (appointment_id,)).fetchone()
            if not queue_exists:
                conn.execute(
                    """
                    INSERT INTO queue_entries(appointment_id, doctor_id, checked_in_at, status, started_at, completed_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        appointment_id,
                        appointment["doctor_id"],
                        appointment["checked_in_at"] or appointment["scheduled_start"],
                        "Completed" if status == "Completed" else status,
                        appointment["started_at"],
                        appointment["completed_at"],
                    ),
                )
        if status in ("InConsultation", "Completed"):
            consultation_exists = conn.execute("SELECT 1 FROM consultations WHERE appointment_id=?", (appointment_id,)).fetchone()
            if not consultation_exists:
                conn.execute(
                    """
                    INSERT INTO consultations(appointment_id, doctor_id, started_at, completed_at, notes, outcome)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        appointment_id,
                        appointment["doctor_id"],
                        appointment["started_at"] or appointment["scheduled_start"],
                        appointment["completed_at"],
                        "Vitals reviewed and consultation recorded." if status == "Completed" else "Consultation currently in progress.",
                        "Completed" if status == "Completed" else None,
                    ),
                )

    appointment_for = {}
    for patient_number in ("P-0001", "P-0002", "P-0003", "P-0006"):
        appointment_for[patient_number] = conn.execute(
            """
            SELECT id FROM appointments
            WHERE patient_id=?
            ORDER BY scheduled_start
            LIMIT 1
            """,
            (patient_ids[patient_number],),
        ).fetchone()["id"]
    queue_for = {
        patient_number: conn.execute(
            "SELECT id FROM queue_entries WHERE appointment_id=?",
            (appointment_id,),
        ).fetchone()["id"]
        for patient_number, appointment_id in appointment_for.items()
        if patient_number in ("P-0001", "P-0002", "P-0003")
    }

    audit_rows = [
        ("CREATE_APPOINTMENT", "Appointment", appointment_for["P-0001"], "Created appointment schedule for Mame Fall", "2026-06-18 08:15:00"),
        ("CHECK_IN_PATIENT", "Appointment", appointment_for["P-0002"], "Checked in Awa Ndiaye and created queue entry", "2026-06-18 09:46:00"),
        ("START_CONSULTATION", "QueueEntry", queue_for["P-0003"], "Started consultation for Cheikh Sarr", "2026-06-18 10:48:00"),
        ("COMPLETE_CONSULTATION", "QueueEntry", queue_for["P-0001"], "Completed consultation for Mame Fall", "2026-06-18 09:28:00"),
        ("CANCEL_APPOINTMENT", "Appointment", appointment_for["P-0006"], "Cancelled Mariama Ba appointment at patient request", "2026-06-18 09:10:00"),
        ("GENERATE_REPORT", "Report", None, "Daily report reviewed for 2026-06-18", "2026-06-18 16:20:00"),
    ]
    for action, entity_type, entity_id, summary, created_at in audit_rows:
        conn.execute(
            """
            INSERT INTO audit_logs(actor_user_id, actor_role, action, entity_type, entity_id, summary, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (admin_id, "Administrator", action, entity_type, entity_id, summary, created_at),
        )
