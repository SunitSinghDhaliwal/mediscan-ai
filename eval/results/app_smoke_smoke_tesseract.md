# App smoke test (smoke, 198 images, OCR: tesseract)

- Exceptions: 0
- Slower than 120 s: 0
- Document type as expected: 169/198

| kind | images | type as expected |
|---|---|---|
| claim_form | 9 | 8 |
| consent_form | 9 | 9 |
| discharge_summary | 9 | 8 |
| encounter_adult | 9 | 8 |
| encounter_child | 9 | 9 |
| hospital_bill | 9 | 7 |
| insurance_ecard | 9 | 9 |
| intake | 9 | 9 |
| lab_report | 9 | 8 |
| lab_report_alt | 9 | 4 |
| medical_certificate | 9 | 8 |
| opd_notes | 9 | 2 |
| payment_receipt | 9 | 8 |
| pharmacy_invoice | 9 | 9 |
| policy_schedule | 9 | 8 |
| prescription | 9 | 9 |
| radiology_report | 9 | 9 |
| referral_letter | 9 | 8 |
| rx_handwritten | 9 | 8 |
| thermal_receipt | 9 | 6 |
| vaccination_card | 9 | 6 |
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
| rotated | 22 | 20 |
| scan_app | 22 | 20 |

Most common wrong types (expected -> got):

- unknown -> prescription: 8
- lab_report -> unknown: 6
- unknown -> payment_receipt: 3
- vaccination_card -> unknown: 3
- hospital_bill -> unknown: 2
- policy_schedule -> unknown: 1
- payment_receipt -> hospital_bill: 1
- discharge_summary -> unknown: 1
- patient_encounter_form -> unknown: 1
- medical_certificate -> unknown: 1
- claim_form -> unknown: 1
- prescription -> unknown: 1
