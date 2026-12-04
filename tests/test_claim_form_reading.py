"""The IRDAI claim form as people fill it in: tick boxes read from pixels, digits written one per box, fixed-format
IDs (PAN, IFSC), both parts in one file; and pages that arrive sideways or upside down."""
from pathlib import Path

import cv2
import pytest

from conftest import ROOT, needs_tesseract
from mediscan.extract.documents import _box_date, _box_digits, _irdai_parts, _letters, _tidy, parse_claim_form
from mediscan.extract.engine import Engine, classify
from mediscan.extract.image import document_image, turn
from mediscan.extract.validate import check
from mediscan.ocr.base import Line, OcrPage, Word

CHECKS = ROOT / "checks" / "images"
needs_checks = pytest.mark.skipif(not CHECKS.is_dir(), reason="checks/ not built (python checks/make_checks.py)")


def page(text: str) -> OcrPage:
    lines = [Line([Word(t, (i * 60, n * 30, i * 60 + 50, n * 30 + 20), 0.9) for i, t in enumerate(row.split())])
             for n, row in enumerate(text.splitlines()) if row.strip()]
    return OcrPage(1600, 2400, lines, "tesseract")


def test_fixed_format_ids_are_repaired_by_position():
    assert check("pan", "VJKPB768SK") == ("VJKPB7685K", True)   # S among the digits is a 5
    assert check("pan", "0BCPS1234K") == ("OBCPS1234K", True)   # 0 among the letters is an O
    assert check("ifsc", "PUNBO313194") == ("PUNB0313194", True)  # the fifth character is always 0
    assert check("ifsc", "PUNB031319") == ("PUNB031319", False)   # too short: flagged, not invented
    assert check("pin", "160017") == ("160017", True)


def test_a_one_in_a_box_is_not_lost():
    assert _box_digits("} 6 00 1 7", (6,)) == "160017"
    assert _box_digits("1 6 0 0 1 7", (6,)) == "160017"
    assert _box_date("0 7 0] 26") == "07/01/2026"
    assert _box_date("| } 0} 26") == "11/01/2026"
    assert _box_date("07 01 26") == "07/01/2026"


def test_next_field_glued_to_a_value_is_cut():
    assert _tidy("PMC/19055g)PhoneN.7211295162") == "PMC/19055"
    assert _tidy("0 7 01 26. ag)") == "0 7 01 26."
    assert _tidy("HSP 30229 )") == "HSP 30229"


def test_digits_inside_names_are_letters():
    assert _letters("C1TYCARE HOSP1TAL") == "CITYCARE HOSPITAL"
    assert _letters("10th Cross") == "10th Cross"  # ordinals stay


def test_both_parts_in_one_file_are_read_as_both():
    text = ("CLAIM FORM - PART A\nTO BE FILLED IN BY THE INSURED\nDETAILS OF PRIMARY INSURED:\n"
            "a) Policy No: NB87325619\nd) Name : BANSAL SHALINI\n"
            "CLAIM FORM FOR HEALTH INSURANCE POLICIES - PART B\nTO BE FILLED IN BY THE HOSPITAL\n"
            "Please include the original preauthorization request form in lieu of PART A\nDETAILS OF HOSPITAL\n"
            "b) Hospital ID: HSP30229\nd) Name of the treating doctor: BHALLA SAMEER\n")
    p = page(text)
    assert [part for part, _ in _irdai_parts(p.lines)] == ["A", "B"]
    f = {k: v["value"] for k, v in parse_claim_form(p).fields.items()}
    assert f["part"] == "A+B"
    assert f["policy_no"] == "NB87325619" and f["insured_name"] == "Bansal Shalini"  # Part A
    assert f["hospital_id"] == "HSP30229" and f["doctor"] == "Bhalla Sameer"  # Part B


def test_opd_case_sheet_is_not_passed_off_as_a_prescription():
    assert classify(page("OPD CASE SHEET\nName: Senthil Tiwari\n03.09.2025 Pt c/o breathlessness"))[0] == "unknown"


@needs_tesseract
@needs_checks
@pytest.mark.parametrize("name, want", [
    ("claim_form_part_a.png", {"sex": "Female", "relationship": "Self", "occupation": "Self Employed",
                               "room_category": "Single occupancy", "hospitalization_due_to": "Illness",
                               "pin": "160017", "ifsc": "PUNB0313194", "city": "Chandigarh",
                               "admission_date": "07/01/2026", "claimed_amount": 33426.0}),
    ("claim_form_part_b.jpg", {"network": "Network", "sex": "Female", "admission_type": "Emergency",
                               "discharge_status": "Discharge to home", "doctor_reg": "PMC/19055"}),
])
def test_claim_form_tick_boxes_and_boxed_values(name, want):
    r = Engine(ocr="tesseract").process((CHECKS / name).read_bytes(), name)
    for k, v in want.items():
        assert r.fields[k]["value"] == v, k
    docs = r.fields["documents"]["value"]
    assert "Hospital Discharge summary".lower() in [d.lower() for d in docs]
    assert not any(o["checked"] for o in r.fields["documents"]["options"] if "ECG" == o["option"])


@needs_tesseract
@needs_checks
def test_both_parts_pdf_keeps_part_a_and_the_amount_claimed():
    r = Engine(ocr="tesseract").process((CHECKS / "claim_form_both_parts.pdf").read_bytes(), "both.pdf")
    f = {k: v["value"] for k, v in r.fields.items()}
    assert f["part"] == "A+B"
    assert f["claimed_amount"] == 33426.0 and f["icd10"] == "A90" and f["relationship"] == "Self"


@needs_tesseract
@needs_checks
@pytest.mark.parametrize("k", [1, 2, 3])
def test_sideways_and_upside_down_pages_are_turned_upright(k):
    src = CHECKS / "discharge_summary.jpg"
    img = turn(cv2.imread(str(src)), 4 - k)  # the page as it would arrive: turned the other way
    data = cv2.imencode(".jpg", img)[1].tobytes()
    r = Engine(ocr="tesseract").process(data, "turned.jpg")
    assert r.doc_type == "discharge_summary"
    assert r.rotations == [k]
    shown = document_image(data, r.rotations)  # what the review screen shows: upright, boxes line up
    assert shown.shape[:2] == (r.height, r.width)


@needs_tesseract
@needs_checks
def test_upright_pages_are_not_turned():
    for name in ("prescription.png", "consent_form.png"):
        r = Engine(ocr="tesseract").process((CHECKS / name).read_bytes(), name)
        assert r.rotations == [], name
