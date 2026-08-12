# Test Execution Evidence

Execution command:

From the package root:

`python scripts/run_acceptance_tests.py`

Latest result:

`17/17 tests passed`

| Test ID | Scenario | Actual Result | Status | Linked Requirement / Rule |
| --- | --- | --- | --- | --- |
| TC-01 | Anonymous user blocked | Redirected to login with HTTP 302 | Pass | NFR-SEC-01 |
| TC-02 | Receptionist cannot view administrator user accounts | Access denied with HTTP 403 | Pass | FR-02, BR-10 |
| TC-03 | Create department | Department form submitted and saved | Pass | FR-03 |
| TC-04 | Create doctor | Doctor form submitted and saved | Pass | FR-04 |
| TC-05 | Create valid schedule | Schedule form submitted and saved | Pass | FR-05 |
| TC-06 | Register patient | Patient saved | Pass | FR-06 |
| TC-07 | Search availability support | Appointment form loads doctor/date/time inputs | Pass | FR-09 |
| TC-08 | Book valid appointment | Appointment created | Pass | FR-10 |
| TC-09 | Reject double booking | Overlapping appointment rejected | Pass | FR-11, BR-02 |
| TC-10 | Reschedule before check-in | Scheduled appointment rescheduled | Pass | FR-12, BR-04 |
| TC-11 | Cancel before consultation | Scheduled appointment cancelled | Pass | FR-13, BR-05 |
| TC-12 | Check in scheduled patient | Appointment checked in | Pass | FR-14, BR-03 |
| TC-13 | Queue entry created | Patient appears in queue | Pass | FR-15, BR-06 |
| TC-14 | Start consultation | Consultation started | Pass | FR-17, BR-07 |
| TC-15 | Complete consultation | Consultation completed | Pass | FR-18, BR-08 |
| TC-16 | Generate daily report | Report rendered with status totals | Pass | FR-20 |
| TC-17 | Audit booking action | Audit log contains `CREATE_APPOINTMENT` | Pass | FR-22, NFR-AUD-01 |

## Interpretation

The prototype demonstrates authentication, role-based authorization, patient registration, administrator setup screens, appointment booking, doctor double-booking prevention, appointment rescheduling, appointment cancellation, check-in, queue creation, consultation completion, reporting, and audit logging.
