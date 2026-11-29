# Form extraction accuracy (tesseract, 40 forms)

- Field exact match: **59.0%**, character error rate **58.4%**
- Checkbox accuracy: patient_encounter_form 97.8%, encounter_form_child 100.0%
- Sent to review (confidence < 0.8): 1067 of 2240 fields; errors that slipped through unflagged: 135 (11.5% of auto-accepted fields)
- Speed: 4.85 s per form

| Handwriting font | Exact match |
|---|---|
| architect | 66.2% |
| caveat | 60.9% |
| kalam | 52.3% |
| oblique | 72.3% |
| patrick | 56.7% |

| Template : field | n | Exact | CER |
|---|---|---|---|
| encounter_form_child:allergies.1 | 20 | 10.0% | 43.6% |
| encounter_form_child:allergies.2 | 20 | 85.0% | 110.0% |
| encounter_form_child:allergies.3 | 20 | 90.0% | 65.0% |
| encounter_form_child:allergies.4 | 20 | 60.0% | 215.0% |
| encounter_form_child:allergies.5 | 20 | 95.0% | 10.0% |
| encounter_form_child:allergies.6 | 20 | 100.0% | 0.0% |
| encounter_form_child:allergies.7 | 20 | 90.0% | 20.0% |
| encounter_form_child:allergies.8 | 20 | 85.0% | 40.0% |
| encounter_form_child:allergies.9 | 20 | 85.0% | 125.0% |
| encounter_form_child:child_name | 20 | 15.0% | 37.8% |
| encounter_form_child:date | 20 | 45.0% | 27.0% |
| encounter_form_child:diagnoses.1 | 20 | 5.0% | 104.5% |
| encounter_form_child:diagnoses.2 | 20 | 35.0% | 386.0% |
| encounter_form_child:diagnoses.3 | 20 | 95.0% | 70.0% |
| encounter_form_child:diagnoses.4 | 20 | 60.0% | 510.0% |
| encounter_form_child:diagnoses.5 | 20 | 90.0% | 35.0% |
| encounter_form_child:diagnoses.6 | 20 | 90.0% | 20.0% |
| encounter_form_child:diagnoses.7 | 20 | 95.0% | 15.0% |
| encounter_form_child:diagnoses.8 | 20 | 90.0% | 45.0% |
| encounter_form_child:diagnoses.9 | 20 | 90.0% | 70.0% |
| encounter_form_child:dob | 20 | 45.0% | 24.0% |
| encounter_form_child:facility | 20 | 10.0% | 27.1% |
| encounter_form_child:followup_detail | 20 | 5.0% | 543.9% |
| encounter_form_child:immunizations.1 | 20 | 20.0% | 78.6% |
| encounter_form_child:immunizations.2 | 20 | 90.0% | 100.0% |
| encounter_form_child:immunizations.3 | 20 | 90.0% | 40.0% |
| encounter_form_child:immunizations.4 | 20 | 55.0% | 360.0% |
| encounter_form_child:immunizations.5 | 20 | 100.0% | 0.0% |
| encounter_form_child:immunizations.6 | 20 | 100.0% | 0.0% |
| encounter_form_child:immunizations.7 | 20 | 90.0% | 45.0% |
| encounter_form_child:immunizations.8 | 20 | 80.0% | 50.0% |
| encounter_form_child:immunizations.9 | 20 | 90.0% | 20.0% |
| encounter_form_child:other_info | 20 | 15.0% | 260.2% |
| encounter_form_child:prescriptions.1 | 20 | 20.0% | 38.9% |
| encounter_form_child:prescriptions.2 | 20 | 65.0% | 39.7% |
| encounter_form_child:prescriptions.3 | 20 | 95.0% | 15.0% |
| encounter_form_child:prescriptions.4 | 20 | 60.0% | 760.0% |
| encounter_form_child:prescriptions.5 | 20 | 85.0% | 315.0% |
| encounter_form_child:prescriptions.6 | 20 | 95.0% | 5.0% |
| encounter_form_child:prescriptions.7 | 20 | 80.0% | 160.0% |
| encounter_form_child:prescriptions.8 | 20 | 90.0% | 170.0% |
| encounter_form_child:prescriptions.9 | 20 | 100.0% | 0.0% |
| encounter_form_child:procedures.1 | 20 | 10.0% | 81.8% |
| encounter_form_child:procedures.2 | 20 | 80.0% | 30.6% |
| encounter_form_child:procedures.3 | 20 | 95.0% | 25.0% |
| encounter_form_child:procedures.4 | 20 | 55.0% | 680.0% |
| encounter_form_child:procedures.5 | 20 | 80.0% | 160.0% |
| encounter_form_child:procedures.6 | 20 | 100.0% | 0.0% |
| encounter_form_child:procedures.7 | 20 | 95.0% | 10.0% |
| encounter_form_child:procedures.8 | 20 | 95.0% | 50.0% |
| encounter_form_child:procedures.9 | 20 | 95.0% | 20.0% |
| encounter_form_child:provider_name | 20 | 15.0% | 35.2% |
| encounter_form_child:provider_signature | 20 | 10.0% | 38.1% |
| encounter_form_child:telephone | 20 | 10.0% | 44.0% |
| patient_encounter_form:additional_notes | 20 | 0.0% | 130.5% |
| patient_encounter_form:age | 20 | 60.0% | 26.3% |
| patient_encounter_form:allergies | 20 | 95.0% | 6.1% |
| patient_encounter_form:attendant | 20 | 70.0% | 7.9% |
| patient_encounter_form:avpu | 20 | 85.0% | 15.0% |
| patient_encounter_form:category | 20 | 70.0% | 30.0% |
| patient_encounter_form:complaint | 20 | 70.0% | 7.7% |
| patient_encounter_form:date_time | 20 | 0.0% | 26.9% |
| patient_encounter_form:discharge_instructions | 20 | 65.0% | 6.6% |
| patient_encounter_form:discharge_time | 20 | 75.0% | 13.0% |
| patient_encounter_form:dob | 20 | 55.0% | 14.7% |
| patient_encounter_form:event | 20 | 15.0% | 24.7% |
| patient_encounter_form:first | 20 | 50.0% | 21.7% |
| patient_encounter_form:history | 20 | 0.0% | 17.9% |
| patient_encounter_form:impression_other | 20 | 0.0% | 387.8% |
| patient_encounter_form:iv | 120 | 62.5% | 15.8% |
| patient_encounter_form:last | 20 | 60.0% | 21.3% |
| patient_encounter_form:location | 20 | 75.0% | 5.4% |
| patient_encounter_form:medications | 20 | 90.0% | 6.0% |
| patient_encounter_form:mgm_pt_id | 20 | 60.0% | 15.0% |
| patient_encounter_form:participant_id | 20 | 15.0% | 63.7% |
| patient_encounter_form:past_history | 20 | 95.0% | 3.7% |
| patient_encounter_form:phn | 20 | 55.0% | 15.1% |
| patient_encounter_form:phone | 20 | 20.0% | 21.0% |
| patient_encounter_form:physical_findings | 20 | 0.0% | 89.4% |
| patient_encounter_form:physician | 20 | 55.0% | 8.4% |
| patient_encounter_form:provider_level | 20 | 85.0% | 6.7% |
| patient_encounter_form:ra_id | 20 | 60.0% | 22.5% |
| patient_encounter_form:signature | 20 | 80.0% | 6.8% |
| patient_encounter_form:vitals | 480 | 47.5% | 38.3% |
