"""Text normalisation and scoring for comparing OCR engines on the benchmark set (eval/ocr_bench.py).

Engines format output differently: Unlimited-OCR returns layout tags, Markdown and HTML tables, while
PaddleOCR and Tesseract return plain lines. Everything is reduced to the same token stream before scoring:
Unicode NFKC, lower case, split on whitespace, punctuation and symbols stripped from the ends of each token
(so "Name:" == "name", "(aspirin)" == "aspirin", but "140/90", "5.6" and "1-0-1" stay whole).
"""
from __future__ import annotations

import html
import re
import unicodedata
from collections import Counter

from rapidfuzz.distance import Levenshtein

_EDGE = lambda ch: unicodedata.category(ch)[0] in "PS"  # noqa: E731


def tokens(s: str) -> list[str]:
    s = unicodedata.normalize("NFKC", s).lower()
    s = s.replace("’", "'").replace("‘", "'").replace("–", "-").replace("—", "-")
    out = []
    for t in s.split():
        a, b = 0, len(t)
        while a < b and _EDGE(t[a]):
            a += 1
        while b > a and _EDGE(t[b - 1]):
            b -= 1
        t = t[a:b]
        if t and any(ch.isalnum() for ch in t):
            out.append(t)
    return out


def norm(s: str) -> str:
    return " ".join(tokens(s))


def contains(hay_norm: str, needle: str) -> bool:
    """Whole-token containment of a normalised needle in a normalised haystack."""
    n = norm(needle)
    return bool(n) and f" {n} " in f" {hay_norm} "


def is_deva(s: str) -> bool:
    return any("ऀ" <= ch <= "ॿ" for ch in s)


def has_digit(s: str) -> bool:
    return any(ch.isdigit() for ch in s)


# ---- engine output -> plain text ----------------------------------------------------------------------
DET = re.compile(r"<\|det\|>.*?<\|/det\|>", re.S)
REF = re.compile(r"<\|ref\|>.*?<\|/ref\|>", re.S)
SPECIAL = re.compile(r"<\|[^|>]{1,30}\|>")


def clean_markup(text: str) -> str:
    """Unlimited-OCR / any Markdown+HTML output -> plain text with one row per line, cells space-separated."""
    t = DET.sub("\n", text)
    t = REF.sub(" ", t)
    t = SPECIAL.sub(" ", t)
    t = re.sub(r"</t[dh]\s*>", " ", t, flags=re.I)
    t = re.sub(r"<br\s*/?>|</tr\s*>|</p\s*>|</div\s*>|</h\d\s*>|</li\s*>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>\n]{1,200}>", " ", t)
    t = html.unescape(t)
    t = re.sub(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$", "", t, flags=re.M)  # md table rule rows
    t = t.replace("|", " ")
    t = re.sub(r"^\s{0,3}#{1,6}\s+", "", t, flags=re.M)
    t = re.sub(r"(\*\*|__|\$\$?|\\\(|\\\))", " ", t)
    return t


# ---- per-page scores -----------------------------------------------------------------------------------
def runaway(hyp: str, ref_chars: int) -> bool:
    """Repetition loop / hallucination: far longer than the page, or one 6-gram repeated many times."""
    toks = tokens(hyp)
    if len(hyp) > 3 * ref_chars + 400:
        return True
    grams = Counter(tuple(toks[i:i + 6]) for i in range(max(0, len(toks) - 5)))
    return bool(grams) and grams.most_common(1)[0][1] >= 8


def score_page(truth: dict, hyp_text: str, ignore: list[str] | None = None) -> dict:
    """truth: a benchmark truth file. hyp_text: the engine's plain text. Returns raw counts (summed later)
    and per-page rates."""
    ref_tokens, hand_flags = [], []
    for ln in truth["lines"]:
        flags = ln.get("hand") or [0] * len(ln["text"].split())
        for w, h in zip(ln["text"].split(), flags):
            for t in tokens(w):
                ref_tokens.append(t)
                hand_flags.append(h)
    hyp_tokens = tokens(hyp_text)
    rc, hc = Counter(ref_tokens), Counter(hyp_tokens)
    for t in (t for s in (ignore or []) for t in tokens(s)):  # stamp text: neither required nor penalised
        if hc[t] > rc[t]:
            hc[t] -= 1
    hc = +hc
    match = {t: min(rc[t], hc[t]) for t in rc}
    tp = sum(match.values())

    def share(sel) -> tuple[float, int]:
        """Matched / total over the reference tokens picked by sel(token, i), crediting each token type
        in proportion when it occurs both in and outside the selection."""
        sub = Counter(t for i, t in enumerate(ref_tokens) if sel(t, i))
        n = sum(sub.values())
        m = sum(match[t] * c / rc[t] for t, c in sub.items())
        return m, n

    hand_m, hand_n = share(lambda t, i: hand_flags[i] == 1)
    print_m, print_n = share(lambda t, i: hand_flags[i] == 0)
    num_m, num_n = share(lambda t, i: has_digit(t))
    deva_m, deva_n = share(lambda t, i: is_deva(t))
    hyp_norm = " ".join(hyp_tokens)
    ref_seq = norm(truth["text"])
    lines = [l for l in truth["lines"] if len(norm(l["text"])) >= 2]
    line_hits = sum(contains(hyp_norm, l["text"]) for l in lines)
    kv = truth.get("key_values", [])
    kv_hits = sum(contains(hyp_norm, x["value"]) for x in kv)
    dist = Levenshtein.distance(ref_seq, hyp_norm) if hyp_norm else len(ref_seq)
    return {
        "ref_tokens": len(ref_tokens), "hyp_tokens": sum(hc.values()), "tp": tp,
        "hand_m": hand_m, "hand_n": hand_n, "print_m": print_m, "print_n": print_n,
        "num_m": num_m, "num_n": num_n, "deva_m": deva_m, "deva_n": deva_n,
        "lines_n": len(lines), "lines_hit": line_hits, "kv_n": len(kv), "kv_hit": kv_hits,
        "chars": len(ref_seq), "edits": dist,
        "cer": dist / max(1, len(ref_seq)),
        "recall": tp / max(1, len(ref_tokens)), "precision": tp / max(1, sum(hc.values())),
        "empty": not hyp_tokens, "runaway": runaway(hyp_text, len(truth["text"])),
        "missed_kv": [x["value"] for x in kv if not contains(hyp_norm, x["value"])][:12],
    }
