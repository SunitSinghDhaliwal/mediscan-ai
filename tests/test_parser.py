import json
from pathlib import Path

import pytest

from emr_parser import extract, parse, to_flat, to_generic
from emr_parser.checkboxes import CHECKED, UNCHECKED, normalize

ROOT = Path(__file__).parent.parent
FIXTURES = Path(__file__).parent / "fixtures"
SCHEMA = ROOT / "schemas" / "patient_intake.json"


def test_intake_form_matches_expected_json_exactly():
    text = (FIXTURES / "intake_deepseek.html").read_text()
    expected = json.loads((FIXTURES / "intake_expected.json").read_text())
    out = parse(text, SCHEMA)
    assert out == expected
    assert list(out) == list(expected)  # key order follows the schema


def test_unmapped_fields_are_reported():
    text = (FIXTURES / "intake_deepseek.html").read_text()
    assert parse(text, SCHEMA, include_unmapped=True)["_unmapped"] == {"medical_history": "Hypertension"}


@pytest.mark.parametrize(
    "raw, marks",
    [
        ("□Yes ☒No", [UNCHECKED, CHECKED]),
        ("☐ Yes ☑ No", [UNCHECKED, CHECKED]),
        ("[ ] Yes [x] No", [UNCHECKED, CHECKED]),
        ("( ) Yes (X) No", [UNCHECKED, CHECKED]),
        ("○ Yes ● No", [UNCHECKED, CHECKED]),
        (":unselected: Yes :selected: No", [UNCHECKED, CHECKED]),
        ("✔ Yes □ No", [CHECKED, UNCHECKED]),
        ("□Yes X No", [UNCHECKED, CHECKED]),  # ticked box OCR'd as a letter
    ],
)
def test_checkbox_styles(raw, marks):
    assert [c for c in normalize(raw) if c in (CHECKED, UNCHECKED)] == marks
    expected = "Yes" if marks[0] == CHECKED else "No"
    assert parse(f"<table><tr><td>Smoker? {raw}</td></tr></table>") == {"smoker": expected}


def test_plain_x_outside_checkbox_lines_is_left_alone():
    assert normalize("Name: X Æ A-12") == "Name: X Æ A-12"


def test_markdown_and_plain_text_input():
    text = """## Patient Information
| Name: John Roe | DOB: 01/02/1970 |
|---|---|
| Sex: [ ] Male [x] Female | Pronouns: ( ) He/Him (x) She/Her |
Occupation | Nurse
"""
    out = parse(text, SCHEMA)
    assert (out["name"], out["dob"], out["gender"], out["pronoun"], out["occupation"]) == (
        "John Roe", "01/02/1970", "Female", "She/Her", "Nurse",
    )


def test_several_pairs_in_one_cell():
    flat = to_flat(extract("State: ND Zip: 63984 Pharmacy Phone Number: 555-0100"))
    assert flat == {"state": "ND", "zip": "63984", "pharmacy_phone_number": "555-0100"}


def test_colon_inside_value_is_not_a_label():
    assert to_flat(extract("Notes: see below: nothing urgent")) == {"notes": "see below: nothing urgent"}


def test_two_groups_on_one_line():
    flat = to_flat(extract("Gender: □M ☒F Marital Status: ☒Single □Married"))
    assert flat == {"gender": "F", "marital_status": "Single"}


def test_multi_select_and_prompt_on_previous_row():
    text = "<table><tr><td>Conditions (check all that apply)</td></tr><tr><td>☒Asthma □Cancer ☒Stroke</td></tr></table>"
    field = to_generic(extract(text))["fields"][0]
    assert (field["type"], field["value"]) == ("multi_choice", ["Asthma", "Stroke"])


def test_follow_up_glued_to_options_is_linked_to_its_question():
    out = to_generic(extract("Allergies? ☒Yes □No If yes, list allergies: penicillin"))
    question, detail = out["fields"]
    assert question["value"] == "Yes"
    assert (detail["key"], detail["value"], detail["follow_up_of"]) == ("allergies_details", "penicillin", "allergies")


def test_label_cell_followed_by_value_cell():
    assert to_flat(extract("<table><tr><td>Occupation</td><td>Chef</td></tr></table>")) == {"occupation": "Chef"}


def test_blank_write_in_lines_become_empty_values():
    assert to_flat(extract("Email: ________")) == {"email": ""}


def test_sections_and_statements():
    form = extract((FIXTURES / "intake_deepseek.html").read_text())
    assert form.sections == [
        "Patient Information", "Insurance Information (if applicable)", "Reason for Visit",
        "Lifestyle & Social History", "Pharmacy Information", "Consent & Signature",
    ]
    assert form.statements == ["I confirm that the information provided is accurate to the best of my knowledge."]


def test_missing_fields_get_empty_defaults():
    out = parse("Name: Jane Doe", SCHEMA)
    assert out["name"] == "Jane Doe"
    assert out["conditions"] == [] and out["dob"] == "" and out["smoker"] == ""
