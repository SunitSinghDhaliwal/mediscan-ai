# Check results (tesseract)

28 documents, 3 wrong type or empty.

| Document | Expected type | Got | Status | Fields | Key values found | Engine | Seconds | First fields |
|---|---|---|---|---|---|---|---|---|
| claim_form_both_parts.pdf | claim_form | claim_form | OK | 11 | 1/47 | tesseract | 6.6 | part, hospital, hospital_id, doctor_qualification, doctor_reg, patient_name |
| claim_form_part_a.png | claim_form | claim_form | OK | 19 | 3/27 | tesseract | 3.6 | part, policy_no, tpa_id, insured_name, state, pin |
| claim_form_part_a_real_blank_filled.png | claim_form | claim_form | EMPTY | 0 | - | tesseract | 5.5 |  |
| claim_form_part_b.jpg | claim_form | claim_form | OK | 12 | 1/20 | tesseract | 3.0 | part, hospital, hospital_id, doctor, doctor_qualification, doctor_reg |
| consent_form.png | unknown | unknown | OK (not parsed) | 0 | 0/17 | tesseract | 1.3 |  |
| discharge_summary.jpg | discharge_summary | discharge_summary | OK | 14 | 15/17 | tesseract | 1.4 | patient_name, uhid, age_sex, ipd_no, admission_date, discharge_date |
| encounter_adult.jpg | patient_encounter_form | patient_encounter_form | OK | 51 | 37/40 | tesseract | 5.9 | event, date_time, last, first, phone, age |
| encounter_child.png | encounter_form_child | encounter_form_child | OK | 20 | 17/17 | tesseract | 2.4 | child_name, dob, date, diagnoses.1, procedures.1, procedures.2 |
| hospital_bill.png | hospital_bill | hospital_bill | OK | 12 | 26/26 | tesseract | 1.6 | bill_no, bill_date, patient_name, uhid, ipd_no, room |
| insurance_ecard.jpg | unknown | unknown | OK (not parsed) | 0 | 0/6 | tesseract | 0.3 |  |
| intake.png | intake | intake | OK | 34 | 24/27 | tesseract | 2.8 | name, dob, age, address, city, state |
| lab_report.png | lab_report | lab_report | OK | 8 | 27/27 | tesseract | 0.9 | patient_name, lab_id, age_sex, collected_on, referred_by, reported_on |
| lab_report_alt.jpg | lab_report | lab_report | OK | 3 | 14/24 | tesseract | 1.1 | patient_name, referred_by, lab |
| medical_certificate.jpg | medical_certificate | medical_certificate | OK | 12 | 9/9 | tesseract | 0.9 | clinic, doctor, certificate_no, date, address, identification_marks |
| medical_certificate_leave.png | medical_certificate | medical_certificate | OK | 13 | 6/10 | tesseract | 0.9 | clinic, doctor, certificate_no, date, address, identification_marks |
| opd_notes.jpg | unknown | prescription | WRONG TYPE | 2 | 1/23 | tesseract | 1.1 | age_sex, clinic |
| payment_receipt.png | payment_receipt | payment_receipt | OK | 6 | 4/4 | tesseract | 0.5 | receipt_no, date, received_from, bill_no, amount, mode |
| pharmacy_invoice.png | unknown | unknown | OK (not parsed) | 0 | 0/44 | tesseract | 1.0 |  |
| policy_schedule.jpg | policy_schedule | policy_schedule | OK | 15 | 7/7 | tesseract | 0.9 | policy_no, product, insured_name, dob, sex, relationship |
| prescription.png | prescription | prescription | OK | 16 | 12/14 | tesseract | 0.7 | doctor_reg, patient_name, date, age_sex, opd_no, bp |
| radiology_report.png | unknown | unknown | OK (not parsed) | 0 | 0/13 | tesseract | 0.8 |  |
| referral_letter.jpg | unknown | unknown | OK (not parsed) | 0 | 0/12 | tesseract | 1.0 |  |
| rx_handwritten.jpg | prescription | prescription | OK | 4 | 5/22 | tesseract | 0.7 | date, bp, clinic, doctor |
| thermal_receipt.png | unknown | payment_receipt | WRONG TYPE | 1 | 0/10 | tesseract | 0.2 | date |
| vaccination_card.jpg | vaccination_card | vaccination_card | OK | 31 | 12/19 | tesseract | 1.4 | card_page, mother_name, mother_age, father_name, address, mother_mobile |
| vaccination_card_year1.png | vaccination_card | vaccination_card | OK | 2 | 5/18 | tesseract | 1.0 | card_page, vaccines_given |
| vaccination_card_year2.png | vaccination_card | vaccination_card | OK | 2 | 3/8 | tesseract | 1.0 | card_page, vaccines_given |
| vitals_chart.png | unknown | unknown | OK (not parsed) | 0 | 0/53 | tesseract | 1.2 |  |
