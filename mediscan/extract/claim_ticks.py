"""Tick boxes on the IRDAI standard claim form (Part A and Part B), read from pixels.

The generic reader (tickboxes.read_tickboxes) expects the option to the right of its box, as on intake forms.
The IRDAI form prints most answers the other way round ("Male [ ]  Female [x]"), and its rows also hold the
"one capital per box" comb fields, whose boxes are the same size as the tick boxes and have ink in them. So the
groups are fixed by the form itself:

- inline groups: the question is found on the page by its printed words, then each option's printed words,
  then the box just right of each option;
- check lists ("Claim documents submitted"): every box under the heading, with the text to its right.

A box is ticked when enough ink sits inside it (`ink_fraction`, as everywhere else in the app). Printed labels
are read well by any engine; the engine passes a Tesseract reading of the page when it has one, since its word
boxes are exact (Unlimited-OCR's word boxes are spread across a block by character count).
"""
from __future__ import annotations

import re

import cv2
import numpy as np
from rapidfuzz import fuzz

from ..ocr.base import OcrPage, Word
from .image import ink_fraction
from .tickboxes import CHECK_THRESHOLD

# (key, label, question words, options in printed order); one answer each
INLINE = {
    "A": [("sex", "Gender", "Gender", ["Male", "Female"]),
          ("relationship", "Relationship to primary insured", "Relationship to Primary insured",
           ["Self", "Spouse", "Child", "Father", "Mother", "Other"]),
          ("occupation", "Occupation", "Occupation", ["Service", "Self Employed", "Homemaker", "Student", "Retired",
                                                      "Other"]),
          ("room_category", "Room category", "Room Category occupied",
           ["Day care", "Single occupancy", "Twin sharing", "3 or more beds per room"]),
          ("hospitalization_due_to", "Hospitalization due to", "Hospitalization due to",
           ["Injury", "Illness", "Maternity"]),
          ("other_insurance", "Covered by other health insurance", "Currently covered by any other Mediclaim",
           ["Yes", "No"]),
          ("domiciliary", "Domiciliary hospitalization claimed", "Claim for Domiciliary Hospitalization",
           ["Yes", "No"])],
    "B": [("network", "Type of hospital", "Type of Hospital", ["Network", "Non Network"]),
          ("sex", "Gender", "Gender", ["Male", "Female"]),
          ("admission_type", "Type of admission", "Type of Admission", ["Emergency", "Planned", "Day Care",
                                                                         "Maternity"]),
          ("discharge_status", "Status at discharge", "Status at time of discharge",
           ["Discharge to home", "Discharge to another hospital", "Deceased"]),
          ("preauth_obtained", "Pre-authorization obtained", "Pre-authorization obtained", ["Yes", "No"]),
          ("injury", "Hospitalization due to injury", "Hospitalization due to Injury", ["Yes", "No"])],
}
# check lists: (key, label, heading words, the heading that ends it, printed options)
CHECKLIST = {
    "A": ("documents", "Claim documents submitted", "Claim Documents Submitted Check List", "DETAILS OF BILLS ENCLOSED",
          ["Claim Form Duly signed", "Copy of the claim intimation, if any", "Hospital Main Bill",
           "Hospital Break-up Bill", "Hospital Bill Payment Receipt", "Hospital Discharge Summary", "Pharmacy Bill",
           "Operation Theatre Notes", "ECG", "Doctor's request for investigation",
           "Investigation Reports (Including CT / MRI / USG / HPE)", "Doctor's Prescriptions", "Others"]),
    "B": ("documents", "Claim documents submitted", "CLAIM DOCUMENTS SUBMITTED CHECK LIST", "ADDITIONAL DETAILS",
          ["Claim Form duly signed", "Original Pre-authorization request", "Copy of the Pre-authorization approval letter",
           "Copy of photo ID card of patient verified by hospital", "Hospital Discharge summary",
           "Operation Theatre notes", "Hospital main bill", "Hospital break-up bill", "Investigation reports",
           "CT/MR/USG/HPE investigation reports", "Doctor's reference slip for investigation", "ECG", "Pharmacy bills",
           "MLC report & Police FIR", "Original death summary from hospital where applicable",
           "Any other, please specify"]),
}

CHECKLIST_COLUMNS = {"A": [13], "B": [8, 8]}  # how the printed check list is laid out


def _checklist_grid(gray, region: list[tuple], cols: list[float], side: float, top: float, bottom: float,
                    options: list[str], per_col: list[int]) -> list[dict]:
    """The check list read as the grid it is: rows evenly spaced, items in printed order. The row spacing comes
    from the boxes that were found; a row without a found box (a heavy tick breaks the outline) gets one placed
    on the grid. Used only when the rows counted match the printed list exactly, so names come from the form,
    not from OCR text. [] when they don't (the text-matching reader takes over)."""
    if len(cols) != len(per_col):
        return []
    out, start = [], 0
    for c, n in zip(cols, per_col):
        names = options[start:start + n]
        start += n
        ys = sorted(_cy(b) for b in region if abs(b[0] - c) <= side)
        diffs = [b - a for a, b in zip(ys, ys[1:]) if b - a > side * 1.1]
        if len(ys) < 2 or not diffs:
            return []
        p0 = min(diffs)
        pitch = float(np.median([d / round(d / p0) for d in diffs]))
        y = ys[0]
        while y - pitch > top + pitch * 0.2:
            y -= pitch
        rows = []
        while y < bottom - side * 0.3:
            rows.append(y)
            y += pitch
        if len(rows) != n:
            return []
        for name, ry in zip(names, rows):
            box = next((list(b) for b in region if abs(b[0] - c) <= side and abs(_cy(b) - ry) < pitch * 0.4), None)
            seen = box is not None
            box = box or _ink_box(gray, c, ry, side)
            ink = ink_fraction(gray, box)
            out.append({"option": name, "ink": round(ink, 3), "checked": ink > (CHECK_THRESHOLD if seen else SYNTH_TICK),
                        "box": [int(v) for v in box]})
    return out


_JUNK = re.compile(r"[\[\](){}|_©®☐☑☒✓✔]")


def _n(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", _JUNK.sub(" ", s.lower())).strip()


def _cy(b) -> float:
    return (b[1] + b[3]) / 2


def _find(words: list[Word], phrase: str, x_min: float = -1e9, cutoff: int = 80) -> tuple[int, int, float] | None:
    """The run of words (i, j) that reads most like `phrase`, starting at or right of x_min."""
    target, n = _n(phrase), len(phrase.split())
    best = None
    for i, w in enumerate(words):
        if w.box[0] < x_min:
            continue
        for j in range(i + 1, min(len(words), i + n + 2) + 1):
            got = _n(" ".join(x.text for x in words[i:j]))
            if not got:
                continue
            r = fuzz.ratio(got, target)
            if r >= cutoff and (best is None or r > best[2]):
                best = (i, j, r)
    return best


def _end(w: Word, cw: float | None = None) -> float:
    """Right edge of a word's letters: OCR often glues the box after it into the word, as text ("Spouse[]") or
    only in the word's box (a tick drawn over the box). cw: the row's typical letter width."""
    t = w.text
    core = len(re.sub(r"[^A-Za-z0-9.'\-]+$", "", t))
    end = w.box[2] if not t or core == len(t) else w.box[0] + (w.box[2] - w.box[0]) * core / len(t)
    return min(end, w.box[0] + core * cw * 1.15) if cw else end


def _letter_width(row: list[Word]) -> float | None:
    ws = [(w.box[2] - w.box[0]) / len(w.text) for w in row if re.fullmatch(r"[A-Za-z]{3,}:?", w.text)]
    return float(np.median(ws)) if len(ws) >= 2 else None


SYNTH_TICK = 0.25  # a box placed by spacing (not seen) counts as ticked only with this much ink: a tick fills a
# box (about 0.45), printed letters it might overlap do not (0.10-0.20)


def _row(words: list[Word], cy: float, tol: float) -> list[Word]:
    return sorted((w for w in words if abs(_cy(w.box) - cy) < tol), key=lambda w: w.box[0])


def _field(label: str, value, opts: list[dict], multi: bool) -> dict:
    chosen = [o["option"] for o in opts if o["checked"]]
    margin = min((abs(o["ink"] - CHECK_THRESHOLD) for o in opts), default=1)
    ok = multi or len(chosen) <= 1
    return {"value": value, "label": label, "raw": None, "valid": ok, "corrected": False, "options": opts,
            "conf": round(min(1.0, 0.75 + margin * 4) if ok else 0.4, 3),
            "box": [min(o["box"][0] for o in opts), min(o["box"][1] for o in opts),
                    max(o["box"][2] for o in opts), max(o["box"][3] for o in opts)]}


def _ink_box(gray: np.ndarray, x0: float, cy: float, side: float) -> list[int]:
    """Where a box must be when it wasn't found: a heavy tick breaks a box's outline, so ticked boxes are the
    ones most often missed. Placed at the form's usual spacing; its ink says whether it is ticked."""
    return [int(x0), int(cy - side / 2), int(x0 + side), int(cy + side / 2)]


def read_claim_ticks(img: np.ndarray, page: OcrPage, boxes: list[tuple], part: str) -> dict[str, dict]:
    """Fields for the tick-box questions of one claim form page (part "A" or "B"); `boxes` from find_boxes."""
    if not boxes or part not in INLINE:
        return {}
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    side = float(np.median([b[3] - b[1] for b in boxes]))
    words = [w for l in page.lines for w in l.words if w.text.strip()]
    lines = [l for l in page.lines if l.words]
    out: dict[str, dict] = {}

    def locate(phrase: str, cutoff: int = 80):
        """(words of the line, i, j) for the best reading of phrase anywhere on the page."""
        best = None
        for l in lines:
            ws = sorted(l.words, key=lambda w: w.box[0])
            hit = _find(ws, phrase, cutoff=cutoff)
            if hit and (best is None or hit[2] > best[3]):
                best = (ws, hit[0], hit[1], hit[2])
        return best

    gaps: list[float] = []  # label end -> box start, measured where both were found
    pending = []
    for key, label, question, options in INLINE[part]:
        q = locate(question)
        if q is None:
            continue
        ws, i, j, _ = q
        qx1 = ws[j - 1].box[2]
        cy = (min(w.box[1] for w in ws[i:j]) + max(w.box[3] for w in ws[i:j])) / 2
        row = [w for w in _row(words, cy, side * 0.8) if w.box[0] >= qx1 - 2]
        row_boxes = sorted((b for b in boxes if abs(_cy(b) - cy) < side * 0.8 and b[0] > qx1), key=lambda b: b[0])
        if row_boxes:
            cy = float(np.median([_cy(b) for b in row_boxes]))
        # 1. each option's printed words, left to right
        cw = _letter_width(_row(words, cy, side * 0.8))
        spans, cursor = [], qx1
        for opt in options:
            rw = [w for w in row if w.box[0] >= cursor - side * 0.3]
            hit = _find(rw, opt, cutoff=70)
            if hit:
                spans.append((rw[hit[0]].box[0], _end(rw[hit[1] - 1], cw)))
                cursor = spans[-1][1]
            else:
                spans.append(None)
        if sum(sp is not None for sp in spans) < 2:  # not this form's question, or the row can't be read
            continue
        # 2. the box right of each option, before the next option's words
        picks: list = []
        used: set[int] = set()
        for k, sp in enumerate(spans):
            nxt = next((s2[0] for s2 in spans[k + 1:] if s2), 1e9)
            lo = sp[1] if sp else (picks[-1][1][2] if picks and picks[-1][1] else qx1)
            cand = next((b for b in row_boxes if id(b) not in used and lo - side * 0.6 <= b[0] <= lo + side * 2.5
                         and b[2] <= nxt + side * 0.3), None)
            if cand is not None:
                used.add(id(cand))
                if sp:
                    gaps.append(cand[0] - sp[1])
            picks.append((sp, list(cand) if cand is not None else None))
        pending.append((key, label, options, cy, picks))

    gap = float(np.median(gaps)) if gaps else side * 0.5
    for key, label, options, cy, picks in pending:
        opts = []
        for opt, (sp, box) in zip(options, picks):
            seen = box is not None
            if box is None and sp is not None:
                box = _ink_box(gray, sp[1] + gap, cy, side)
            if box is None:
                continue
            ink = ink_fraction(gray, box)
            opts.append({"option": opt, "ink": round(ink, 3), "checked": ink > (CHECK_THRESHOLD if seen else SYNTH_TICK),
                         "box": [int(v) for v in box]})
        if len(opts) < 2:
            continue
        chosen = [o["option"] for o in opts if o["checked"]]
        out[key] = _field(label, chosen[0] if len(chosen) == 1 else chosen if chosen else "", opts, False)

    # check list: the heading, then each printed item in its column(s), each with its box on the left
    key, label, heading, stop, options = CHECKLIST[part]
    h = locate(heading, cutoff=75)
    s = locate(stop, cutoff=80)
    if h is not None:
        ws, i, j, _ = h
        hx0, hy1 = ws[i].box[0], max(w.box[3] for w in ws[i:j])
        stop_y = min(w.box[1] for w in s[0][s[1]:s[2]]) if s and s[0][s[1]].box[1] > hy1 else hy1 + side * 40
        region = [b for b in boxes if hy1 - side * 0.3 < b[1] and b[3] < stop_y and b[0] >= hx0 - side * 2]
        cols: list[float] = []
        for b in sorted(region, key=lambda b: b[0]):
            if not cols or b[0] - cols[-1] > side * 3:
                cols.append(b[0])
        cols = [float(np.median([b[0] for b in region if abs(b[0] - c) <= side * 3])) for c in cols]
        opts = _checklist_grid(gray, region, cols, side, hy1, stop_y, options, CHECKLIST_COLUMNS[part])
        named: set[str] = set()
        for l in sorted(lines, key=lambda l: l.box[1]) if not opts else []:
            if not (hy1 < _cy(l.box) < stop_y):
                continue
            for c in cols:
                # the item's words: they start just right of the column's boxes and run without a wide gap
                lw = sorted((w for w in l.words if c + side * 0.6 <= w.box[0] <= c + side * 3.5), key=lambda w: w.box[0])
                if not lw:
                    continue
                item, x = [lw[0]], lw[0].box[2]
                for w in sorted((w for w in l.words if w.box[0] > lw[0].box[0]), key=lambda w: w.box[0]):
                    if w.box[0] - x > side * 2.5 or any(c2 > c and w.box[0] >= c2 - side * 0.5 for c2 in cols):
                        break
                    item.append(w)
                    x = w.box[2]
                text = _JUNK.sub(" ", " ".join(w.text for w in item)).strip(" .:;,-")
                if len(_n(text)) < 3:
                    continue
                wy = (min(w.box[1] for w in item) + max(w.box[3] for w in item)) / 2
                box = next((list(b) for b in region if abs(b[0] - c) <= side and abs(_cy(b) - wy) < side * 0.7), None)
                seen = box is not None
                box = box or _ink_box(gray, c, wy, side)
                name = max(options, key=lambda o: fuzz.ratio(_n(o), _n(text)))
                if fuzz.ratio(_n(name), _n(text)) < 60 or name in named:
                    name = " ".join(text.split())
                named.add(name)
                ink = ink_fraction(gray, box)
                opts.append({"option": name, "ink": round(ink, 3), "checked": ink > (CHECK_THRESHOLD if seen else SYNTH_TICK),
                             "box": [int(v) for v in box]})
        if opts:
            out[key] = _field(label, [o["option"] for o in opts if o["checked"]], opts, True)
    return out
