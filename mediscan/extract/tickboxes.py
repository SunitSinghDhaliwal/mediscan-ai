"""Tick boxes on forms without a known template (intake forms and the like), read from pixels.

The encounter forms have a measured layout (forms.py) that says where each box is. Other forms don't, so here:

1. `find_boxes` finds the printed squares on the page: small, square contours whose four sides are straight
   dark lines (letters like O, D or 0 fail that test).
2. Each box is ticked when enough ink sits inside it (`ink_fraction`, the same measure the encounter forms use).
3. `read_tickboxes` pairs each box with the OCR words to its right (its option, e.g. "Yes"), splits a row into
   groups (a new question starts where there is text before a box, or a wide gap), finds each group's question
   (text to the left on the same row, else the line above) and names the group by what it asks:
   gender, conditions, has_allergies, smoker, ...

An intake page read by Tesseract is read again with the boxes painted out (`mask_boxes`), so tick marks don't
turn into junk such as "XlPhone" or "LlYes" inside the words around them.
"""
from __future__ import annotations

import re

import cv2
import numpy as np

from ..ocr.base import OcrPage, Word
from .image import ink_fraction

CHECK_THRESHOLD = 0.06  # same as the encounter forms (forms.py)

# question text (lower case, regex) -> field key; first match wins. Keys match the synthetic intake ground truth.
QUESTIONS = [
    (r"preferred contact", "preferred_contact"),
    (r"treated for this", "treated_before"),
    (r"medication", "has_meds"),
    (r"allerg", "has_allergies"),
    (r"surger|hospitali", "has_surgery"),
    (r"smok|tobacco", "smoker"),
    (r"alcohol", "alcohol"),
    (r"recreational|drugs", "drugs"),
    (r"barrier|transportation|healthcare access", "access_barriers"),
    (r"relationship", "insurance_relationship"),
    (r"condition|history", "conditions"),
    (r"gender|sex\b", "gender"),
    (r"pronoun", "pronouns"),
]
CONDITION_WORDS = {"diabetes", "hypertension", "heart disease", "asthma", "cancer", "stroke", "thyroid disorder",
                   "kidney disease", "copd", "epilepsy", "tuberculosis", "arthritis"}
MULTI = {"conditions"}  # check-all-that-apply groups; the rest take one answer
LABELS = {"preferred_contact": "Preferred contact", "treated_before": "Treated before", "has_meds": "Taking medications",
          "has_allergies": "Has allergies", "has_surgery": "Surgeries / hospitalisations", "smoker": "Smoker",
          "alcohol": "Alcohol", "drugs": "Recreational drugs", "access_barriers": "Access barriers",
          "insurance_relationship": "Policyholder is the patient's", "conditions": "Conditions", "gender": "Gender",
          "pronouns": "Pronouns"}


# ---- finding the boxes -------------------------------------------------------------------------------

def _is_box(bw: np.ndarray, x: int, y: int, w: int, h: int, ring: bool = True) -> bool:
    """A printed square: four straight dark edges, inked corners (round letters such as o, e or D have none)
    and, with `ring`, white space just outside (text that merely overlaps a square-ish shape has ink there)."""
    H, W = bw.shape
    if x < 0 or y < 0 or x + w > W or y + h > H:
        return False
    t = max(2, round(min(w, h) * 0.15))
    sides = (bw[y:y + t, x:x + w], bw[y + h - t:y + h, x:x + w], bw[y:y + h, x:x + t], bw[y:y + h, x + w - t:x + w])
    for s in sides:
        if s.size == 0:
            return False
        along = s.max(axis=0) if s.shape[0] <= s.shape[1] else s.max(axis=1)  # any dark pixel across the band
        if (along > 0).mean() < 0.9:
            return False
    for cx, cy in ((x, y), (x + w - t, y), (x, y + h - t), (x + w - t, y + h - t)):
        if not bw[cy:cy + t, cx:cx + t].any():
            return False
    if not ring:
        return True
    g = 3  # ring 2-3 px outside the square
    if x - g < 0 or y - g < 0 or x + w + g > W or y + h + g > H:
        return False
    outer = bw[y - g:y + h + g, x - g:x + w + g].astype(bool).copy()
    outer[1:-1, 1:-1] = False  # keep a 1-px ring
    edge = np.concatenate([outer[0], outer[-1], outer[1:-1, 0], outer[1:-1, -1]])
    return edge.mean() < 0.25


def _thin_border(bw: np.ndarray, x: int, y: int, w: int, h: int) -> bool:
    """A printed box has a thin border with open space just inside it; a bold letter's strokes are thick. The
    band just inside the border may be crossed by a tick on one or two sides, but not on three or four."""
    t = max(2, round(min(w, h) * 0.15))
    a, b = t + 1, 2 * t + 1
    bands = (bw[y + a:y + b, x + a:x + w - a], bw[y + h - b:y + h - a, x + a:x + w - a],
             bw[y + a:y + h - a, x + a:x + b], bw[y + a:y + h - a, x + w - b:x + w - a])
    thick = 0
    for band in bands:
        if band.size == 0:
            return False
        along = band.max(axis=0) if band.shape[0] <= band.shape[1] else band.max(axis=1)
        thick += (along > 0).mean() > 0.6
    return thick <= 2


def find_boxes(img: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Printed check boxes as (x0, y0, x1, y1), top to bottom, left to right."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    page_w = gray.shape[1]
    lo, hi = max(9, round(page_w * 0.0095)), max(14, round(page_w * 0.02))  # boxes are 1-2% of the page width
    bw = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 15, 8)
    # keep only straight horizontal and vertical strokes: a box's edges survive, most of the text and the
    # diagonal strokes of a tick or cross do not
    k = max(5, lo - 3)
    lines = cv2.bitwise_or(cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (k, 1))),
                           cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, k))))
    # outer outlines only: the holes inside letters (o, p, d, 8, ...) are square-ish dark rings too
    contours, hierarchy = cv2.findContours(lines, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hierarchy is None:
        return []
    children: dict[int, list[int]] = {}
    for i, hrow in enumerate(hierarchy[0]):
        if hrow[3] != -1:
            children.setdefault(int(hrow[3]), []).append(i)
    found, spoiled, holes = [], [], []
    for i, c in enumerate(contours):
        if hierarchy[0][i][3] != -1:
            continue
        x, y, w, h = cv2.boundingRect(c)
        if lo <= w <= hi and lo <= h <= hi and 0.8 <= w / h <= 1.25 and _is_box(lines, x, y, w, h):
            found.append((x, y, x + w, y + h))
            continue
        if not (w <= hi * 2.5 and h <= hi * 2.5 and max(w, h) >= lo):
            continue
        # a tick that sticks out of its box spoils the outline; the inside edge of the box may still be a clean
        # square (letter holes are far smaller than a box)
        hit = False
        for j in children.get(i, []):
            hx, hy, hw, hh = cv2.boundingRect(contours[j])
            if lo * 0.7 <= hw <= hi and lo * 0.7 <= hh <= hi and 0.8 <= hw / hh <= 1.25:
                pad = max(2, round(hw * 0.1))
                box = (hx - pad, hy - pad, hx + hw + pad, hy + hh + pad)
                # only a tick spoils a box's outline, so the box must have ink inside (the empty counter of a
                # bold O in a heading does not)
                if _is_box(lines, hx - pad, hy - pad, hw + 2 * pad, hh + 2 * pad) \
                        and ink_fraction(gray, box) > CHECK_THRESHOLD:
                    holes.append(box)
                    hit = True
        if not hit:
            spoiled.append((x, y, w, h))
    # the fallbacks below exist for ticked boxes, and options come in rows (Yes / No, a list of conditions):
    # accept their finds only on rows where clean boxes were found (headings and text have none)
    row_ys = [(b[1] + b[3]) / 2 for b in found]

    def on_a_row(y0: float, y1: float, size: float) -> bool:
        return any(y0 - size * 0.5 <= ry <= y1 + size * 0.5 for ry in row_ys)

    found += [b for b in holes if on_a_row(b[1], b[3], b[3] - b[1])]
    sizes = sorted(b[2] - b[0] for b in found)
    if len(sizes) >= 3:
        # a heavy tick can also cut the inside of the box into pieces: now that the form's box size is known,
        # look inside each larger shape on a row of boxes for a square of that size with four dark sides, a thin
        # border, ink in it and an open interior
        med = sizes[len(sizes) // 2]
        for x, y, w, h in spoiled:
            if w < med or h < med or w > med * 2.5 or h > med * 2.5 or not on_a_row(y, y + h, med):
                continue
            best = None
            for yy in range(y, y + h - med + 1):
                for xx in range(x, x + w - med + 1):
                    if _is_box(lines, xx, yy, med, med, ring=False) and _thin_border(bw, xx, yy, med, med):
                        box = (xx, yy, xx + med, yy + med)
                        inner = ink_fraction(gray, box, shrink=0.3)
                        if CHECK_THRESHOLD < ink_fraction(gray, box) and inner < 0.6:
                            best = box
                            break
                if best:
                    break
            if best:
                found.append(best)
    # the inner and outer edge of one printed square both qualify: keep the outer one
    found.sort(key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True)
    out: list[tuple[int, int, int, int]] = []
    for b in found:
        if not any(o[0] - 2 <= b[0] and o[1] - 2 <= b[1] and b[2] <= o[2] + 2 and b[3] <= o[3] + 2 for o in out):
            out.append(b)
    sizes = sorted(b[2] - b[0] for b in out)
    if len(sizes) >= 3:  # a form's boxes share one size; drop stray squares of other sizes
        med = sizes[len(sizes) // 2]
        out = [b for b in out if 0.75 * med <= b[2] - b[0] <= 1.33 * med]
    return sorted(out, key=lambda b: (b[1], b[0]))


def mask_boxes(img: np.ndarray, boxes: list[tuple[int, int, int, int]]) -> np.ndarray:
    """A copy of the page with every check box painted white (for OCR)."""
    if not boxes:
        return img
    out = img.copy()
    for x0, y0, x1, y1 in boxes:
        cv2.rectangle(out, (x0 - 2, y0 - 2), (x1 + 2, y1 + 2), (255, 255, 255), -1)
    return out


# ---- reading them ------------------------------------------------------------------------------------

_GLYPHS = re.compile(r"""^(?:(?:[\[\](){}|☐☑☒■□▢✓✔✗✘*•·'"‘’“”`´]|[xX](?=[\s\]]))\s*)+""")


def _clean(text: str) -> str:
    """Option text without tick-box glyphs an OCR engine may have put in front of it ("☒ Yes", "[x] No")."""
    return _GLYPHS.sub("", text).strip(" :;,._-|")


def _rows(boxes: list[tuple]) -> list[list[tuple]]:
    rows: list[list[tuple]] = []
    for b in sorted(boxes, key=lambda b: (b[1] + b[3]) / 2):
        cy, side = (b[1] + b[3]) / 2, b[3] - b[1]
        if rows and abs((rows[-1][0][1] + rows[-1][0][3]) / 2 - cy) < side * 0.6:
            rows[-1].append(b)
        else:
            rows.append([b])
    return [sorted(r) for r in rows]


def _same_row(w: Word, cy: float, side: float) -> bool:
    return abs((w.box[1] + w.box[3]) / 2 - cy) < side * 0.9


def _key_for(question: str, options: list[str]) -> str | None:
    opts = {o.lower() for o in options}
    if {"male", "female"} & opts:
        return "gender"
    if any("/" in o and o.lower() in {"he/him", "she/her", "they/them"} for o in options):
        return "pronouns"
    if len(opts & CONDITION_WORDS) >= 2:
        return "conditions"
    q = question.lower()
    return next((key for pat, key in QUESTIONS if re.search(pat, q)), None)


def read_tickboxes(img: np.ndarray, page: OcrPage, boxes: list[tuple] | None = None) -> dict[str, dict]:
    """Fields for every group of tick boxes, in the same shape the encounter-form reader uses:
    {key: {value, conf, label, valid, options: [{option, ink, checked, box}], box}}."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    boxes = find_boxes(img) if boxes is None else boxes
    if not boxes:
        return {}
    words = [w for line in page.lines for w in line.words if w.text.strip()]
    lines = [l for l in page.lines if l.words]
    groups: list[dict] = []
    for row in _rows(boxes):
        side = float(np.median([b[3] - b[1] for b in row]))
        cy = sum((b[1] + b[3]) / 2 for b in row) / len(row)
        row_words = sorted((w for w in words if _same_row(w, cy, side)), key=lambda w: w.box[0])
        prev_end = -1e9
        for i, b in enumerate(row):
            nxt = row[i + 1][0] if i + 1 < len(row) else 1e9
            label_words, x = [], b[2]
            for w in row_words:  # the option: words right of the box, up to a wide gap or the next box
                if w.box[0] >= b[2] - side * 0.5 and w.box[2] <= nxt + side * 0.5 and w.box[0] - x < side * 2.2:
                    label_words.append(w)
                    x = w.box[2]
            option = _clean(" ".join(w.text for w in label_words))
            before = [w for w in row_words if prev_end - side * 0.3 <= w.box[0] and w.box[2] <= b[0] + side * 0.3]
            new_group = not groups or groups[-1]["row"] != id(row) or bool(before) or b[0] - prev_end > side * 6
            if new_group:
                question_words = []
                for w in reversed(before):  # the question: text just left of the first box, up to a wide gap
                    if question_words and question_words[0].box[0] - w.box[2] > side * 2.5:
                        break
                    question_words.insert(0, w)
                groups.append({"row": id(row), "question": " ".join(w.text for w in question_words), "items": [],
                               "y0": b[1], "side": side})
            ink = ink_fraction(gray, b)
            groups[-1]["items"].append((option or "?", ink, [int(v) for v in b]))
            prev_end = x if label_words else b[2]

    fields: dict[str, dict] = {}
    for g in groups:
        options = [o for o, _, _ in g["items"]]
        key = _key_for(g["question"], options)
        if key is None or not g["question"]:  # question printed on the line above the boxes
            x0 = min(bx[0] for _, _, bx in g["items"])
            x1 = max(bx[2] for _, _, bx in g["items"]) + g["side"] * 6
            above = [l for l in lines if 0 < g["y0"] - l.box[3] < g["side"] * 3
                     and l.box[0] < x1 and l.box[2] > x0 - g["side"] * 4]
            if above:
                g["question"] = max(above, key=lambda l: l.box[3]).text
                key = key or _key_for(g["question"], options)
        key = key or f"choice_{len(fields) + 1}"
        if key in fields and fields[key].get("options") is not None:  # one question wrapping onto two rows
            fields[key]["options"] += [{"option": o, "ink": round(r, 3), "checked": r > CHECK_THRESHOLD, "box": bx}
                                       for o, r, bx in g["items"]]
        else:
            fields[key] = {"label": LABELS.get(key, (g["question"] or key).strip(" :?")[:60]), "raw": None,
                           "options": [{"option": o, "ink": round(r, 3), "checked": r > CHECK_THRESHOLD, "box": bx}
                                       for o, r, bx in g["items"]]}
    for key, f in fields.items():
        opts = f["options"]
        chosen = [o["option"] for o in opts if o["checked"]]
        margin = min((abs(o["ink"] - CHECK_THRESHOLD) for o in opts), default=1)
        if key in MULTI:
            value, ok = chosen, True
        else:
            value, ok = (chosen[0] if len(chosen) == 1 else chosen if chosen else ""), len(chosen) <= 1
        f.update(value=value, valid=ok, corrected=False, conf=round(min(1.0, 0.75 + margin * 4) if ok else 0.4, 3),
                 box=[min(o["box"][0] for o in opts), min(o["box"][1] for o in opts),
                      max(o["box"][2] for o in opts), max(o["box"][3] for o in opts)])
    return fields
