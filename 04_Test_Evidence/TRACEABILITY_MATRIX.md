# Traceability Matrix

This matrix shows how the requirements connect to use cases, design classes, database tables, and tests. It keeps the report, diagrams, prototype, and evidence aligned.

| Requirement | Summary | Main Use Case | Main Design Elements | Main Tables | Main Test |
| --- | --- | --- | --- | --- | --- |
| FR-01 | User authentication | UC-01 | AuthService, User | users | TC-01 |
| FR-02 | Role authorization | UC-01, UC-16 | AuthService, UserRole | users | TC-02 |
| FR-03 | Manage departments | UC-02 | Department | departments | TC-03 |
| FR-04 | Manage doctors | UC-03 | Doctor, Department | doctors, departments | TC-04 |
| FR-05 | Manage doctor schedules | UC-04 | DoctorSchedule | doctor_schedules | TC-05 |
| FR-06 | Register patient | UC-05 | Patient, PatientService | patients | TC-06 |
| FR-07 | Search patient records | UC-06 | PatientService, PatientRepository | patients | TC-06 |
| FR-08 | View patient appointment history | UC-06, UC-08 | Patient, Appointment | patients, appointments | TC-06, TC-08 |
| FR-09 | Check doctor availability | UC-07 | AppointmentService, DoctorSchedule | doctor_schedules, appointments | TC-07 |
| FR-10 | Book appointment | UC-08 | Appointment, AppointmentService | appointments | TC-08 |
| FR-11 | Reject double booking | UC-08 | AppointmentService.hasOverlap | appointments | TC-09 |
| FR-12 | Reschedule appointment | UC-09 | Appointment.reschedule | appointments | TC-10 |
| FR-13 | Cancel appointment | UC-10 | Appointment.cancel | appointments, queue_entries | TC-11 |
| FR-14 | Check in patient | UC-11 | Appointment.checkIn | appointments | TC-12 |
| FR-15 | Create queue entry | UC-11 | QueueEntry, QueueService | queue_entries | TC-13 |
| FR-16 | Show waiting patients by doctor | UC-12 | QueueService, QueueEntry | queue_entries, appointments | TC-13, TC-14 |
| FR-17 | Start consultation | UC-13 | QueueEntry, ConsultationService | queue_entries, appointments | TC-14 |
| FR-18 | Complete consultation | UC-14 | Consultation, Appointment.complete | consultations, appointments | TC-15 |
| FR-19 | Preserve completed and cancelled history | UC-10, UC-14, UC-15 | Appointment, Consultation, ReportService | appointments, consultations | TC-11, TC-15, TC-16 |
| FR-20 | Generate daily report | UC-15 | ReportService | appointments, queue_entries, consultations | TC-16 |
| FR-21 | View configured user accounts | UC-16 | User, AuthService | users | TC-02 |
| FR-22 | Audit important actions | UC-08 to UC-16 | AuditLogEntry, AuditService | audit_logs | TC-17 |

## Quality Traceability

| Quality Requirement | Mechanism | Evidence |
| --- | --- | --- |
| NFR-PERF-01 | indexed patient search | measured patient search max 88.46 ms against 2000 ms threshold |
| NFR-PERF-02 | appointment board and availability inputs | measured appointment board max 289.86 ms against 2000 ms threshold |
| NFR-PERF-03 | manager report query | measured report max 37.28 ms against 3000 ms threshold |
| NFR-SEC-01 | protected routes and login session | anonymous route access redirects to login |
| NFR-SEC-02 | role checks | cross-role page access checks pass |
| NFR-SEC-03 | password hashing | PBKDF2-SHA256 hashes verified in stored user records |
| NFR-USE-01 | core receptionist workflow | booking and check-in flow completed through the prototype |
| NFR-REL-01 | lifecycle validation | invalid state transitions rejected by service methods |
| NFR-MNT-01 | layered code organization | no SQL statements in web controllers/templates |
| NFR-AUD-01 | audit log records | booking, check-in, consultation, report, and administration events recorded |
