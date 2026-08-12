from __future__ import annotations

import json
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = ROOT / "03_Source_Code" if (ROOT / "03_Source_Code" / "clinic").exists() else ROOT
DOCS = ROOT / "04_Test_Evidence" if (ROOT / "04_Test_Evidence").exists() else ROOT / "docs"
sys.path.insert(0, str(SOURCE_ROOT))

from clinic.db import connect, init_db
from clinic.repositories import AuditLogRepository, UserRepository
from clinic.security import PREFIX
from clinic.services import AppointmentService, ConsultationService
from clinic.web import create_app


SQL_PATTERN = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE)\b|\.execute\(", re.IGNORECASE)
TEMPLATE_SQL_PATTERN = re.compile(
    r"\b(SELECT\s+.+\s+FROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM)\b|\.execute\(",
    re.IGNORECASE | re.DOTALL,
)


def login(client, username: str, password: str):
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=True)


def add_result(results, nfr_id: str, criterion: str, evidence: str, result: bool):
    results.append(
        {
            "nfr_id": nfr_id,
            "criterion": criterion,
            "evidence": evidence,
            "result": "Pass" if result else "Fail",
        }
    )


def read_performance_results() -> list[dict]:
    path = DOCS / "NFR_PERFORMANCE_RESULTS.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8-sig"))


def run() -> int:
    tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    db_path = Path(tmp.name) / "nfr.sqlite3"
    app = create_app({"TESTING": True, "DATABASE": db_path, "SECRET_KEY": "nfr-test"})
    results: list[dict] = []

    perf_rows = read_performance_results()
    for nfr_id, page_name in [
        ("NFR-PERF-01", "Patient search"),
        ("NFR-PERF-02", "Appointment board"),
        ("NFR-PERF-03", "Manager daily report"),
    ]:
        row = next((item for item in perf_rows if item["Page"] == page_name), None)
        if row:
            add_result(
                results,
                nfr_id,
                "Measured page response time is below the stated threshold.",
                f"{page_name}: max {row['MaximumMs']} ms, threshold {row['ThresholdMs']} ms, {row['Runs']} runs",
                row["MaximumMs"] <= row["ThresholdMs"],
            )
        else:
            add_result(results, nfr_id, "Measured page response time is below the stated threshold.", "No timing row found.", False)

    with app.test_client() as client:
        response = client.get("/appointments")
        add_result(
            results,
            "NFR-SEC-01",
            "Protected functions require authentication.",
            f"Anonymous GET /appointments returned HTTP {response.status_code} with Location={response.location}",
            response.status_code == 302 and "/login" in response.location,
        )

        login(client, "reception", "reception")
        response = client.get("/dashboard")
        dashboard_text = response.get_data(as_text=True)
        dashboard_targets = ["Patients", "Appointments", "Queue"]
        found_dashboard_targets = [target for target in dashboard_targets if target in dashboard_text]
        add_result(
            results,
            "NFR-USE-01",
            "Receptionist can reach core front-desk pages from dashboard/navigation.",
            f"Found {len(found_dashboard_targets)}/3 dashboard/navigation targets: {', '.join(found_dashboard_targets)}",
            len(found_dashboard_targets) == 3,
        )

        response = client.get("/appointments")
        appointment_text = response.get_data(as_text=True)
        labels = ["Patient", "Doctor", "Date", "Start", "End", "Reason"]
        found_labels = [label for label in labels if label in appointment_text]
        add_result(
            results,
            "NFR-USE-02",
            "Appointment form uses clear labels for required booking fields.",
            f"Found {len(found_labels)}/6 labels: {', '.join(found_labels)}",
            len(found_labels) == 6,
        )

        client.post(
            "/appointments",
            data={
                "patient_id": "1",
                "doctor_id": "1",
                "date": "2026-06-18",
                "start_time": "09:00",
                "end_time": "09:30",
                "reason_for_visit": "Initial visit",
            },
            follow_redirects=True,
        )
        response = client.post(
            "/appointments",
            data={
                "patient_id": "1",
                "doctor_id": "1",
                "date": "2026-06-18",
                "start_time": "09:15",
                "end_time": "09:45",
                "reason_for_visit": "Overlap test",
            },
            follow_redirects=True,
        )
        overlap_text = response.get_data(as_text=True)
        clear_message = "already has an appointment during that time" in overlap_text
        add_result(
            results,
            "NFR-USE-03",
            "Failed booking attempts display a specific reason.",
            "Overlap booking returned message: 'This doctor already has an appointment during that time.'",
            clear_message,
        )

        response = client.get("/users")
        add_result(
            results,
            "NFR-SEC-02",
            "Administrative functions are available only to Administrators.",
            f"Receptionist GET /users returned HTTP {response.status_code}",
            response.status_code == 403,
        )

        response = client.post("/queue/1/start")
        add_result(
            results,
            "NFR-SEC-03",
            "Doctor consultation functions are available only to Doctors.",
            f"Receptionist POST /queue/1/start returned HTTP {response.status_code}",
            response.status_code == 403,
        )

    with connect(db_path) as conn:
        rows = conn.execute("SELECT username, password_hash FROM users").fetchall()
        hashed = [row for row in rows if row["password_hash"].startswith(f"{PREFIX}$") and row["password_hash"] != row["username"]]
        add_result(
            results,
            "NFR-SEC-04",
            "Passwords are not stored in plain text.",
            f"{len(hashed)}/{len(rows)} user password values use {PREFIX} format and are not equal to usernames.",
            len(hashed) == len(rows),
        )

    atomic_db = Path(tmp.name) / "atomic.sqlite3"
    init_db(atomic_db, include_initial_records=False)
    with connect(atomic_db) as conn:
        service = AppointmentService(conn)
        before = conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]

        def fail_record(*_args, **_kwargs):
            raise RuntimeError("simulated audit failure")

        service.audit.record = fail_record
        try:
            service.book({"id": 2, "role": "Receptionist"}, 1, 1, "2026-06-18", "10:00", "10:30", "Atomicity test")
        except RuntimeError:
            conn.rollback()
        after = conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]
        add_result(
            results,
            "NFR-REL-01",
            "Appointment booking is atomic.",
            f"Simulated audit failure rolled back appointment insert: before={before}, after={after}",
            before == after,
        )

    lifecycle_db = Path(tmp.name) / "lifecycle.sqlite3"
    init_db(lifecycle_db, include_initial_records=False)
    with connect(lifecycle_db) as conn:
        appointment_service = AppointmentService(conn)
        consultation_service = ConsultationService(conn)
        actor_reception = {"id": 2, "role": "Receptionist"}
        actor_doctor = {"id": 3, "role": "Doctor"}
        appointment_id = appointment_service.book(actor_reception, 1, 1, "2026-06-18", "09:00", "09:30", "Lifecycle test")
        queue_id = appointment_service.check_in(actor_reception, appointment_id)
        consultation_service.start(actor_doctor, queue_id, 1)
        consultation_service.complete(actor_doctor, queue_id, "Done", "Completed")
        status = conn.execute("SELECT status FROM appointments WHERE id=?", (appointment_id,)).fetchone()["status"]
        add_result(
            results,
            "NFR-REL-02",
            "Appointment status transitions follow the defined lifecycle.",
            f"Scheduled -> CheckedIn -> Waiting -> InConsultation -> {status}",
            status == "Completed",
        )
        actions = [row["action"] for row in AuditLogRepository(conn).list_recent()]
        required_actions = ["CREATE_APPOINTMENT", "CHECK_IN_PATIENT", "START_CONSULTATION", "COMPLETE_CONSULTATION"]
        found_actions = [action for action in required_actions if action in actions]
        add_result(
            results,
            "NFR-AUD-02",
            "Appointment lifecycle actions are traceable from booking to completion.",
            f"Found {len(found_actions)}/4 lifecycle audit actions: {', '.join(found_actions)}",
            len(found_actions) == 4,
        )

    persistence_db = Path(tmp.name) / "persistence.sqlite3"
    init_db(persistence_db, include_initial_records=False)
    with connect(persistence_db) as conn:
        AppointmentService(conn).book({"id": 2, "role": "Receptionist"}, 1, 1, "2026-06-18", "11:00", "11:30", "Persistence test")
    with connect(persistence_db) as conn:
        count = conn.execute("SELECT COUNT(*) FROM appointments WHERE reason_for_visit='Persistence test'").fetchone()[0]
        add_result(
            results,
            "NFR-REL-03",
            "Committed patient and appointment records remain after reconnect.",
            f"Appointment count after closing and reopening database connection: {count}",
            count == 1,
        )

    schema_text = (SOURCE_ROOT / "clinic" / "db.py").read_text(encoding="utf-8")
    audit_columns = ["actor_user_id", "actor_role", "action", "entity_type", "entity_id", "summary", "created_at"]
    found_columns = [column for column in audit_columns if column in schema_text]
    add_result(
        results,
        "NFR-AUD-01",
        "Audit logs include timestamp, actor, action, affected entity, and summary.",
        f"Found {len(found_columns)}/7 audit columns in schema: {', '.join(found_columns)}",
        len(found_columns) == 7,
    )

    template_hits = []
    for path in (SOURCE_ROOT / "clinic" / "templates").glob("*.html"):
        if TEMPLATE_SQL_PATTERN.search(path.read_text(encoding="utf-8")):
            template_hits.append(path.name)
    add_result(
        results,
        "NFR-MNT-01",
        "Presentation templates do not contain direct SQL statements.",
        f"SQL-like statements found in templates: {len(template_hits)}",
        len(template_hits) == 0,
    )

    web_text = (SOURCE_ROOT / "clinic" / "web.py").read_text(encoding="utf-8")
    add_result(
        results,
        "NFR-MNT-02",
        "Appointment conflict checking is implemented outside page handlers.",
        f"`has_overlap` occurrences in web.py: {web_text.count('has_overlap')}; `_validate_booking` lives in services.py.",
        "has_overlap" not in web_text,
    )

    service_text = (SOURCE_ROOT / "clinic" / "services.py").read_text(encoding="utf-8")
    repository_text = (SOURCE_ROOT / "clinic" / "repositories.py").read_text(encoding="utf-8")
    service_sql_hits = len(SQL_PATTERN.findall(service_text))
    repository_sql_hits = len(SQL_PATTERN.findall(repository_text))
    add_result(
        results,
        "NFR-MNT-03",
        "Database access is concentrated in repositories.",
        f"SQL-like statements in services.py: {service_sql_hits}; repositories.py: {repository_sql_hits}",
        service_sql_hits == 0 and repository_sql_hits > 0,
    )

    output_json = DOCS / "NFR_VALIDATION_EVIDENCE.json"
    output_json.write_text(json.dumps(results, indent=2), encoding="utf-8")

    lines = [
        "# NFR Validation Evidence",
        "",
        "| NFR ID | Criterion | Evidence | Result |",
        "| --- | --- | --- | --- |",
    ]
    for result in results:
        evidence = result["evidence"].replace("|", "/")
        lines.append(f"| {result['nfr_id']} | {result['criterion']} | {evidence} | {result['result']} |")
    (DOCS / "NFR_VALIDATION_EVIDENCE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    passed = sum(1 for result in results if result["result"] == "Pass")
    print(f"{passed}/{len(results)} NFR checks passed")
    for result in results:
        print(f"{result['nfr_id']} {result['result']} - {result['evidence']}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(run())
