"""The claim checker against the demo claims' ground truth (perfect reading, rules alone)."""
import json

import pytest

from conftest import DEMO, load_script
from mediscan.insurance.checker import check_claim

ec = load_script("eval/eval_claims.py")
CLAIMS = sorted((DEMO / "claims").glob("C*"))


def run_all_claims() -> dict[str, tuple[dict, dict]]:
    """Checks every demo claim in order, like the eval does (earlier bill numbers feed the duplicate check)."""
    seen_bills: set[str] = set()
    out = {}
    for cdir in CLAIMS:
        truth = json.loads((cdir / "truth.json").read_text())
        docs = [dict(ec.truth_doc(d), id=i + 1) for i, d in enumerate(truth["documents"])]
        res = check_claim(docs, other_bill_nos=set(seen_bills))
        seen_bills.add(str(next(d for d in docs if d["doc_type"] == "hospital_bill")["fields"]["bill_no"]["value"]))
        out[cdir.name] = (truth, res)
    return out


RESULTS = run_all_claims()


def flagged(res: dict) -> set[str]:
    return {c["id"] for c in res["checks"] if c["status"] != "pass" and c["id"] not in ec.IGNORE}


@pytest.mark.parametrize("cid", sorted(RESULTS))
def test_every_planted_problem_is_caught(cid):
    truth, res = RESULTS[cid]
    for problem in truth["problems"]:
        assert ec.DETECTS[problem](flagged(res)), f"{cid}: {problem} not caught; flags {sorted(flagged(res))}"


@pytest.mark.parametrize("cid", sorted(c for c, (t, _) in RESULTS.items() if not t["problems"]))
def test_clean_claims_pass(cid):
    _, res = RESULTS[cid]
    assert res["state"] == "ready" and res["score"] >= 70
    assert flagged(res) == set()


def test_missing_document_makes_claim_incomplete():
    truth, res = next((t, r) for t, r in RESULTS.values() if "missing_document" in t["problems"])
    assert res["state"] == "incomplete"
    assert f"doc_{truth['missing_document']}" in flagged(res)


def test_admissible_amount_never_exceeds_billed():
    for _, res in RESULTS.values():
        adm = res["admissible"]
        assert 0 <= adm["amount"] <= (adm["billed"] or 0) + 1


def test_claimed_more_than_billed_goes_to_a_person():
    _, res = next((t, r) for t, r in RESULTS.values() if "claimed_exceeds_billed" in t["problems"])
    assert res["state"] == "manual_review"
