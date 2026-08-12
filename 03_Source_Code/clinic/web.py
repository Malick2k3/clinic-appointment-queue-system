from __future__ import annotations

import os
import secrets
import tempfile
from pathlib import Path

from flask import Flask, flash, g, redirect, render_template, request, session, url_for

from .auth import current_user, login_required, role_required
from .db import connect, init_db
from .repositories import (
    AppointmentRepository,
    AuditLogRepository,
    DepartmentRepository,
    DoctorRepository,
    PatientRepository,
    QueueRepository,
    ScheduleRepository,
    UserRepository,
)
from .services import AppointmentService, ConsultationService, ReportService, ValidationError


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    base_dir = Path(__file__).resolve().parents[1]
    default_database = Path(tempfile.gettempdir()) / "clinic_prototype.sqlite3" if os.environ.get("VERCEL") else base_dir / "instance" / "clinic.sqlite3"
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE=Path(os.environ.get("CLINIC_DATABASE", default_database)),
    )
    if test_config:
        app.config.update(test_config)
    init_db(app.config["DATABASE"], include_initial_records=not app.config.get("TESTING", False))

    @app.before_request
    def open_db():
        g.db = connect(app.config["DATABASE"])

    @app.teardown_request
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.context_processor
    def inject_user():
        return {"current_user": current_user()}

    @app.route("/")
    def index():
        if not current_user():
            return redirect(url_for("login"))
        return redirect(url_for("dashboard"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user() and request.method == "GET":
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            user = UserRepository(g.db).authenticate(request.form["username"], request.form["password"])
            if user:
                session.clear()
                session.update(
                    user_id=user["id"],
                    username=user["username"],
                    full_name=user["full_name"],
                    role=user["role"],
                )
                return redirect(url_for("dashboard"))
            flash("That username or password is not correct.", "error")
        return render_template("login.html")

    @app.route("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        return render_template("dashboard.html")

    @app.route("/patients", methods=["GET", "POST"])
    @role_required("Receptionist")
    def patients():
        repo = PatientRepository(g.db)
        if request.method == "POST":
            repo.create(
                request.form["full_name"],
                request.form.get("phone_number", ""),
                request.form.get("date_of_birth", ""),
                request.form.get("address", ""),
            )
            AuditLogRepository(g.db).record(current_user(), "REGISTER_PATIENT", "Patient", None, request.form["full_name"])
            g.db.commit()
            flash("Patient saved.", "success")
            return redirect(url_for("patients"))
        return render_template("patients.html", patients=repo.list_active(request.args.get("q", "")))

    @app.route("/setup", methods=["GET", "POST"])
    @role_required("Administrator")
    def setup():
        departments = DepartmentRepository(g.db)
        doctors = DoctorRepository(g.db)
        schedules = ScheduleRepository(g.db)
        action = request.form.get("action")
        if request.method == "POST" and action == "department":
            departments.create(request.form["name"], request.form.get("description", ""))
            AuditLogRepository(g.db).record(current_user(), "CREATE_DEPARTMENT", "Department", None, request.form["name"])
            g.db.commit()
            flash("Department added.", "success")
            return redirect(url_for("setup"))
        if request.method == "POST" and action == "doctor":
            doctors.create(int(request.form["department_id"]), request.form["full_name"], request.form.get("license_number", ""))
            AuditLogRepository(g.db).record(current_user(), "CREATE_DOCTOR", "Doctor", None, request.form["full_name"])
            g.db.commit()
            flash("Doctor added.", "success")
            return redirect(url_for("setup"))
        if request.method == "POST" and action == "schedule":
            schedules.create(int(request.form["doctor_id"]), request.form["schedule_date"], request.form["start_time"], request.form["end_time"])
            AuditLogRepository(g.db).record(current_user(), "CREATE_SCHEDULE", "DoctorSchedule", None, request.form["schedule_date"])
            g.db.commit()
            flash("Schedule added.", "success")
            return redirect(url_for("setup"))
        return render_template(
            "setup.html",
            departments=departments.list_active(),
            doctors=doctors.list_active(),
            schedules=schedules.list_with_doctors(),
        )

    @app.route("/appointments", methods=["GET", "POST"])
    @role_required("Receptionist")
    def appointments():
        service = AppointmentService(g.db)
        if request.method == "POST":
            try:
                service.book(
                    current_user(),
                    int(request.form["patient_id"]),
                    int(request.form["doctor_id"]),
                    request.form["date"],
                    request.form["start_time"],
                    request.form["end_time"],
                    request.form.get("reason_for_visit", ""),
                )
                flash("Appointment booked.", "success")
            except ValidationError as exc:
                flash(str(exc), "error")
            return redirect(url_for("appointments"))
        return render_template(
            "appointments.html",
            appointments=AppointmentRepository(g.db).list_all(),
            patients=PatientRepository(g.db).list_active(),
            doctors=DoctorRepository(g.db).list_active(),
        )

    @app.post("/appointments/<int:appointment_id>/check-in")
    @role_required("Receptionist")
    def check_in(appointment_id: int):
        try:
            AppointmentService(g.db).check_in(current_user(), appointment_id)
            flash("Patient checked in. They are now in the queue.", "success")
        except ValidationError as exc:
            flash(str(exc), "error")
        return redirect(url_for("appointments"))

    @app.post("/appointments/<int:appointment_id>/reschedule")
    @role_required("Receptionist")
    def reschedule_appointment(appointment_id: int):
        try:
            AppointmentService(g.db).reschedule(
                current_user(),
                appointment_id,
                int(request.form["doctor_id"]),
                request.form["date"],
                request.form["start_time"],
                request.form["end_time"],
            )
            flash("Appointment time updated.", "success")
        except ValidationError as exc:
            flash(str(exc), "error")
        return redirect(url_for("appointments"))

    @app.post("/appointments/<int:appointment_id>/cancel")
    @role_required("Receptionist")
    def cancel_appointment(appointment_id: int):
        try:
            AppointmentService(g.db).cancel(current_user(), appointment_id, request.form.get("reason", "Cancelled by clinic"))
            flash("Appointment cancelled.", "success")
        except ValidationError as exc:
            flash(str(exc), "error")
        return redirect(url_for("appointments"))

    @app.route("/queue")
    @login_required
    def queue():
        user = current_user()
        doctor = DoctorRepository(g.db).get_by_user(user["id"]) if user["role"] == "Doctor" else None
        entries = QueueRepository(g.db).list_waiting_for_doctor(doctor["id"]) if doctor else QueueRepository(g.db).list_all_active()
        return render_template("queue.html", entries=entries, doctor=doctor)

    @app.post("/queue/<int:queue_id>/start")
    @role_required("Doctor")
    def start_consultation(queue_id: int):
        doctor = DoctorRepository(g.db).get_by_user(current_user()["id"])
        try:
            ConsultationService(g.db).start(current_user(), queue_id, doctor["id"])
            flash("Consultation started.", "success")
        except ValidationError as exc:
            flash(str(exc), "error")
        return redirect(url_for("queue"))

    @app.post("/queue/<int:queue_id>/complete")
    @role_required("Doctor")
    def complete_consultation(queue_id: int):
        try:
            ConsultationService(g.db).complete(
                current_user(),
                queue_id,
                request.form.get("notes", ""),
                request.form.get("outcome", "Completed"),
            )
            flash("Consultation completed.", "success")
        except ValidationError as exc:
            flash(str(exc), "error")
        return redirect(url_for("queue"))

    @app.route("/reports")
    @role_required("Manager")
    def reports():
        report_date = request.args.get("date", "2026-06-18")
        return render_template("reports.html", report_date=report_date, counts=ReportService(g.db).daily_report(report_date))

    @app.route("/audit")
    @role_required("Administrator")
    def audit():
        return render_template("audit.html", logs=AuditLogRepository(g.db).list_recent())

    @app.route("/users")
    @role_required("Administrator")
    def users():
        return render_template("users.html", users=UserRepository(g.db).list_users())

    return app
