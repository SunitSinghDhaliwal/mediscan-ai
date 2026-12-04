"""Reading the official formats: Appendix 2 medical certificate, MCP vaccination card, and the character-box fields
of the IRDAI claim form (box walls removed before Tesseract). Perfect readings test the parsers; the checks/ images
test the whole engine with Tesseract."""
import datetime as dt
import random
from pathlib import Path

import cv2
import numpy as np
import pytest

from conftest import ROOT, needs_tesseract
from mediscan.extract.documents import parse_certificate, parse_vaccination_card
from mediscan.extract.engine import Engine, classify
from mediscan.extract.image import remove_rules
from mediscan.extract.validate import check
from mediscan.ocr import unlimited
from mediscan.synth import official
from test_official_forms import perfect_reading

CHECKS = ROOT / "checks" / "images"
D = lambda iso: dt.date.fromisoformat(iso).strftime("%d/%m/%Y")  # noqa: E731


def low(s) -> str:
    return " ".join(str(s or "").lower().split())


@pytest.mark.parametrize("seed", range(12))
def test_certificate_fields(seed):
    holder, t = official.medical_certificate(random.Random(seed))
    f = {k: v["value"] for k, v in parse_certificate(perfect_reading(holder)).fields.items()}
    for k in ("certificate_no", "doctor", "registration_no", "place", "patient_name", "address"):
        assert low(f.get(k)) == low(t[k]), k
    assert f["date"] == D(t["date"]) and low(f["council"]) == low(t["council_state"])
    assert f["fit_to_join"] == ("Yes" if t["fit_to_join"] else "No")
    assert low(f["identification_marks"]) == low("; ".join(t["identification_marks"]))
    if "illness" in t:
        assert low(f["illness"]) == low(t["illness"]) and low(f["absence"]) == low(t["absence"])
        assert f["leave_from"] == D(t["leave_from"])
    else:
        assert "illness" not in f and f["certificate_type"] == "Fitness"


def cards(layout: str, n: int):
    out, seed = [], 0
    while len(out) < n:
        holder, t = official.vaccination_card(random.Random(seed))
        if t["layout"] == layout:
            out.append((holder, t))
        seed += 1
    return out


def test_vaccination_card_identification_page():
    for holder, t in cards("mcp_identification", 4):
        f = {k: v["value"] for k, v in parse_vaccination_card(perfect_reading(holder)).fields.items()}
        assert f["card_page"] == "Identification"
        for k, tk in (("mother_name", "mother"), ("father_name", "father"), ("child_name", "child_name"),
                      ("mother_mobile", "mother_mobile"), ("rch_id", "rch_id"), ("child_rch_id", "child_rch_id"),
                      ("account_no", "account_no"), ("ifsc", "ifsc"), ("asha", "asha"), ("anm", "anm"),
                      ("awc_reg_no", "awc_reg_no"), ("subcentre_reg_no", "subcentre_reg_no")):
            assert low(f.get(k)) == low(t[tk]), k
        assert f["dob"] == D(t["dob"]) and f["lmp"] == D(t["lmp"]) and f["edd"] == D(t["edd"])


@pytest.mark.parametrize("layout", ["mcp_immunization_year1", "mcp_immunization_year2"])
def test_vaccination_card_immunisation_grid(layout):
    for holder, t in cards(layout, 4):
        p = parse_vaccination_card(perfect_reading(holder))
        got = {(v["vaccine"], v["date"]) for v in p.tables["vaccinations"]}
        want = {(g["vaccine"], D(g["date"])) for g in t["given"] if g["vaccine"] != "OPV (Pulse Polio)"}
        assert got == want  # every dose given, and nothing from the missed-dose table
        if want:
            assert p.fields["vaccines_given"]["value"].count(";") == len(want) - 1


def page(text: str):
    return unlimited.parse(text, 1200, 1600)


@pytest.mark.parametrize("text, want", [
    ("Dr. A Rao, MBBS\nMEDICAL CERTIFICATE\nTo be filled in by the applicant in the presence of the Government "
     "Medical Attendant", "medical_certificate"),
    ("FORM OF CERTIFICATE RECOMMENDED FOR LEAVE OR EXTENSION", "medical_certificate"),
    ("MINISTRY OF HEALTH AND FAMILY WELFARE\nMOTHER AND CHILD\nPROTECTION CARD\nMCTS/RCH ID 1234", "vaccination_card"),
    ("BIRTH 1½ MONTHS\nNext Vaccination Date:\nDATE GIVEN (mm/dd/yyyy):", "vaccination_card"),
    ("CLAIM FORM - PART A\nTO BE FILLED IN BY THE INSURED", "claim_form"),
    ("Dear Dr. Mehta, I am referring Mr. X\nTo be filled in by the applicant", "unknown"),
])
def test_classifier(text, want):
    assert classify(page(text))[0] == want


def test_named_month_dates():
    assert check("date", "20 Nov 2025") == ("20/11/2025", True)
    assert check("date", "05-Feb-2024") == ("05/02/2024", True)


def test_box_walls_are_removed_but_letters_kept():
    """A row of character boxes with a letter in some: the walls go, the letters stay."""
    img = np.full((120, 700, 3), 255, np.uint8)
    for i in range(20):
        cv2.rectangle(img, (40 + i * 30, 40), (70 + i * 30, 76), (0, 0, 0), 2)
    for i, ch in enumerate("BANSAL"):
        cv2.putText(img, ch, (46 + i * 30, 68), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (30, 30, 30), 2)
    out = remove_rules(img)
    walls = out[48:68, [40 + i * 30 for i in range(7, 20)]]  # walls between empty boxes, away from the letters
    assert walls.min() > 200
    assert (out[45:72, 46:220] < 120).sum() > 200  # the letters are still there


@needs_tesseract
@pytest.mark.skipif(not CHECKS.is_dir(), reason="checks/ not built (python checks/make_checks.py)")
@pytest.mark.parametrize("name, want, fields", [
    ("claim_form_part_a", "claim_form", {"insured_name": "Bansal Shalini", "state": "Chandigarh"}),
    ("medical_certificate", "medical_certificate", {"patient_name": "Sanjay Gill", "certificate_no": "MC/2025/425"}),
    ("vaccination_card", "vaccination_card", {"mother_name": "Rekha Bora", "child_name": "Lalremruati Bora"}),
])
def test_official_forms_through_the_engine(name, want, fields):
    f = next(p for p in CHECKS.iterdir() if p.stem == name)
    r = Engine(ocr="tesseract").process(f.read_bytes(), f.name)
    assert r.doc_type == want
    for k, v in fields.items():
        assert r.fields[k]["value"] == v, k
