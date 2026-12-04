"""The optional BioClinicalBERT term check. It runs on this computer only: these tests use a stand-in scorer,
plus the real model where it is installed (with the network blocked, to show nothing leaves the device)."""
import socket

import pytest

from mediscan.extract.clinical_bert import ClinicalBert, split_terms
from mediscan.extract.engine import REVIEW_THRESHOLD


# ---- BioClinicalBERT ------------------------------------------------------------------------------------

def fake_scorer(term: str, kind: str) -> float:
    """Pretend model: real words score high, words with OCR digit swaps score low."""
    return -9.0 if any(c.isdigit() for c in term) or term.lower().endswith("xq") else -1.0


@pytest.mark.parametrize("value, terms", [
    ("Tab. Metformin 500mg BD, Amlodipine 5 mg", ["Metformin", "Amlodipine"]),
    ("No known allergies", []), ("‘None ‘known", []), ("Penicillin; sulpha drugs", ["Penicillin", "sulpha drugs"]),
    ("‘Cetirizine Smg OD xSd", ["Cetirizine"]), ("Paracetamol syrup Sml SOS", ["Paracetamol"]),
    ("Community Acquired Pneumonia (Right Lower Lobe)", ["Community Acquired Pneumonia"])])
def test_terms_are_split_from_doses(value, terms):
    assert split_terms(value) == terms


def test_unrecognised_term_lowers_confidence():
    bert = ClinicalBert(scorer=fake_scorer)
    fields = {"allergies": {"value": "Penicillin, Sulfonamixq", "conf": 0.93},
              "medications": {"value": "Metformin 500mg", "conf": 0.95},
              "complaint": {"value": "Fevxq", "conf": 0.9}}  # not a term field: left alone
    summary = bert.validate(fields)
    assert summary["flagged_fields"] == ["allergies"]
    assert fields["allergies"]["conf"] < REVIEW_THRESHOLD and "Sulfonamixq" in fields["allergies"]["note"]
    assert fields["allergies"]["term_check"][0] == {"term": "Penicillin", "recognised": True, "by": "dictionary"}
    assert fields["medications"]["conf"] == 0.95 and fields["complaint"]["conf"] == 0.9


def test_dictionary_terms_skip_the_model():
    calls = []
    bert = ClinicalBert(scorer=lambda t, k: calls.append(t) or -1.0)
    assert bert.check_term("Ecosprin", "drug") == {"term": "Ecosprin", "recognised": True, "by": "dictionary"}
    assert bert.check_term("Heart Failure with reduced", "condition")["by"] == "dictionary"  # all words known
    assert calls == []
    assert bert.check_term("Rosuvastat1n", "drug", (frozenset(), frozenset()))["recognised"] is True  # fake scores -1.0: above the bar


# The measurement BAR rests on: real BioClinicalBERT, run only where torch, transformers and the downloaded
# model are available (pip install -r requirements-ai.txt; first run downloads ~440 MB).
CLEAN = {"drug": ["Metformin", "Amlodipine", "Rosuvastatin", "Pantoprazole", "Clopidogrel", "Azithromycin"],
         "allergen": ["Penicillin", "Sulfonamides", "Peanuts", "Latex", "Aspirin", "Shellfish"],
         "condition": ["Hypertension", "Asthma", "Hypothyroidism", "Atrial Fibrillation", "Migraine", "Psoriasis"]}
GARBLED = {"drug": ["Metf0rmin", "Amlodipne", "Rosuvastat1n", "Pantoprazo1e", "Clopidogre1", "Azithrornycin"],
           "allergen": ["Penici1lin", "Sulfonarnides", "Peanutz", "Lqtex", "Asp1rin", "Shel1fish"],
           "condition": ["Hypertensi0n", "Asthrna", "Hypothyroidisn", "Atrial Fibri1lation", "Migrane", "Psoriasls"]}


def _bert_available() -> bool:
    try:
        import torch  # noqa: F401
        from huggingface_hub import try_to_load_from_cache
        return isinstance(try_to_load_from_cache("emilyalsentzer/Bio_ClinicalBERT", "config.json"), str)
    except Exception:
        return False


@pytest.mark.skipif(not _bert_available(), reason="BioClinicalBERT (torch + transformers + model) not installed")
def test_real_bioclinicalbert_separates_clean_from_garbled_terms():
    bert = ClinicalBert()
    for kind in CLEAN:
        for t in CLEAN[kind]:
            assert bert.check_term(t, kind, (frozenset(), frozenset()))["recognised"], t
        for t in GARBLED[kind]:
            assert not bert.check_term(t, kind, (frozenset(), frozenset()))["recognised"], t


@pytest.mark.skipif(not _bert_available(), reason="BioClinicalBERT (torch + transformers + model) not installed")
def test_bioclinicalbert_works_with_the_network_blocked(monkeypatch):
    def no_network(*a, **k):
        raise AssertionError("BioClinicalBERT tried to use the network")
    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    bert = ClinicalBert()
    assert bert.check_term("Penici1lin", "allergen", (frozenset(), frozenset()))["recognised"] is False
    assert bert.check_term("Penicillin", "allergen", (frozenset(), frozenset()))["recognised"] is True


def test_missing_model_says_how_to_get_it():
    pytest.importorskip("transformers")
    bert = ClinicalBert(model="/nonexistent/bioclinicalbert")
    with pytest.raises(RuntimeError, match="fetch_models.py"):
        bert.score("Aspirin", "drug")
