# NFR Validation Evidence

| NFR ID | Criterion | Evidence | Result |
| --- | --- | --- | --- |
| NFR-PERF-01 | Measured page response time is below the stated threshold. | Patient search: max 88.46 ms, threshold 2000 ms, 10 runs | Pass |
| NFR-PERF-02 | Measured page response time is below the stated threshold. | Appointment board: max 289.86 ms, threshold 2000 ms, 10 runs | Pass |
| NFR-PERF-03 | Measured page response time is below the stated threshold. | Manager daily report: max 37.28 ms, threshold 3000 ms, 10 runs | Pass |
| NFR-SEC-01 | Protected functions require authentication. | Anonymous GET /appointments returned HTTP 302 with Location=/login | Pass |
| NFR-USE-01 | Receptionist can reach core front-desk pages from dashboard/navigation. | Found 3/3 dashboard/navigation targets: Patients, Appointments, Queue | Pass |
| NFR-USE-02 | Appointment form uses clear labels for required booking fields. | Found 6/6 labels: Patient, Doctor, Date, Start, End, Reason | Pass |
| NFR-USE-03 | Failed booking attempts display a specific reason. | Overlap booking returned message: 'This doctor already has an appointment during that time.' | Pass |
| NFR-SEC-02 | Administrative functions are available only to Administrators. | Receptionist GET /users returned HTTP 403 | Pass |
| NFR-SEC-03 | Doctor consultation functions are available only to Doctors. | Receptionist POST /queue/1/start returned HTTP 403 | Pass |
| NFR-SEC-04 | Passwords are not stored in plain text. | 4/4 user password values use pbkdf2_sha256 format and are not equal to usernames. | Pass |
| NFR-REL-01 | Appointment booking is atomic. | Simulated audit failure rolled back appointment insert: before=0, after=0 | Pass |
| NFR-REL-02 | Appointment status transitions follow the defined lifecycle. | Scheduled -> CheckedIn -> Waiting -> InConsultation -> Completed | Pass |
| NFR-AUD-02 | Appointment lifecycle actions are traceable from booking to completion. | Found 4/4 lifecycle audit actions: CREATE_APPOINTMENT, CHECK_IN_PATIENT, START_CONSULTATION, COMPLETE_CONSULTATION | Pass |
| NFR-REL-03 | Committed patient and appointment records remain after reconnect. | Appointment count after closing and reopening database connection: 1 | Pass |
| NFR-AUD-01 | Audit logs include timestamp, actor, action, affected entity, and summary. | Found 7/7 audit columns in schema: actor_user_id, actor_role, action, entity_type, entity_id, summary, created_at | Pass |
| NFR-MNT-01 | Presentation templates do not contain direct SQL statements. | SQL-like statements found in templates: 0 | Pass |
| NFR-MNT-02 | Appointment conflict checking is implemented outside page handlers. | `has_overlap` occurrences in web.py: 0; `_validate_booking` lives in services.py. | Pass |
| NFR-MNT-03 | Database access is concentrated in repositories. | SQL-like statements in services.py: 0; repositories.py: 66 | Pass |
