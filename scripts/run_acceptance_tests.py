from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = ROOT / "03_Source_Code" if (ROOT / "03_Source_Code" / "clinic").exists() else ROOT
EVIDENCE_ROOT = ROOT / "04_Test_Evidence" if (ROOT / "04_Test_Evidence").exists() else ROOT / "docs"
sys.path.insert(0, str(SOURCE_ROOT))

from clinic.web import create_app


def login(client, username, password):
    return client.post("/login", data={"username": username, "password": password}, follow_redirects=True)


def run():
    tmp = tempfile.TemporaryDirectory()
    db_path = Path(tmp.name) / "clinic-test.sqlite3"
    app = create_app({"TESTING": True, "DATABASE": db_path, "SECRET_KEY": "test"})
    results = []

    def check(test_id, scenario, ok, detail, linked):
        results.append(
            {
                "test_id": test_id,
                "scenario": scenario,
                "status": "Pass" if ok else "Fail",
                "detail": detail,
                "linked": linked,
            }
        )

    with app.test_client() as client:
        response = client.get("/appointments")
        check("TC-01", "Anonymous user blocked", response.status_code == 302 and "/login" in response.location, str(response.status_code), "NFR-SEC-01")

        login(client, "reception", "reception")
        response = client.get("/users")
        check("TC-02", "Receptionist cannot view administrator user accounts", response.status_code == 403, str(response.status_code), "FR-02, BR-10")
        client.get("/logout")

        login(client, "admin", "admin")
        response = client.post(
            "/setup",
            data={"action": "department", "name": "Pediatrics", "description": "Child consultations"},
            follow_redirects=True,
        )
        check("TC-03", "Create department", b"Department added" in response.data, "department form submitted", "FR-03")
        response = client.post(
            "/setup",
            data={"action": "doctor", "department_id": "1", "full_name": "Dr. Sarr", "license_number": "DOC-002"},
            follow_redirects=True,
        )
        check("TC-04", "Create doctor", b"Doctor added" in response.data, "doctor form submitted", "FR-04")
        response = client.post(
            "/setup",
            data={"action": "schedule", "doctor_id": "1", "schedule_date": "2026-06-18", "start_time": "09:00", "end_time": "16:00"},
            follow_redirects=True,
        )
        check("TC-05", "Create valid schedule", b"Schedule added" in response.data, "schedule form submitted", "FR-05")
        client.get("/logout")

        login(client, "reception", "reception")
        response = client.post(
            "/patients",
            data={"full_name": "Test Patient", "phone_number": "771234567", "date_of_birth": "1999-05-01", "address": "Dakar"},
            follow_redirects=True,
        )
        check("TC-06", "Register patient", b"Patient saved" in response.data, "patient saved", "FR-06")

        response = client.get("/appointments")
        check("TC-07", "Appointment form loads availability inputs", b"Book appointment" in response.data and b"Doctor" in response.data, "form available", "FR-09")

        response = client.post(
            "/appointments",
            data={
                "patient_id": "1",
                "doctor_id": "1",
                "date": "2026-06-18",
                "start_time": "09:00",
                "end_time": "09:30",
                "reason_for_visit": "General consultation",
            },
            follow_redirects=True,
        )
        check("TC-08", "Book valid appointment", b"Appointment booked" in response.data, "appointment created", "FR-10")

        response = client.post(
            "/appointments",
            data={
                "patient_id": "1",
                "doctor_id": "1",
                "date": "2026-06-18",
                "start_time": "09:15",
                "end_time": "09:45",
                "reason_for_visit": "Overlap attempt",
            },
            follow_redirects=True,
        )
        check("TC-09", "Reject double booking", b"already has an appointment" in response.data, "overlap rejected", "FR-11, BR-02")

        response = client.post("/appointments/1/check-in", follow_redirects=True)
        check("TC-12", "Check in scheduled patient", b"Patient checked in" in response.data, "checked in", "FR-14, BR-03")
        response = client.get("/queue")
        check("TC-13", "Queue entry created", b"Test Patient" in response.data or b"Mame Fall" in response.data, "queue visible", "FR-15, BR-06")

        response = client.post(
            "/appointments",
            data={
                "patient_id": "1",
                "doctor_id": "1",
                "date": "2026-06-18",
                "start_time": "10:00",
                "end_time": "10:30",
                "reason_for_visit": "Follow up",
            },
            follow_redirects=True,
        )
        second_created = b"Appointment booked" in response.data
        response = client.post(
            "/appointments/2/reschedule",
            data={"doctor_id": "1", "date": "2026-06-18", "start_time": "10:30", "end_time": "11:00"},
            follow_redirects=True,
        )
        check("TC-10", "Reschedule before check-in", second_created and b"Appointment time updated" in response.data, "rescheduled scheduled appointment", "FR-12, BR-04")
        response = client.post(
            "/appointments/2/cancel",
            data={"reason": "Patient requested cancellation"},
            follow_redirects=True,
        )
        check("TC-11", "Cancel before consultation", b"Appointment cancelled" in response.data, "cancelled scheduled appointment", "FR-13, BR-05")
        client.get("/logout")

        login(client, "doctor", "doctor")
        response = client.post("/queue/1/start", follow_redirects=True)
        check("TC-14", "Start consultation", b"Consultation started" in response.data, "started", "FR-17, BR-07")
        response = client.post(
            "/queue/1/complete",
            data={"notes": "Completed", "outcome": "Completed"},
            follow_redirects=True,
        )
        check("TC-15", "Complete consultation", b"Consultation completed" in response.data, "completed", "FR-18, BR-08")
        client.get("/logout")

        login(client, "manager", "manager")
        response = client.get("/reports?date=2026-06-18")
        check("TC-16", "Generate daily report", b"Completed" in response.data and b"Total" in response.data, "report rendered", "FR-20")
        client.get("/logout")

        login(client, "admin", "admin")
        response = client.get("/audit")
        check("TC-17", "Audit booking action", b"CREATE_APPOINTMENT" in response.data, "audit contains booking", "FR-22, NFR-AUD-01")

    output_path = EVIDENCE_ROOT / "TEST_EXECUTION_EVIDENCE.json"
    output_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    passed = sum(1 for r in results if r["status"] == "Pass")
    print(f"{passed}/{len(results)} tests passed")
    for result in results:
        print(f"{result['test_id']} {result['status']} - {result['scenario']}: {result['detail']}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(run())
