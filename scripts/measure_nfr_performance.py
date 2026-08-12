from __future__ import annotations

import json
import statistics
import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path


def project_paths() -> tuple[Path, Path, Path]:
    root = Path.cwd()
    source_root = root / "03_Source_Code" if (root / "03_Source_Code").exists() else root
    evidence_dir = root / "04_Test_Evidence" if (root / "04_Test_Evidence").exists() else root / "docs"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    return root, source_root, evidence_dir


def prepare_scale_database(source_root: Path) -> tuple[Path, dict[str, int]]:
    sys.path.insert(0, str(source_root))
    from clinic.db import connect, init_db

    db_path = Path(tempfile.gettempdir()) / "clinic_nfr_scale.sqlite3"
    if db_path.exists():
        db_path.unlink()

    init_db(db_path, include_initial_records=False)

    with connect(db_path) as conn:
        doctor_id = conn.execute("SELECT id FROM doctors ORDER BY id LIMIT 1").fetchone()["id"]

        for offset in range(31):
            day = date(2026, 6, 1) + timedelta(days=offset)
            exists = conn.execute(
                "SELECT 1 FROM doctor_schedules WHERE doctor_id=? AND schedule_date=?",
                (doctor_id, day.isoformat()),
            ).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO doctor_schedules(doctor_id, schedule_date, start_time, end_time) VALUES (?, ?, ?, ?)",
                    (doctor_id, day.isoformat(), "08:00", "18:00"),
                )

        existing_patients = conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
        for i in range(existing_patients + 1, 1001):
            conn.execute(
                """
                INSERT OR IGNORE INTO patients(patient_number, full_name, phone_number, date_of_birth, address)
                VALUES (?, ?, ?, ?, ?)
                """,
                (f"P-{i:04d}", f"Scale Patient {i:04d}", f"77{i:07d}"[-9:], "1990-01-01", "Dakar"),
            )

        patient_ids = [
            row["id"]
            for row in conn.execute("SELECT id FROM patients ORDER BY id LIMIT 1000").fetchall()
        ]
        statuses = ["Scheduled", "Completed", "Cancelled", "NoShow"]
        existing_appts = conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0]
        for i in range(existing_appts, 500):
            day = date(2026, 6, 1) + timedelta(days=i % 31)
            hour = 8 + ((i // 2) % 10)
            minute = 0 if i % 2 == 0 else 30
            end_minute = 30 if minute == 0 else 0
            end_hour = hour if minute == 0 else hour + 1
            start = f"{day.isoformat()} {hour:02d}:{minute:02d}:00"
            end = f"{day.isoformat()} {end_hour:02d}:{end_minute:02d}:00"
            status = statuses[i % len(statuses)]
            conn.execute(
                """
                INSERT INTO appointments(
                    patient_id, doctor_id, scheduled_start, scheduled_end, reason_for_visit, status,
                    created_at, checked_in_at, started_at, completed_at, cancelled_at, cancellation_reason
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    patient_ids[i % len(patient_ids)],
                    doctor_id,
                    start,
                    end,
                    "Scale performance record",
                    status,
                    f"{day.isoformat()} 07:00:00",
                    start if status == "Completed" else None,
                    start if status == "Completed" else None,
                    end if status == "Completed" else None,
                    start if status == "Cancelled" else None,
                    "Scale cancellation" if status == "Cancelled" else None,
                ),
            )

        conn.commit()
        summary = {
            "PatientRecords": conn.execute("SELECT COUNT(*) FROM patients").fetchone()[0],
            "AppointmentRecords": conn.execute("SELECT COUNT(*) FROM appointments").fetchone()[0],
            "AppointmentDateSpan": conn.execute(
                "SELECT COUNT(DISTINCT substr(scheduled_start, 1, 10)) FROM appointments"
            ).fetchone()[0],
        }

    return db_path, summary


def measure_routes(source_root: Path, db_path: Path) -> list[dict[str, object]]:
    sys.path.insert(0, str(source_root))
    from clinic.web import create_app

    app = create_app({"TESTING": True, "DATABASE": db_path})
    routes = [
        ("Receptionist dashboard", "/dashboard", 2000),
        ("Patient search", "/patients?q=Scale", 2000),
        ("Appointment board", "/appointments", 2000),
        ("Front desk queue", "/queue", 2000),
        ("Manager daily report", "/reports?date=2026-06-18", 3000),
    ]
    results: list[dict[str, object]] = []

    with app.test_client() as client:
        login = client.post(
            "/login",
            data={"username": "reception", "password": "reception"},
            follow_redirects=True,
        )
        assert login.status_code == 200

        for label, path, threshold in routes[:4]:
            results.append(measure_route(client, label, path, threshold))

        client.get("/logout", follow_redirects=True)
        manager_login = client.post(
            "/login",
            data={"username": "manager", "password": "manager"},
            follow_redirects=True,
        )
        assert manager_login.status_code == 200
        results.append(measure_route(client, *routes[4]))

    return results


def measure_route(client, label: str, path: str, threshold: int, runs: int = 10) -> dict[str, object]:
    timings: list[float] = []
    for _ in range(runs):
        start = time.perf_counter()
        response = client.get(path)
        elapsed_ms = (time.perf_counter() - start) * 1000
        if response.status_code != 200:
            raise RuntimeError(f"{label} returned HTTP {response.status_code}")
        timings.append(round(elapsed_ms, 2))

    maximum = round(max(timings), 2)
    return {
        "Page": label,
        "Runs": runs,
        "MinimumMs": round(min(timings), 2),
        "AverageMs": round(statistics.mean(timings), 2),
        "MaximumMs": maximum,
        "ThresholdMs": threshold,
        "Result": "Pass" if maximum <= threshold else "Fail",
    }


def write_evidence(evidence_dir: Path, results: list[dict[str, object]], summary: dict[str, int]) -> None:
    (evidence_dir / "NFR_PERFORMANCE_RESULTS.json").write_text(
        json.dumps(results, indent=2),
        encoding="utf-8",
    )

    lines = [
        "# NFR Performance Measurement Results",
        "",
        f"Measurement date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "Method: authenticated Flask route requests rendered against the real application stack using a temporary SQLite database prepared for the NFR scale target.",
        "",
        f"Scale data prepared before measurement: {summary}",
        "",
        "| Page | Runs | Minimum ms | Average ms | Maximum ms | Threshold ms | Result |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in results:
        lines.append(
            f"| {row['Page']} | {row['Runs']} | {row['MinimumMs']} | {row['AverageMs']} | "
            f"{row['MaximumMs']} | {row['ThresholdMs']} | {row['Result']} |"
        )
    (evidence_dir / "NFR_PERFORMANCE_RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    _, source_root, evidence_dir = project_paths()
    db_path, summary = prepare_scale_database(source_root)
    results = measure_routes(source_root, db_path)
    write_evidence(evidence_dir, results, summary)

    for row in results:
        print(
            f"{row['Page']}: max {row['MaximumMs']} ms "
            f"against {row['ThresholdMs']} ms -> {row['Result']}"
        )


if __name__ == "__main__":
    main()
