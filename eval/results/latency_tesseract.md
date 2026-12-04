# Processing time per paper (tesseract)

f15-fx506hc - x86_64 - Python 3.10.12. 157 papers, 382 s in all. Milliseconds.

| Document type | n | median total | p90 total | median preprocess | median ocr | median parse |
|---|---|---|---|---|---|---|
| claim_form | 12 | 1873 | 1979 | 1117 | 753 | 1 |
| discharge_summary | 11 | 1775 | 2190 | 977 | 804 | 1 |
| encounter_form_child | 20 | 3233 | 3599 | 980 | 536 | 1760 |
| hospital_bill | 12 | 1997 | 2313 | 1328 | 680 | 1 |
| intake | 6 | 3549 | 3645 | 1718 | 1778 | 4 |
| lab_report | 28 | 1455 | 1777 | 910 | 539 | 0 |
| patient_encounter_form | 20 | 7164 | 7458 | 1034 | 993 | 5147 |
| payment_receipt | 12 | 613 | 660 | 289 | 316 | 0 |
| policy_schedule | 12 | 1211 | 1294 | 629 | 584 | 0 |
| prescription | 24 | 1082 | 1221 | 588 | 483 | 1 |
| All papers | 157 | 1771 | 6615 | 960 | 578 | 1 |
