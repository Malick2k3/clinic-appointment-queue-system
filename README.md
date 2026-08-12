# Clinic Appointment and Patient Queue Management System

Prepared by: Malick Niang

This repository contains the make-up project for CS 2712 Software Design and Architecture.

## Deployed Prototype

https://makeupclinicproject.vercel.app

## Contents

- `01_Report`: final report in PDF and DOCX format
- `02_Presentation`: final PowerPoint presentation
- `03_Source_Code`: Flask prototype source code
- `04_Test_Evidence`: acceptance, traceability, performance, and NFR evidence
- `05_Diagrams`: rendered UML diagram images
- `submission/screenshots`: prototype screenshots
- `scripts`: repeatable validation scripts

## Run Locally

```powershell
cd 03_Source_Code
python run_local.py
```

Open `http://127.0.0.1:5050`.

## Verify

From `03_Source_Code`:

```powershell
python ..\scripts\run_acceptance_tests.py
python ..\scripts\validate_all_nfrs.py
```

Latest results:

- `17/17` acceptance tests passed
- `18/18` NFR checks passed
