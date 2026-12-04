# App smoke test (smoke, 198 images, OCR: tesseract)

- Exceptions: 0
- Slower than 120 s: 0
- Document type as expected: 157/198

| kind | images | type as expected |
|---|---|---|
| claim_form | 9 | 7 |
| consent_form | 9 | 9 |
| discharge_summary | 9 | 7 |
| encounter_adult | 9 | 7 |
| encounter_child | 9 | 8 |
| hospital_bill | 9 | 6 |
| insurance_ecard | 9 | 9 |
| intake | 9 | 8 |
| lab_report | 9 | 7 |
| lab_report_alt | 9 | 4 |
| medical_certificate | 9 | 7 |
| opd_notes | 9 | 3 |
| payment_receipt | 9 | 7 |
| pharmacy_invoice | 9 | 9 |
| policy_schedule | 9 | 7 |
| prescription | 9 | 8 |
| radiology_report | 9 | 9 |
| referral_letter | 9 | 8 |
| rx_handwritten | 9 | 7 |
| thermal_receipt | 9 | 6 |
| vaccination_card | 9 | 5 |
| vitals_chart | 9 | 9 |

| capture | images | type as expected |
|---|---|---|
| damaged | 22 | 18 |
| digital | 22 | 20 |
| fax | 22 | 19 |
| flatbed | 22 | 20 |
| low_quality | 22 | 14 |
| phone | 22 | 18 |
| photocopy | 22 | 20 |
| rotated | 22 | 8 |
| scan_app | 22 | 20 |

Most common wrong types (expected -> got):

- lab_report -> unknown: 7
- unknown -> prescription: 7
- vaccination_card -> unknown: 4
- unknown -> payment_receipt: 3
- hospital_bill -> unknown: 3
- prescription -> unknown: 3
- policy_schedule -> unknown: 2
- patient_encounter_form -> unknown: 2
- discharge_summary -> unknown: 2
- medical_certificate -> unknown: 2
- claim_form -> unknown: 2
- payment_receipt -> hospital_bill: 1
- encounter_form_child -> unknown: 1
- intake -> unknown: 1
- payment_receipt -> unknown: 1
