# NFR Performance Measurement Results

Measurement date: 2026-08-12 09:25:39

Method: authenticated Flask route requests rendered against the real application stack using a temporary SQLite database prepared for the NFR scale target.

Scale data prepared before measurement: {'PatientRecords': 1000, 'AppointmentRecords': 500, 'AppointmentDateSpan': 31}

| Page | Runs | Minimum ms | Average ms | Maximum ms | Threshold ms | Result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Receptionist dashboard | 10 | 2.03 | 3.14 | 5.07 | 2000 | Pass |
| Patient search | 10 | 23.83 | 36.01 | 88.46 | 2000 | Pass |
| Appointment board | 10 | 43.22 | 130.88 | 289.86 | 2000 | Pass |
| Front desk queue | 10 | 14.52 | 26.12 | 60.59 | 2000 | Pass |
| Manager daily report | 10 | 10.63 | 17.5 | 37.28 | 3000 | Pass |
