"""Official formats: IRDAI claim form (Part A + B), IMC Regulations 2002 Appendix 2 certificate, MCP card.
The printed wording is checked against the originals, and the app's claim parser reads both parts."""
import random

import pytest

from mediscan.extract.documents import parse_claim_form
from mediscan.ocr.base import Line, OcrPage, Word
from mediscan.ocr.tesseract import merge_rows
from mediscan.synth import official
from mediscan.synth.insurance import make_claim
from mediscan.synth.textlog import lines, reading_text


def text(holder) -> str:
    """The page's transcription with line breaks as spaces (prose wraps)."""
    return " ".join(reading_text(lines(holder.d.spans)).split())


def perfect_reading(holder) -> OcrPage:
    """Every recorded word, merged into rows the way the Tesseract adapter does."""
    words = []
    for sp in holder.d.spans:
        x0, y0, x1, y1 = sp["bbox"]
        toks = sp["text"].split()
        step = (x1 - x0) / max(1, len(toks))
        words += [Line([Word(t, (x0 + i * step, y0, x0 + (i + 1) * step, y1), 0.95)]) for i, t in enumerate(toks)]
    return OcrPage(holder.img.width, holder.img.height, merge_rows(words), "truth")


def words(s) -> list[str]:
    return sorted(str(s or "").lower().split())


@pytest.fixture(scope="module", params=[3, 11, 21, 40])
def claim(request):
    return make_claim(101, random.Random(request.param), 0, [])


def test_claim_form_is_two_pages_with_the_irdai_sections(claim):
    pages = [(p, t) for k, p, t in claim.docs if k == "claim_form"]
    assert [t["part"] for _, t in pages] == ["A", "B"]
    a, b = (text(p) for p, _ in pages)
    for head in ("TO BE FILLED IN BY THE INSURED", "DETAILS OF PRIMARY INSURED:", "DETAILS OF INSURANCE HISTORY:",
                 "DETAILS OF INSURED PERSON HOSPITALIZED:", "DETAILS OF HOSPITALIZATION:", "DETAILS OF CLAIM:",
                 "DETAILS OF BILLS ENCLOSED:", "DETAILS OF PRIMARY INSURED'S BANK ACCOUNT:",
                 "The issue of this Form is not to be taken as an admission of liability"):
        assert head in a, head
    for head in ("TO BE FILLED IN BY THE HOSPITAL", "DETAILS OF HOSPITAL", "DETAILS OF THE PATIENT ADMITTED",
                 "DETAILS OF AILMENT DIAGNOSED (PRIMARY)", "CLAIM DOCUMENTS SUBMITTED - CHECK LIST",
                 "ADDITIONAL DETAILS IN CASE OF NON NETWORK HOSPITAL", "DECLARATION BY THE HOSPITAL"):
        assert head in b, head
    assert [p.ignore for p, _ in pages] == [[f"SECTION {x}" for x in "ABCDEFG"], [f"SECTION {x}" for x in "ABCDEF"]]


def test_app_reads_both_parts_of_the_claim_form(claim):
    (pa, ta), (pb, tb) = [(p, t) for k, p, t in claim.docs if k == "claim_form"]
    a = {k: v["value"] for k, v in parse_claim_form(perfect_reading(pa)).fields.items()}
    b = {k: v["value"] for k, v in parse_claim_form(perfect_reading(pb)).fields.items()}
    d = lambda iso: "/".join(reversed(iso.split("-")))  # noqa: E731
    assert a["part"] == "A" and b["part"] == "B"
    assert a["policy_no"] == ta["policy_no"]
    assert words(a["patient_name"]) == words(ta["patient_name"]) == words(b["patient_name"])
    assert a["admission_date"] == b["admission_date"] == d(ta["admission_date"])
    assert a["discharge_date"] == d(ta["discharge_date"])
    assert a["claimed_amount"] == b["claimed_amount"] == ta["claimed_amount"]
    assert a["billed_amount"] == ta["billed_amount"]
    assert b["icd10"] == tb["icd10"] and b["diagnosis"] == tb["diagnosis"]
    assert b["ip_no"] == tb["ip_no"] and b["doctor_reg"] == tb["doctor_reg"]


def test_medical_certificate_prints_appendix_2():
    for seed in range(12):
        sh, t = official.medical_certificate(random.Random(seed))
        s = text(sh)
        for printed in ("Signature of patient or thumb impression", official.APPX2_APPLICANT, "Identification marks:",
                        "after careful examination of the case certify hereby that",
                        "whose signature is given above is suffering from",
                        "and I consider that a period of absence from duty of",
                        "is absolutely necessary for the restoration of his health.",
                        "on restoration of health is now fit to join service.", "Signature of Medical attendant.",
                        "Registration No.", "(Medical Council of India/State", "Note:-"):
            assert printed in s, (seed, printed)
        assert t["identification_marks"] and t["identification_marks"][0] in s  # regulation 1.3.3
        assert t["address"] in s
        if t["kind"] != "fitness":
            assert t["illness"] in s and t["absence"] in s


def test_mcp_card_pages():
    import datetime as dt
    rng = random.Random(4)
    today = dt.date(2026, 3, 1)
    fam = official._family(rng, today)
    sh, t = official.mcp_identification(rng, False, fam)
    s = text(sh)
    for printed in ("MOTHER AND CHILD", "PROTECTION CARD", "FAMILY IDENTIFICATION", "PREGNANCY RECORD", "BIRTH RECORD",
                    "INSTITUTIONAL IDENTIFICATION", "MCTS/RCH ID", "Expected date of delivery", "Ambulance Toll Free Number:-"):
        assert printed in s, printed
    assert t["rch_id"] in s and t["mother"] in s
    sh, t = official.mcp_immunization(rng, False, fam, today, 1)
    s = text(sh)
    for printed in ("BIRTH", "1½ MONTHS", "9 MONTHS", "OPV-0", "Penta-3", "IPV-2", "Vitamin", "A-1", "DATE GIVEN (mm/dd/yyyy):",
                    "Neonatal Care", "Danger signs:"):
        assert printed in s, printed
    assert t["given"] and all(dt.date.fromisoformat(g["date"]) <= today for g in t["given"])
    sh, t = official.mcp_immunization(rng, False, fam, today, 2)
    s = text(sh)
    for printed in ("16-24 MONTHS", "DPT", "Booster-1", "SIA / OTHER", "VITAMIN A", "Vit-A 9",
                    "MISSED DOSE TRACKING", "FOUR KEY MESSAGES ON IMMUNIZATION"):
        assert printed in s, printed
