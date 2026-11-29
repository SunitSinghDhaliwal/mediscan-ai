"""Fixed-layout forms (the two encounter templates): register the page to the reference layout, then read
each value zone and every checkbox at its known position."""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from ..clinical import vocab
from ..ocr.base import OcrPage, Word
from .image import ink_fraction, snap_square
from .register import Transform, fit
from .validate import check, snap

LAYOUTS = Path(__file__).with_name("form_layouts.json")
CHECK_THRESHOLD = 0.06

# field key -> validator kind ; vocabulary
ADULT_KINDS = {"date_time": "datetime", "phone": "phone", "age": "age", "dob": "date", "phn": "phn",
               "category": "category", "participant_id": "id4", "avpu": "avpu", "discharge_time": "time",
               "mgm_pt_id": "id5", "ra_id": "id4"}
CHILD_KINDS = {"dob": "date", "date": "date", "telephone": "phone"}
VITAL_KINDS = {"time": "time", "temp": "temp", "pulse": "pulse", "bp": "bp", "rr": "rr", "sao2": "sao2",
               "glucose": "glucose", "gcs": "gcs"}
VOCAB = {"past_history": vocab.conditions, "medications": vocab.drugs, "allergies": vocab.allergens,
         "provider_level": vocab.provider_levels}
GROUP_KIND = {"gender": "one", "triage": "one", "impression": "many", "treatment": "many", "discharge_acuity": "one",
              "follow_up": "many", "disposition": "one", "prevented_visit": "one", "followup_needed": "one"}
LABELS = {  # human readable names for the UI
    "date_time": "Date & time", "last": "Last name", "first": "First name", "phn": "PHN", "dob": "Date of birth",
    "avpu": "Level of consciousness", "child_name": "Name of child", "past_history": "Past history",
}


@lru_cache
def layouts() -> dict:
    return json.loads(LAYOUTS.read_text(encoding="utf-8"))


def kind_of(template: str, key: str) -> str | None:
    if key.startswith("vitals."):
        return VITAL_KINDS[key.split(".")[1]]
    if key.endswith(".time") and key.startswith("iv."):
        return "time"
    return (ADULT_KINDS if template == "patient_encounter_form" else CHILD_KINDS).get(key)


def _clean_crop(gray: np.ndarray, box: tuple, pad: int = 3) -> np.ndarray | None:
    h, w = gray.shape[:2]
    x0, y0, x1, y1 = (int(max(0, box[0] - pad)), int(max(0, box[1] - pad)), int(min(w, box[2] + pad)),
                      int(min(h, box[3] + pad)))
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    crop = gray[y0:y1, x0:x1].copy()
    # remove ruled lines (underlines, table borders) so they don't become characters
    bw = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    for k in ((max(25, crop.shape[1] // 6), 1), (1, max(18, int(crop.shape[0] * 0.8)))):
        lines = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, k))
        crop[lines > 0] = 255
    return crop


NUMERIC = {"date", "time", "datetime", "phone", "bp", "age", "temp", "pulse", "rr", "sao2", "glucose", "gcs", "phn",
           "id4", "id5"}


def _tesseract_zone(gray: np.ndarray, box: tuple, multiline: bool, kind: str | None = None) -> tuple[str, float]:
    import pytesseract

    crop = _clean_crop(gray, box)
    if crop is None or (crop < 140).mean() < 0.004:
        return "", 1.0  # nothing written
    crop = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    crop = cv2.threshold(crop, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    crop = cv2.medianBlur(crop, 3)
    crop = cv2.copyMakeBorder(crop, 14, 14, 14, 14, cv2.BORDER_CONSTANT, value=255)
    cfg = f"--oem 1 --psm {6 if multiline else 7}"
    if kind in NUMERIC:
        cfg += " -c tessedit_char_whitelist=0123456789/:.+"
    try:
        d = pytesseract.image_to_data(crop, config=cfg, output_type=pytesseract.Output.DICT)
    except pytesseract.TesseractError:  # rare crash on near-empty crops
        return "", 0.3
    words = [(t.strip(), float(c)) for t, c in zip(d["text"], d["conf"]) if t.strip() and float(c) >= 0]
    if not words:
        return "", 0.4
    text = " ".join(t for t, _ in words)
    return text, sum(c for _, c in words) / len(words) / 100


def _words_in(page: OcrPage, box: tuple, printed: set[str]) -> tuple[str, float]:
    x0, y0, x1, y1 = box
    hits: list[Word] = []
    for line in page.lines:
        for w in line.words:
            cx, cy = (w.box[0] + w.box[2]) / 2, (w.box[1] + w.box[3]) / 2
            if x0 <= cx <= x1 and y0 <= cy <= y1:
                hits.append(w)
    hits = [w for w in hits if w.text.lower().strip(":") not in printed]
    if not hits:
        return "", 1.0
    hits.sort(key=lambda w: (round((w.box[1] + w.box[3]) / 24), w.box[0]))
    return " ".join(w.text for w in hits), sum(w.conf for w in hits) / len(hits)


def tidy(s: str) -> str:
    s = s.replace("—", "-").replace("–", "-").replace("_", " ")
    s = re.sub(r"^[\s:;,.'\"|\-]+|[\s:;,'\"|]+$", "", s)
    return re.sub(r"\s+", " ", s)


def extract_form(img: np.ndarray, page: OcrPage, template: str, zone_ocr: bool) -> dict:
    """zone_ocr=True re-reads each value zone with Tesseract (best for Tesseract pages); otherwise the
    page OCR's own words inside each zone are used (Unlimited-OCR)."""
    lay = layouts()[template]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    t = fit(page, lay["anchors"])
    if t is None:  # fall back to plain scaling
        s = img.shape[1] / lay["size"][0]
        t = Transform(s, 0.0, 0.0, 0.0, 0, -1.0)
    printed = {a["text"].lower().strip(":*") for a in lay["anchors"]}
    fields: dict[str, dict] = {}
    for key, zone in lay["zones"].items():
        box = t.box(zone)
        multiline = (zone[3] - zone[1]) > 45
        kind = kind_of(template, key)
        raw, conf = _tesseract_zone(gray, box, multiline, kind) if zone_ocr else _words_in(page, box, printed)
        raw = tidy(raw)
        value, valid = check(kind, raw)
        corrected = False
        if key in VOCAB and value:
            value, corrected = snap(value, VOCAB[key]())
        c = conf if valid is not False else conf * 0.45
        if corrected:
            c = min(c, 0.85)
        fields[key] = {"value": value, "raw": raw, "conf": round(c, 3), "valid": valid, "corrected": corrected,
                       "box": [round(v) for v in box], "label": LABELS.get(key, key.replace("_", " ").replace(".", " ").capitalize())}
    groups: dict[str, list] = {}
    for b in lay["boxes"]:
        exp = t.box(b["bbox"])
        sq = snap_square(gray, exp, search=8 * t.scale) or exp
        ratio = ink_fraction(gray, sq)
        groups.setdefault(b["group"], []).append((b["option"], ratio, [round(v) for v in sq]))
    for g, opts in groups.items():
        kind = GROUP_KIND.get(g, "many")
        chosen = [o for o, r, _ in opts if r > CHECK_THRESHOLD]
        margin = min((abs(r - CHECK_THRESHOLD) for _, r, _ in opts), default=1)
        if kind == "one":
            best = max(opts, key=lambda x: x[1])
            value = best[0] if best[1] > CHECK_THRESHOLD else ""
            ok = len(chosen) <= 1
        else:
            value, ok = chosen, True
        conf = min(1.0, 0.75 + margin * 4) if ok else 0.4
        fields[g] = {"value": value, "raw": None, "conf": round(conf, 3), "valid": ok, "corrected": False,
                     "options": [{"option": o, "ink": round(r, 3), "checked": r > CHECK_THRESHOLD, "box": bx}
                                 for o, r, bx in opts],
                     "label": g.replace("_", " ").capitalize()}
    # roll up table cells for the child form's lists
    for k in ("diagnoses", "procedures", "immunizations", "allergies", "prescriptions"):
        cells = [fields[f"{k}.{i}"]["value"] for i in range(1, 10) if f"{k}.{i}" in fields]
        if cells:
            fields[k] = {"value": "; ".join(v for v in cells if v), "conf": min(fields[f"{k}.{i}"]["conf"]
                         for i in range(1, 10) if f"{k}.{i}" in fields), "valid": None, "corrected": False,
                         "raw": None, "label": k.capitalize()}
    return {"fields": fields, "registration": {"matched": t.matched, "residual": round(t.residual, 2),
                                               "scale": round(t.scale, 4)}}
