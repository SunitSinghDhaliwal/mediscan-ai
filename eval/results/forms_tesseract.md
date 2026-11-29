# Form extraction accuracy (tesseract, 10 forms)

- Field exact match: **57.5%**, character error rate **56.7%**
- Checkbox accuracy: patient_encounter_form 98.2%, encounter_form_child 100.0%
- Sent to review (confidence < 0.8): 290 of 560 fields; errors that slipped through unflagged: 15 (5.6% of auto-accepted fields)
- Speed: 4.96 s per form

| Handwriting font | Exact match |
|---|---|
| architect | 63.4% |
| caveat | 75.9% |
| kalam | 52.2% |
| patrick | 44.8% |

| Template : field | n | Exact | CER |
|---|---|---|---|
| encounter_form_child:allergies.1 | 5 | 0.0% | 58.0% |
| encounter_form_child:allergies.2 | 5 | 80.0% | 60.0% |
| encounter_form_child:allergies.3 | 5 | 80.0% | 200.0% |
| encounter_form_child:allergies.4 | 5 | 80.0% | 160.0% |
| encounter_form_child:allergies.5 | 5 | 100.0% | 0.0% |
| encounter_form_child:allergies.6 | 5 | 100.0% | 0.0% |
| encounter_form_child:allergies.7 | 5 | 80.0% | 40.0% |
| encounter_form_child:allergies.8 | 5 | 100.0% | 0.0% |
| encounter_form_child:allergies.9 | 5 | 100.0% | 0.0% |
| encounter_form_child:child_name | 5 | 20.0% | 38.7% |
| encounter_form_child:date | 5 | 20.0% | 26.0% |
| encounter_form_child:diagnoses.1 | 5 | 0.0% | 63.5% |
| encounter_form_child:diagnoses.2 | 5 | 20.0% | 255.6% |
| encounter_form_child:diagnoses.3 | 5 | 80.0% | 280.0% |
| encounter_form_child:diagnoses.4 | 5 | 80.0% | 480.0% |
| encounter_form_child:diagnoses.5 | 5 | 80.0% | 100.0% |
| encounter_form_child:diagnoses.6 | 5 | 100.0% | 0.0% |
| encounter_form_child:diagnoses.7 | 5 | 100.0% | 0.0% |
| encounter_form_child:diagnoses.8 | 5 | 100.0% | 0.0% |
| encounter_form_child:diagnoses.9 | 5 | 100.0% | 0.0% |
| encounter_form_child:dob | 5 | 40.0% | 20.0% |
| encounter_form_child:facility | 5 | 0.0% | 29.9% |
| encounter_form_child:followup_detail | 5 | 20.0% | 785.7% |
| encounter_form_child:immunizations.1 | 5 | 20.0% | 64.4% |
| encounter_form_child:immunizations.2 | 5 | 80.0% | 80.0% |
| encounter_form_child:immunizations.3 | 5 | 80.0% | 40.0% |
| encounter_form_child:immunizations.4 | 5 | 60.0% | 260.0% |
| encounter_form_child:immunizations.5 | 5 | 100.0% | 0.0% |
| encounter_form_child:immunizations.6 | 5 | 100.0% | 0.0% |
| encounter_form_child:immunizations.7 | 5 | 80.0% | 100.0% |
| encounter_form_child:immunizations.8 | 5 | 100.0% | 0.0% |
| encounter_form_child:immunizations.9 | 5 | 100.0% | 0.0% |
| encounter_form_child:other_info | 5 | 20.0% | 249.3% |
| encounter_form_child:prescriptions.1 | 5 | 20.0% | 30.3% |
| encounter_form_child:prescriptions.2 | 5 | 60.0% | 40.0% |
| encounter_form_child:prescriptions.3 | 5 | 80.0% | 60.0% |
| encounter_form_child:prescriptions.4 | 5 | 60.0% | 780.0% |
| encounter_form_child:prescriptions.5 | 5 | 100.0% | 0.0% |
| encounter_form_child:prescriptions.6 | 5 | 100.0% | 0.0% |
| encounter_form_child:prescriptions.7 | 5 | 80.0% | 40.0% |
| encounter_form_child:prescriptions.8 | 5 | 80.0% | 340.0% |
| encounter_form_child:prescriptions.9 | 5 | 100.0% | 0.0% |
| encounter_form_child:procedures.1 | 5 | 0.0% | 62.5% |
| encounter_form_child:procedures.2 | 5 | 60.0% | 44.8% |
| encounter_form_child:procedures.3 | 5 | 80.0% | 100.0% |
| encounter_form_child:procedures.4 | 5 | 60.0% | 780.0% |
| encounter_form_child:procedures.5 | 5 | 100.0% | 0.0% |
| encounter_form_child:procedures.6 | 5 | 100.0% | 0.0% |
| encounter_form_child:procedures.7 | 5 | 100.0% | 0.0% |
| encounter_form_child:procedures.8 | 5 | 100.0% | 0.0% |
| encounter_form_child:procedures.9 | 5 | 100.0% | 0.0% |
| encounter_form_child:provider_name | 5 | 20.0% | 35.3% |
| encounter_form_child:provider_signature | 5 | 0.0% | 47.1% |
| encounter_form_child:telephone | 5 | 0.0% | 41.3% |
| patient_encounter_form:additional_notes | 5 | 0.0% | 170.7% |
| patient_encounter_form:age | 5 | 100.0% | 0.0% |
| patient_encounter_form:allergies | 5 | 100.0% | 0.0% |
| patient_encounter_form:attendant | 5 | 80.0% | 1.6% |
| patient_encounter_form:avpu | 5 | 100.0% | 0.0% |
| patient_encounter_form:category | 5 | 80.0% | 20.0% |
| patient_encounter_form:complaint | 5 | 80.0% | 1.7% |
| patient_encounter_form:date_time | 5 | 0.0% | 25.0% |
| patient_encounter_form:discharge_instructions | 5 | 100.0% | 0.0% |
| patient_encounter_form:discharge_time | 5 | 20.0% | 32.0% |
| patient_encounter_form:dob | 5 | 60.0% | 14.6% |
| patient_encounter_form:event | 5 | 0.0% | 32.7% |
| patient_encounter_form:first | 5 | 60.0% | 21.4% |
| patient_encounter_form:history | 5 | 0.0% | 17.9% |
| patient_encounter_form:impression_other | 5 | 0.0% | 581.2% |
| patient_encounter_form:iv | 30 | 60.0% | 16.3% |
| patient_encounter_form:last | 5 | 40.0% | 22.2% |
| patient_encounter_form:location | 5 | 60.0% | 3.4% |
| patient_encounter_form:medications | 5 | 100.0% | 0.0% |
| patient_encounter_form:mgm_pt_id | 5 | 40.0% | 12.0% |
| patient_encounter_form:participant_id | 5 | 20.0% | 60.0% |
| patient_encounter_form:past_history | 5 | 100.0% | 0.0% |
| patient_encounter_form:phn | 5 | 60.0% | 4.9% |
| patient_encounter_form:phone | 5 | 0.0% | 18.7% |
| patient_encounter_form:physical_findings | 5 | 0.0% | 120.3% |
| patient_encounter_form:physician | 5 | 60.0% | 8.3% |
| patient_encounter_form:provider_level | 5 | 100.0% | 0.0% |
| patient_encounter_form:ra_id | 5 | 60.0% | 20.0% |
| patient_encounter_form:signature | 5 | 80.0% | 2.4% |
| patient_encounter_form:vitals | 120 | 40.0% | 45.5% |
