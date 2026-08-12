from __future__ import annotations

import sqlite3
from datetime import datetime

from .security import verify_password


def now() -> str:
    return datetime.now().replace(microsecond=0).isoformat(sep=" ")


class UserRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def authenticate(self, username: str, password: str):
        normalized_username = username.strip().lower()
        username_aliases = {
            "administrator": "admin",
            "receptionist": "reception",
        }
        lookup_username = username_aliases.get(normalized_username, normalized_username)
        user = self.conn.execute(
            "SELECT * FROM users WHERE username=? AND active=1",
            (lookup_username,),
        ).fetchone()
        if user and verify_password(password, user["password_hash"]):
            return user
        return None

    def list_users(self):
        return self.conn.execute("SELECT * FROM users ORDER BY role, full_name").fetchall()


class DepartmentRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def list_active(self):
        return self.conn.execute("SELECT * FROM departments WHERE active=1 ORDER BY name").fetchall()

    def create(self, name: str, description: str):
        cur = self.conn.execute(
            "INSERT INTO departments(name, description) VALUES (?, ?)",
            (name, description),
        )
        return cur.lastrowid


class DoctorRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def list_active(self):
        return self.conn.execute(
            """
            SELECT doctors.*, departments.name AS department_name
            FROM doctors
            JOIN departments ON departments.id = doctors.department_id
            WHERE doctors.active=1
            ORDER BY doctors.full_name
            """
        ).fetchall()

    def get_active(self, doctor_id: int):
        return self.conn.execute("SELECT * FROM doctors WHERE id=? AND active=1", (doctor_id,)).fetchone()

    def get_by_user(self, user_id: int):
        return self.conn.execute("SELECT * FROM doctors WHERE user_id=? AND active=1", (user_id,)).fetchone()

    def create(self, department_id: int, full_name: str, license_number: str):
        cur = self.conn.execute(
            "INSERT INTO doctors(department_id, full_name, license_number) VALUES (?, ?, ?)",
            (department_id, full_name, license_number),
        )
        return cur.lastrowid


class ScheduleRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def list_with_doctors(self):
        return self.conn.execute(
            """
            SELECT doctor_schedules.*, doctors.full_name AS doctor_name
            FROM doctor_schedules
            JOIN doctors ON doctors.id = doctor_schedules.doctor_id
            WHERE doctor_schedules.active=1
            ORDER BY schedule_date, start_time
            """
        ).fetchall()

    def create(self, doctor_id: int, schedule_date: str, start_time: str, end_time: str):
        cur = self.conn.execute(
            "INSERT INTO doctor_schedules(doctor_id, schedule_date, start_time, end_time) VALUES (?, ?, ?, ?)",
            (doctor_id, schedule_date, start_time, end_time),
        )
        return cur.lastrowid

    def covers(self, doctor_id: int, date: str, start_time: str, end_time: str) -> bool:
        row = self.conn.execute(
            """
            SELECT 1 FROM doctor_schedules
            WHERE doctor_id=? AND schedule_date=? AND active=1
              AND start_time <= ? AND end_time >= ?
            LIMIT 1
            """,
            (doctor_id, date, start_time, end_time),
        ).fetchone()
        return row is not None


class PatientRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def list_active(self, search: str = ""):
        if search:
            pattern = f"%{search}%"
            return self.conn.execute(
                """
                SELECT * FROM patients
                WHERE active=1 AND (full_name LIKE ? OR phone_number LIKE ? OR patient_number LIKE ?)
                ORDER BY full_name
                """,
                (pattern, pattern, pattern),
            ).fetchall()
        return self.conn.execute("SELECT * FROM patients WHERE active=1 ORDER BY full_name").fetchall()

    def get_active(self, patient_id: int):
        return self.conn.execute("SELECT * FROM patients WHERE id=? AND active=1", (patient_id,)).fetchone()

    def create(self, full_name: str, phone_number: str, date_of_birth: str, address: str):
        next_id = self.conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM patients").fetchone()[0]
        patient_number = f"P-{next_id:04d}"
        cur = self.conn.execute(
            """
            INSERT INTO patients(patient_number, full_name, phone_number, date_of_birth, address)
            VALUES (?, ?, ?, ?, ?)
            """,
            (patient_number, full_name, phone_number, date_of_birth, address),
        )
        return cur.lastrowid


class AppointmentRepository:
    BLOCKING_STATUSES = ("Scheduled", "CheckedIn", "Waiting", "InConsultation")

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def list_all(self):
        return self.conn.execute(
            """
            SELECT appointments.*, patients.full_name AS patient_name, doctors.full_name AS doctor_name
            FROM appointments
            JOIN patients ON patients.id = appointments.patient_id
            JOIN doctors ON doctors.id = appointments.doctor_id
            ORDER BY scheduled_start DESC
            """
        ).fetchall()

    def get(self, appointment_id: int):
        return self.conn.execute("SELECT * FROM appointments WHERE id=?", (appointment_id,)).fetchone()

    def has_overlap(self, doctor_id: int, start: str, end: str, excluding_id: int | None = None) -> bool:
        params: list = [doctor_id, end, start, *self.BLOCKING_STATUSES]
        extra = ""
        if excluding_id:
            extra = "AND id <> ?"
            params.append(excluding_id)
        row = self.conn.execute(
            f"""
            SELECT 1 FROM appointments
            WHERE doctor_id=?
              AND scheduled_start < ?
              AND scheduled_end > ?
              AND status IN (?, ?, ?, ?)
              {extra}
            LIMIT 1
            """,
            params,
        ).fetchone()
        return row is not None

    def create(self, patient_id: int, doctor_id: int, start: str, end: str, reason: str):
        cur = self.conn.execute(
            """
            INSERT INTO appointments(patient_id, doctor_id, scheduled_start, scheduled_end, reason_for_visit, status, created_at)
            VALUES (?, ?, ?, ?, ?, 'Scheduled', ?)
            """,
            (patient_id, doctor_id, start, end, reason, now()),
        )
        return cur.lastrowid

    def update_slot(self, appointment_id: int, doctor_id: int, start: str, end: str):
        self.conn.execute(
            "UPDATE appointments SET doctor_id=?, scheduled_start=?, scheduled_end=? WHERE id=?",
            (doctor_id, start, end, appointment_id),
        )

    def update_status(self, appointment_id: int, status: str, **fields):
        assignments = ["status=?"]
        params: list = [status]
        for key, value in fields.items():
            assignments.append(f"{key}=?")
            params.append(value)
        params.append(appointment_id)
        self.conn.execute(f"UPDATE appointments SET {', '.join(assignments)} WHERE id=?", params)


class QueueRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def list_waiting_for_doctor(self, doctor_id: int):
        return self.conn.execute(
            """
            SELECT queue_entries.*, patients.full_name AS patient_name, appointments.reason_for_visit
            FROM queue_entries
            JOIN appointments ON appointments.id = queue_entries.appointment_id
            JOIN patients ON patients.id = appointments.patient_id
            WHERE queue_entries.doctor_id=? AND queue_entries.status IN ('Waiting', 'InConsultation')
            ORDER BY queue_entries.checked_in_at
            """,
            (doctor_id,),
        ).fetchall()

    def list_all_active(self):
        return self.conn.execute(
            """
            SELECT queue_entries.*, patients.full_name AS patient_name, doctors.full_name AS doctor_name
            FROM queue_entries
            JOIN appointments ON appointments.id = queue_entries.appointment_id
            JOIN patients ON patients.id = appointments.patient_id
            JOIN doctors ON doctors.id = queue_entries.doctor_id
            WHERE queue_entries.status IN ('Waiting', 'InConsultation')
            ORDER BY queue_entries.checked_in_at
            """
        ).fetchall()

    def get(self, queue_id: int):
        return self.conn.execute("SELECT * FROM queue_entries WHERE id=?", (queue_id,)).fetchone()

    def get_by_appointment(self, appointment_id: int):
        return self.conn.execute("SELECT * FROM queue_entries WHERE appointment_id=?", (appointment_id,)).fetchone()

    def create(self, appointment_id: int, doctor_id: int):
        cur = self.conn.execute(
            "INSERT INTO queue_entries(appointment_id, doctor_id, checked_in_at, status) VALUES (?, ?, ?, 'Waiting')",
            (appointment_id, doctor_id, now()),
        )
        return cur.lastrowid

    def update_status(self, queue_id: int, status: str, **fields):
        assignments = ["status=?"]
        params: list = [status]
        for key, value in fields.items():
            assignments.append(f"{key}=?")
            params.append(value)
        params.append(queue_id)
        self.conn.execute(f"UPDATE queue_entries SET {', '.join(assignments)} WHERE id=?", params)


class ConsultationRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def create_started(self, appointment_id: int, doctor_id: int):
        cur = self.conn.execute(
            "INSERT INTO consultations(appointment_id, doctor_id, started_at) VALUES (?, ?, ?)",
            (appointment_id, doctor_id, now()),
        )
        return cur.lastrowid

    def complete(self, appointment_id: int, notes: str, outcome: str):
        self.conn.execute(
            "UPDATE consultations SET completed_at=?, notes=?, outcome=? WHERE appointment_id=?",
            (now(), notes, outcome, appointment_id),
        )


class AuditLogRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def record(self, actor: dict | None, action: str, entity_type: str, entity_id: int | None, summary: str):
        self.conn.execute(
            """
            INSERT INTO audit_logs(actor_user_id, actor_role, action, entity_type, entity_id, summary, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                actor["id"] if actor else None,
                actor["role"] if actor else None,
                action,
                entity_type,
                entity_id,
                summary,
                now(),
            ),
        )

    def list_recent(self):
        return self.conn.execute("SELECT * FROM audit_logs ORDER BY created_at DESC, id DESC LIMIT 100").fetchall()


class ReportRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def daily_counts(self, date_prefix: str):
        return self.conn.execute(
            """
            SELECT status, COUNT(*) AS total
            FROM appointments
            WHERE scheduled_start LIKE ?
            GROUP BY status
            """,
            (f"{date_prefix}%",),
        ).fetchall()
