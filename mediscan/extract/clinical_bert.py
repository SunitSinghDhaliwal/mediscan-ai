"""Optional BioClinicalBERT check of medical terms (drug names, allergens, diagnoses).

Off by default (MEDISCAN_CLINICAL_BERT=true turns it on; needs `pip install -r requirements-ai.txt`). It runs
entirely on this computer: the model (emilyalsentzer/Bio_ClinicalBERT, about 440 MB) is downloaded once with
`python scripts/fetch_models.py`, and after that it is loaded from local files only - the app makes no network
request and no patient data leaves the device. The dictionary check in validate.snap() always runs; this adds
a language-model opinion for terms the dictionary doesn't know.

Terms already in the medical dictionary pass without the model (most Indian brand names are unknown to
BioClinicalBERT, so it must not judge them). Any other term is placed in a short clinical sentence ("The
patient is allergic to ___.") and each of its word pieces is masked in turn; the term's score is the
log-probability of its least likely piece. Real terms score near 0; OCR garble ("Penici1lin", "Asthrna") has at
least one piece the model finds very unlikely. A term scoring below BAR marks its field "not a recognised
clinical term" and lowers its confidence under the review threshold.

BAR was set from a measurement on 18 clean and 18 OCR-garbled terms (tests/test_ai_layers.py, CLEAN and
GARBLED): clean terms scored -4.9 at worst ("Latex"), garbled ones -7.9 at best ("Sulfonarnides"); -6.5
sits between. The average over pieces separated them less well (-2.5 clean vs -1.8 garbled overlapped).
About 65 ms per term on a laptop CPU.
"""
from __future__ import annotations

import logging
import os
import re
import time
from functools import lru_cache

log = logging.getLogger("mediscan.bert")

MODEL = "emilyalsentzer/Bio_ClinicalBERT"
TEMPLATES = {
    "drug": "The patient was started on {} tablets.",
    "allergen": "The patient is allergic to {}.",
    "condition": "The patient has a history of {}.",
}
# extracted field -> what kind of term it holds
FIELD_KINDS = {
    "medications": "drug", "allergies": "allergen", "past_history": "condition", "diagnosis": "condition",
    "primary_diagnosis": "condition", "impression_other": "condition",
    **{f"allergies.{i}": "allergen" for i in range(1, 10)}, **{f"prescriptions.{i}": "drug" for i in range(1, 10)},
    **{f"diagnoses.{i}": "condition" for i in range(1, 10)},
}
DOSE_WORDS = {"tab", "tabs", "tablet", "tablets", "cap", "caps", "capsule", "syp", "syrup", "inj", "injection",
              "inhaler", "puff", "puffs", "drops", "cream", "ointment", "gel", "neb", "mg", "ml", "mcg",
              "od", "bd", "bid", "tds", "tid", "qid", "hs", "sos", "prn", "stat", "daily", "x5d", "x10d"}
SKIP = {"none", "nil", "no", "nka", "nkda", "no known allergies", "no known drug allergies", "none known", "none reported", "n/a", "na", "-"}
BAR = -6.5  # log-probability of a term's least likely word piece; see the module docstring
CONF_IF_UNRECOGNISED = 0.7  # below the 0.80 review threshold


DOSE_RE = re.compile(r"^(?:[\dSsOoIl.]{1,4}(?:mg|mcg|ml|mi|me|g)|x\w{1,3}d|\d.*)$", re.I)  # 5mg / Smg / x10d / 1-0-1


def _word(w: str) -> str:
    return re.sub(r"^[^\w]+|[^\w]+$", "", w)  # OCR adds quotes, dashes and dots around words


def split_terms(value: str) -> list[str]:
    """'Tab. Metformin 500mg BD, Amlodipine 5 mg' -> ['Metformin', 'Amlodipine']: one term per comma/semicolon
    part, without doses, forms (tab, syrup), frequencies, OCR quote marks or anything after a bracket."""
    out = []
    for part in re.split(r"[,;/\n]| and ", value):
        part = part.split("(")[0]
        if " ".join(_word(w) for w in part.split()).lower().strip() in SKIP:
            continue
        words = [_word(w) for w in part.split()]
        words = [w for w in words if re.search(r"[A-Za-z]{3,}", w) and not DOSE_RE.match(w)
                 and w.lower() not in DOSE_WORDS]
        term = " ".join(words[:5])
        if term and term.lower() not in SKIP:
            out.append(term)
    return out


@lru_cache
def dictionary() -> tuple[frozenset[str], frozenset[str]]:
    """(known terms, known words), lower-case, from the medical dictionary in mediscan.clinical.vocab."""
    from ..clinical import vocab

    entries = vocab.drugs() + vocab.allergens() + vocab.conditions() + vocab.complaints()
    terms = {e.lower() for e in entries} | {t.lower() for e in entries for t in split_terms(e)}
    words = {w.lower() for t in terms for w in t.split() if len(w) >= 3}
    return frozenset(terms), frozenset(words)


class ClinicalBert:
    def __init__(self, model: str = MODEL, device: str = "cpu", scorer=None):
        """scorer(term, kind) -> float can be injected (tests); otherwise the model is loaded on first use."""
        self.model_name, self.device = model, device
        self._scorer = scorer
        self._tok = self._model = None

    # ---- model -------------------------------------------------------------------------------------
    def _load(self):
        if self._model is None:
            # never touch the network: no update checks, no telemetry, local files only
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
            os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
            import torch  # noqa: F401  (optional dependency)
            from transformers import AutoModelForMaskedLM, AutoTokenizer

            t0 = time.perf_counter()
            try:
                self._tok = AutoTokenizer.from_pretrained(self.model_name, local_files_only=True)
                self._model = AutoModelForMaskedLM.from_pretrained(self.model_name, local_files_only=True)
            except OSError as e:
                raise RuntimeError(f"BioClinicalBERT isn't on this computer yet ({self.model_name}). Download it "
                                   "once with: python scripts/fetch_models.py") from e
            self._model = self._model.to(self.device).eval()
            log.info("BioClinicalBERT loaded in %.1fs", time.perf_counter() - t0)

    def _pll(self, term: str, kind: str, judge: tuple[str, ...] = ()) -> float:
        """Log-probability of the least likely word piece of the term (or of the words in `judge` only, read
        in the context of the whole term), each piece predicted with itself masked."""
        import torch

        self._load()
        sentence = TEMPLATES[kind].format(term)
        start = sentence.index(term)
        spans, at = [], start
        for w in term.split(" "):
            if not judge or w in judge:
                spans.append((at, at + len(w)))
            at += len(w) + 1
        enc = self._tok(sentence, return_offsets_mapping=True, return_tensors="pt")
        ids, offs = enc["input_ids"][0], enc["offset_mapping"][0].tolist()
        pos = [i for i, (a, b) in enumerate(offs) if b > a and any(a >= x and b <= y for x, y in spans)]
        if not pos:
            return 0.0
        batch = ids.repeat(len(pos), 1)
        for row, i in enumerate(pos):
            batch[row, i] = self._tok.mask_token_id
        with torch.no_grad():
            logits = self._model(input_ids=batch.to(self.device),
                                 attention_mask=enc["attention_mask"].repeat(len(pos), 1).to(self.device)).logits
        logp = torch.log_softmax(logits, dim=-1)
        return float(min(logp[row, i, ids[i]] for row, i in enumerate(pos)))

    def score(self, term: str, kind: str, judge: tuple[str, ...] = ()) -> float:
        return self._cached(term.strip(), kind, judge)

    @lru_cache(maxsize=4096)  # noqa: B019 - one instance per process
    def _cached(self, term: str, kind: str, judge: tuple[str, ...]) -> float:
        return self._scorer(" ".join(judge) or term, kind) if self._scorer else self._pll(term, kind, judge)

    # ---- the check ------------------------------------------------------------------------------------
    def check_term(self, term: str, kind: str, known: tuple[frozenset, frozenset] | None = None) -> dict:
        """Dictionary first: a known term, or a phrase made only of dictionary words, passes. Otherwise the model
        judges the words the dictionary doesn't know, in the context of the whole term."""
        terms, words = known if known is not None else dictionary()
        unknown = tuple(w for w in term.split(" ") if w.lower() not in words)
        if term.lower() in terms or not unknown:
            return {"term": term, "recognised": True, "by": "dictionary"}
        s = self.score(term, kind, unknown if len(unknown) < len(term.split(" ")) else ())
        return {"term": term, "recognised": s >= BAR, "score": round(s, 3), "by": "bioclinicalbert"}

    def validate(self, fields: dict[str, dict]) -> dict:
        """Checks every term field in place. Returns a summary: terms checked, terms not recognised, time."""
        t0 = time.perf_counter()
        known = dictionary()
        checked, flagged = 0, []
        for key, f in fields.items():
            kind = FIELD_KINDS.get(key)
            if not kind or not isinstance(f.get("value"), str) or not f["value"].strip():
                continue
            results = [self.check_term(t, kind, known) for t in split_terms(f["value"])]
            if not results:
                continue
            checked += len(results)
            f["term_check"] = results
            bad = [r["term"] for r in results if not r["recognised"]]
            if bad:
                f["conf"] = round(min(f.get("conf", 1.0), CONF_IF_UNRECOGNISED), 3)
                f["note"] = "Not a recognised clinical term: " + ", ".join(bad)
                flagged.append(key)
        return {"model": self.model_name, "terms": checked, "flagged_fields": flagged,
                "ms": int((time.perf_counter() - t0) * 1000)}
