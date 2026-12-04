"""Intake forms: tick boxes read from pixels, US and Indian date order, and the text fields around them.

tests/fixtures/intake_us.png is a US-layout intake form (DOB as MM/DD/YYYY, Zip, pronouns, a check-all
conditions row) of the kind in the project's original dataset; demo/data has six Indian-layout intake forms
with ground truth."""
import json

import cv2
import numpy as np
import pytest

from conftest import DEMO, ROOT, needs_tesseract
from mediscan.extract.documents import parse_intake
from mediscan.extract.engine import Engine
from mediscan.extract.tickboxes import _clean, find_boxes, mask_boxes
from mediscan.extract.validate import check
from mediscan.ocr import unlimited

US_FORM = ROOT / "tests" / "fixtures" / "intake_us.png"
TICK_KEYS = ["gender", "preferred_contact", "insurance_relationship", "treated_before", "conditions", "has_meds",
             "has_allergies", "has_surgery", "smoker", "alcohol", "drugs"]


# ---- finding boxes (no OCR) -------------------------------------------------------------------------

def drawn_page() -> tuple[np.ndarray, list[tuple[int, int, int, int]], set[int]]:
    """A white page with six 20-px boxes: empty, crossed, and ticked with a tick sticking out of the box, plus
    round letters and a bold O that must not count as boxes."""
    img = np.full((400, 1400, 3), 255, np.uint8)
    boxes, ticked = [], set()
    for i, style in enumerate(["empty", "cross", "tick", "empty", "cross", "tick"]):
        x, y = 100 + i * 200, 150
        cv2.rectangle(img, (x, y), (x + 20, y + 20), (40, 40, 40), 2)
        if style == "cross":
            cv2.line(img, (x + 4, y + 4), (x + 16, y + 16), (40, 40, 40), 2)
            cv2.line(img, (x + 16, y + 4), (x + 4, y + 16), (40, 40, 40), 2)
        if style == "tick":  # the long stroke leaves the box at the top right
            cv2.line(img, (x + 4, y + 11), (x + 9, y + 17), (40, 40, 40), 3)
            cv2.line(img, (x + 9, y + 17), (x + 27, y - 8), (40, 40, 40), 3)
        if style != "empty":
            ticked.add(i)
        boxes.append((x, y, x + 21, y + 21))
        cv2.putText(img, "Yes", (x + 30, y + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (40, 40, 40), 2)
    cv2.putText(img, "Do you smoke? o O 0 D 8", (100, 320), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (40, 40, 40), 2)
    cv2.putText(img, "FORM", (900, 330), cv2.FONT_HERSHEY_DUPLEX, 1.6, (40, 40, 40), 4)
    return img, boxes, ticked


def test_find_boxes_finds_every_box_and_nothing_else():
    img, want, _ = drawn_page()
    got = find_boxes(img)
    assert len(got) == len(want)
    for (gx0, gy0, gx1, gy1), (wx0, wy0, wx1, wy1) in zip(sorted(got), sorted(want)):
        assert abs(gx0 - wx0) <= 3 and abs(gy0 - wy0) <= 3 and abs(gx1 - wx1) <= 3 and abs(gy1 - wy1) <= 3


def test_ticked_boxes_have_ink():
    from mediscan.extract.image import ink_fraction
    from mediscan.extract.tickboxes import CHECK_THRESHOLD
    img, _, ticked = drawn_page()
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    got = sorted(find_boxes(img))
    assert {i for i, b in enumerate(got) if ink_fraction(gray, b) > CHECK_THRESHOLD} == ticked


def test_mask_paints_boxes_out():
    img, boxes, _ = drawn_page()
    masked = mask_boxes(img, boxes)
    x0, y0, x1, y1 = boxes[1]
    assert masked[y0:y1, x0:x1].min() == 255
    assert img[y0:y1, x0:x1].min() < 100  # the original is untouched


@pytest.mark.parametrize("raw, want", [("☒ Yes", "Yes"), ("[x] No", "No"), ("“Yes", "Yes"), ("No _", "No"),
                                       ("X-ray", "X-ray"), ("Other", "Other")])
def test_option_text_cleanup(raw, want):
    assert _clean(raw) == want


# ---- dates and text fields ----------------------------------------------------------------------------

def test_month_first_dates_are_stored_day_first():
    assert check("date_mdy", "10/04/1961") == ("04/10/1961", True)
    assert check("date_mdy", "02/22/2026") == ("22/02/2026", True)
    assert check("date_mdy", "13/01/2020")[1] is False  # no 13th month
    assert check("date", "17/01/1955") == ("17/01/1955", True)


def text_page(text: str):
    return unlimited.parse(text, 1200, 1600)  # plain text: one OCR line per row


def test_us_layout_text_fields():
    p = parse_intake(text_page(
        "Name: Brian Schultz\n"
        "DOB (MM/DD/YYYY): 10/04/1961\n"
        "State: MP Zip: 87815 Email: ebony82@example.com\n"
        "Emergency Contact Name: Anne Robertson Phone: 001-929-468-2924\n"
        "Duration: 2 days Have you been treated for this before? Yes No\n"
        "Signature: Brian Schultz Date: 02/22/2026\n"))
    f = {k: v["value"] for k, v in p.fields.items()}
    assert f["dob"] == "04/10/1961" and f["signature_date"] == "22/02/2026"
    assert f["state"] == "MP" and f["pin"] == "87815"
    assert f["duration"] == "2 days"
    assert f["emergency_contact_phone"] == "001-929-468-2924"


def test_indian_layout_dates_stay_day_first():
    p = parse_intake(text_page("DOB (DD/MM/YYYY): 07/01/1955\nPIN Code: 160017\nSignature: A Date: 07/01/2026\n"))
    assert p.fields["dob"]["value"] == "07/01/1955" and p.fields["pin"]["value"] == "160017"


# ---- whole forms through the engine (Tesseract) ---------------------------------------------------------

@needs_tesseract
def test_us_intake_form_reads_completely():
    r = Engine(ocr="tesseract").process(US_FORM.read_bytes(), "intake_us.png")
    f = {k: v["value"] for k, v in r.fields.items()}
    assert r.doc_type == "intake"
    assert {k: f[k] for k in ("name", "dob", "state", "pin", "duration", "emergency_contact_phone", "allergies",
                              "signature_date")} == {
        "name": "Brian Schultz", "dob": "04/10/1961", "state": "MP", "pin": "87815", "duration": "2 days",
        "emergency_contact_phone": "001-929-468-2924x59094", "allergies": "Latex", "signature_date": "22/02/2026"}
    assert {k: f[k] for k in ("gender", "pronouns", "preferred_contact", "insurance_relationship", "treated_before",
                              "conditions", "has_meds", "has_allergies", "has_surgery", "smoker", "alcohol", "drugs",
                              "access_barriers")} == {
        "gender": "Other", "pronouns": "They/Them", "preferred_contact": "Phone", "insurance_relationship": "Other",
        "treated_before": "No", "conditions": ["Hypertension", "Stroke"], "has_meds": "No", "has_allergies": "Yes",
        "has_surgery": "No", "smoker": "No", "alcohol": "Yes", "drugs": "Yes", "access_barriers": "No"}
    assert r.fields["conditions"]["options"][1]["checked"]  # boxes are kept for the review screen
    assert r.needs_review == []


@needs_tesseract
@pytest.mark.parametrize("n", range(1, 7))
def test_demo_intake_tick_boxes_match_truth(n):
    truth = json.loads((DEMO / "clinical" / "truth" / f"P00{n}_intake_1.json").read_text())["fields"]
    r = Engine(ocr="tesseract").process((DEMO / "clinical" / f"P00{n}_intake_1.jpg").read_bytes(), "intake.jpg")
    for key in TICK_KEYS:
        want, got = truth[key], r.fields[key]["value"]
        if isinstance(want, list):
            want, got = sorted(want), sorted(got)
        assert got == want, key
