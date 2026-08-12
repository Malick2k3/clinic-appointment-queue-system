# Clinic Appointment and Patient Queue Management System

This folder contains the make-up project package for `CS 2712 - Software Design and Architecture`.

## Package Contents

- `01_Report`: final report in PDF and Word format
- `02_Presentation`: presentation slides
- `03_Source_Code`: Flask prototype source code
- `04_Test_Evidence`: acceptance, NFR, performance, and traceability evidence
- `05_Diagrams`: rendered UML diagram images
- `submission/screenshots`: prototype screenshots
- `scripts`: repeatable test and NFR validation scripts

## Core Project Message

This project is not just CRUD. It models a clinic visit lifecycle:

`Scheduled -> CheckedIn -> Waiting -> InConsultation -> Completed`

The system also supports cancellation, an already-recorded no-show status for reporting, role-based access, reporting, and audit logging.

## Architecture

The project uses a `layered modular monolith`:

- Presentation layer: pages, forms, controllers
- Application layer: appointment, queue, consultation, reporting, and auth services
- Domain layer: patient, doctor, schedule, appointment, queue entry, consultation, user, audit log
- Infrastructure layer: repositories and database

## Implemented Prototype Scope

The prototype implementation covers:

1. login and role dashboards
2. patient registration
3. doctor and schedule setup
4. appointment booking with overlap rejection
5. patient check-in and queue creation
6. consultation start and completion
7. daily report
8. audit log

## Run Locally

From `03_Source_Code`:

```powershell
python run_local.py
```

Then open:

`http://127.0.0.1:5050`

## Deployed Prototype

Public prototype URL:

`https://makeupclinicproject.vercel.app`

The deployed prototype uses the same Flask application. Hosted SQLite storage is temporary, so the local version should be used when the same records must remain available across repeated sessions.

Test accounts:

- Administrator: `admin` / `admin`
- Receptionist: `reception` / `reception`
- Doctor: `doctor` / `doctor`
- Manager: `manager` / `manager`

The test account passwords are stored as PBKDF2 hashes in the SQLite database, not as plain text values.

## Verify

```powershell
python ..\scripts\run_acceptance_tests.py
python ..\scripts\validate_all_nfrs.py
```

Latest result: `17/17 tests passed`.

Non-functional validation result: `18/18 NFR checks passed`.
