from __future__ import annotations

from datetime import datetime

from .repositories import (
    AppointmentRepository,
    AuditLogRepository,
    ConsultationRepository,
    DoctorRepository,
    PatientRepository,
    QueueRepository,
    ReportRepository,
    ScheduleRepository,
    now,
)


class ValidationError(Exception):
    pass


def combine(date: str, time_value: str) -> str:
    return datetime.fromisoformat(f"{date} {time_value}").replace(microsecond=0).isoformat(sep=" ")


class AppointmentService:
    def __init__(self, conn):
        self.conn = conn
        self.appointments = AppointmentRepository(conn)
        self.patients = PatientRepository(conn)
        self.doctors = DoctorRepository(conn)
        self.schedules = ScheduleRepository(conn)
        self.queue = QueueRepository(conn)
        self.audit = AuditLogRepository(conn)

    def book(self, actor: dict, patient_id: int, doctor_id: int, date: str, start_time: str, end_time: str, reason: str):
        start = combine(date, start_time)
        end = combine(date, end_time)
        self._validate_booking(patient_id, doctor_id, date, start_time, end_time, start, end)
        appointment_id = self.appointments.create(patient_id, doctor_id, start, end, reason)
        self.audit.record(actor, "CREATE_APPOINTMENT", "Appointment", appointment_id, f"Booked appointment {appointment_id}")
        self.conn.commit()
        return appointment_id

    def reschedule(self, actor: dict, appointment_id: int, doctor_id: int, date: str, start_time: str, end_time: str):
        appointment = self._require_appointment(appointment_id)
        if appointment["status"] != "Scheduled":
            raise ValidationError("This appointment can only be moved before the patient checks in.")
        start = combine(date, start_time)
        end = combine(date, end_time)
        self._validate_booking(appointment["patient_id"], doctor_id, date, start_time, end_time, start, end, appointment_id)
        self.appointments.update_slot(appointment_id, doctor_id, start, end)
        self.audit.record(actor, "RESCHEDULE_APPOINTMENT", "Appointment", appointment_id, f"Rescheduled appointment {appointment_id}")
        self.conn.commit()

    def cancel(self, actor: dict, appointment_id: int, reason: str):
        appointment = self._require_appointment(appointment_id)
        if appointment["status"] in ("Completed", "Cancelled", "NoShow"):
            raise ValidationError("This appointment is already closed.")
        if appointment["status"] == "InConsultation":
            raise ValidationError("The visit has already started with the doctor, so reception cannot cancel it now.")
        if not reason.strip():
            raise ValidationError("Please enter a reason for cancelling.")
        self.appointments.update_status(appointment_id, "Cancelled", cancelled_at=now(), cancellation_reason=reason)
        queue = self.queue.get_by_appointment(appointment_id)
        if queue:
            QueueRepository(self.conn).update_status(queue["id"], "Cancelled")
        self.audit.record(actor, "CANCEL_APPOINTMENT", "Appointment", appointment_id, reason)
        self.conn.commit()

    def check_in(self, actor: dict, appointment_id: int):
        appointment = self._require_appointment(appointment_id)
        if appointment["status"] != "Scheduled":
            raise ValidationError("Only a scheduled appointment can be checked in.")
        self.appointments.update_status(appointment_id, "CheckedIn", checked_in_at=now())
        queue_id = self.queue.create(appointment_id, appointment["doctor_id"])
        self.appointments.update_status(appointment_id, "Waiting")
        self.audit.record(actor, "CHECK_IN_PATIENT", "Appointment", appointment_id, f"Created queue entry {queue_id}")
        self.conn.commit()
        return queue_id

    def _validate_booking(self, patient_id, doctor_id, date, start_time, end_time, start, end, excluding_id=None):
        if end <= start:
            raise ValidationError("The end time must be after the start time.")
        if not self.patients.get_active(patient_id):
            raise ValidationError("Please choose an active patient.")
        if not self.doctors.get_active(doctor_id):
            raise ValidationError("Please choose an active doctor.")
        if not self.schedules.covers(doctor_id, date, start_time, end_time):
            raise ValidationError("The doctor is not scheduled for that time.")
        if self.appointments.has_overlap(doctor_id, start, end, excluding_id):
            raise ValidationError("This doctor already has an appointment during that time.")

    def _require_appointment(self, appointment_id):
        appointment = self.appointments.get(appointment_id)
        if not appointment:
            raise ValidationError("Appointment not found.")
        return appointment


class ConsultationService:
    def __init__(self, conn):
        self.conn = conn
        self.queue = QueueRepository(conn)
        self.appointments = AppointmentRepository(conn)
        self.consultations = ConsultationRepository(conn)
        self.audit = AuditLogRepository(conn)

    def start(self, actor: dict, queue_id: int, doctor_id: int):
        entry = self._require_queue(queue_id)
        if entry["doctor_id"] != doctor_id:
            raise ValidationError("This patient is assigned to another doctor.")
        if entry["status"] != "Waiting":
            raise ValidationError("Only waiting patients can start a consultation.")
        self.queue.update_status(queue_id, "InConsultation", started_at=now())
        self.appointments.update_status(entry["appointment_id"], "InConsultation", started_at=now())
        self.consultations.create_started(entry["appointment_id"], doctor_id)
        self.audit.record(actor, "START_CONSULTATION", "QueueEntry", queue_id, "Consultation started")
        self.conn.commit()

    def complete(self, actor: dict, queue_id: int, notes: str, outcome: str):
        entry = self._require_queue(queue_id)
        if entry["status"] != "InConsultation":
            raise ValidationError("You can only complete a consultation that has already started.")
        self.consultations.complete(entry["appointment_id"], notes, outcome)
        self.queue.update_status(queue_id, "Completed", completed_at=now())
        self.appointments.update_status(entry["appointment_id"], "Completed", completed_at=now())
        self.audit.record(actor, "COMPLETE_CONSULTATION", "QueueEntry", queue_id, outcome)
        self.conn.commit()

    def _require_queue(self, queue_id):
        entry = self.queue.get(queue_id)
        if not entry:
            raise ValidationError("Queue entry not found.")
        return entry


class ReportService:
    def __init__(self, conn):
        self.reports = ReportRepository(conn)

    def daily_report(self, report_date: str):
        rows = self.reports.daily_counts(report_date)
        counts = {status: 0 for status in ["Scheduled", "CheckedIn", "Waiting", "InConsultation", "Completed", "Cancelled", "NoShow"]}
        for row in rows:
            counts[row["status"]] = row["total"]
        counts["Total"] = sum(counts.values())
        return counts
