# OCR benchmark (smoke, 198 images)

Same images for every engine. Percentages; CER is lower-is-better. See docs/OCR_BENCHMARK.md.

## Overall

| | tesseract |
|---|---|
| Word F1 | 62.2 |
| Word recall | 55.7 |
| Word precision | 70.4 |
| Key values read (names, dates, IDs, amounts, drugs) | 43.5 |
| Lines read exactly | 41.5 |
| Printed words recall | 57.7 |
| Handwritten words recall | 44.2 |
| Numbers recall | 39.6 |
| Devanagari words recall | 0.0 |
| CER, mean (capped at 100) | 38.6 |
| CER, median | 31.6 |
| Failed pages (error / empty / repetition loop) | 1 (0 / - / 0) |
| Seconds per page, median / p90 | 0.8 / 1.5 |

## By capture

Word F1 / key values read / handwritten recall

| | pages | tesseract |
|---|---|---|
| damaged | 22 | 74.9 / 58.0 / 64.7 |
| digital | 22 | 87.5 / 68.7 / 69.5 |
| fax | 22 | 43.5 / 29.5 / 26.8 |
| flatbed | 22 | 82.5 / 66.4 / 67.7 |
| low_quality | 22 | 19.9 / 9.9 / 13.6 |
| phone | 22 | 60.9 / 39.2 / 42.5 |
| photocopy | 22 | 73.7 / 60.2 / 63.7 |
| rotated | 22 | 2.3 / 0.0 / 1.3 |
| scan_app | 22 | 80.5 / 60.0 / 59.6 |

## By document kind

Word F1 / key values read / handwritten recall

| | pages | tesseract |
|---|---|---|
| claim_form | 9 | 59.4 / 30.0 / 18.2 |
| consent_form | 9 | 66.5 / 33.1 / 55.5 |
| discharge_summary | 9 | 85.1 / 73.8 / 100.0 |
| encounter_adult | 9 | 54.9 / 35.5 / 43.7 |
| encounter_child | 9 | 43.9 / 19.9 / 30.7 |
| hospital_bill | 9 | 42.0 / 25.0 / 25.0 |
| insurance_ecard | 9 | 65.5 / 44.4 / - |
| intake | 9 | 67.5 / 59.6 / 62.9 |
| lab_report | 9 | 61.3 / 44.1 / - |
| lab_report_alt | 9 | 64.0 / 57.9 / 60.0 |
| medical_certificate | 9 | 58.8 / 42.4 / 51.4 |
| opd_notes | 9 | 58.1 / 38.1 / 47.6 |
| payment_receipt | 9 | 61.7 / 52.8 / - |
| pharmacy_invoice | 9 | 54.4 / 26.5 / - |
| policy_schedule | 9 | 78.3 / 68.0 / 0.0 |
| prescription | 9 | 71.1 / 47.3 / 62.5 |
| radiology_report | 9 | 74.4 / 60.3 / 50.0 |
| referral_letter | 9 | 83.3 / 72.8 / 76.9 |
| rx_handwritten | 9 | 75.3 / 65.2 / 74.4 |
| thermal_receipt | 9 | 56.1 / 64.4 / - |
| vaccination_card | 9 | 47.6 / 26.6 / 25.3 |
| vitals_chart | 9 | 42.1 / 25.2 / 23.0 |

## By handwriting font

Word F1 / key values read / handwritten recall

| | pages | tesseract |
|---|---|---|
| architect | 21 | 50.4 / 24.2 / 31.5 |
| caveat | 16 | 65.6 / 44.7 / 52.0 |
| kalam | 10 | 49.3 / 36.9 / 44.5 |
| none | 93 | 68.2 / 49.0 / - |
| oblique | 38 | 64.5 / 52.8 / 58.5 |
| patrick | 20 | 56.2 / 27.3 / 27.9 |

## Bilingual (Hindi + English) pages

Word F1 / key values read / handwritten recall

| | pages | tesseract |
|---|---|---|
| False | 187 | 62.1 / 43.0 / 43.9 |
| True | 11 | 64.4 / 55.6 / 52.9 |

## Kinds the app parses

Word F1 / key values read / handwritten recall

| | pages | tesseract |
|---|---|---|
| False | 90 | 61.1 / 38.2 / 38.9 |
| True | 108 | 62.9 / 46.8 / 49.1 |
