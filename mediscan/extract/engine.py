"""The extraction engine: image bytes -> document type + fields with confidence + tables.

    from mediscan.extract.engine import Engine
    result = Engine(ocr="tesseract").process(open("bill.jpg", "rb").read(), "bill.jpg")

OCR engines: "unlimited" (ocr_server on the GPU), "tesseract" (CPU), "auto" (unlimited when its server
answers, else tesseract). A cache directory of earlier Unlimited-OCR outputs, keyed by the file's SHA-256,
lets a laptop demo show GPU-quality results for documents that were OCR'd on the GPU before.
"""
from __future__ import annotations

import hashlib
import logging
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from rapidfuzz import fuzz

from ..ocr import tesseract, unlimited

log = logging.getLogger("mediscan.engine")
from ..ocr.base import OcrPage, norm
from .documents import PARSERS, Parsed
from .forms import extract_form
from .image import deskew, load, remove_rules

REVIEW_THRESHOLD = 0.80

SIGNATURES = [  # (doc type, phrases; first match in the page's top text wins)
    ("patient_encounter_form", ["patient encounter form"]),
    ("encounter_form_child", ["name of child", "encounter form"]),
    ("claim_form", ["claim form", "to be filled in by the insured"]),
    ("policy_schedule", ["policy schedule"]),
    ("payment_receipt", ["payment receipt", "received with thanks"]),
    ("hospital_bill", ["final bill", "in-patient bill", "gross total"]),
    ("discharge_summary", ["discharge summary"]),
    ("lab_report", ["biological ref", "lab id", "nabl", "end of report"]),
    ("intake", ["intake form", "patient information", "emergency contact"]),
    ("prescription", ["opd no", "rx", "c/o", "follow-up"]),
]
TITLES = {"patient_encounter_form": "Patient encounter form", "encounter_form_child": "Child encounter form",
          "claim_form": "Insurance claim form", "policy_schedule": "Policy schedule", "payment_receipt": "Payment receipt",
          "hospital_bill": "Hospital bill", "discharge_summary": "Discharge summary", "lab_report": "Lab report",
          "intake": "Patient intake form", "prescription": "Prescription", "unknown": "Unknown document"}


def classify(page: OcrPage) -> tuple[str, float]:
    text = norm(" ".join(l.text for l in page.lines[:40]))
    full = norm(page.text)
    for doc_type, phrases in SIGNATURES:
        for ph in phrases:
            if ph in text or (doc_type == "prescription" and f" {ph} " in f" {full} "):
                return doc_type, 0.95
    # fuzzy fallback on the first lines (OCR may garble the title)
    best, best_t = 0, "unknown"
    for doc_type, phrases in SIGNATURES:
        for ph in phrases:
            for l in page.lines[:12]:
                r = fuzz.partial_ratio(ph, norm(l.text))
                if r > best and len(ph) > 6:
                    best, best_t = r, doc_type
    return (best_t, best / 100) if best >= 80 else ("unknown", 0.3)


@dataclass
class Result:
    doc_type: str
    title: str
    fields: dict[str, dict]
    tables: dict[str, list] = field(default_factory=dict)
    ocr: dict = field(default_factory=dict)
    width: int = 0
    height: int = 0
    engine: str = ""
    ms: int = 0
    classification_conf: float = 0.0

    @property
    def confidence(self) -> float:
        vals = [f["conf"] for f in self.fields.values() if f.get("value") not in (None, "", [])]
        return round(sum(vals) / len(vals), 3) if vals else 0.0

    @property
    def needs_review(self) -> list[str]:
        return [k for k, f in self.fields.items() if f.get("value") not in (None, "", []) and f["conf"] < REVIEW_THRESHOLD]

    def to_json(self) -> dict:
        return {"doc_type": self.doc_type, "title": self.title, "fields": self.fields, "tables": self.tables,
                "width": self.width, "height": self.height, "engine": self.engine, "ms": self.ms,
                "confidence": self.confidence, "needs_review": self.needs_review,
                "classification_conf": self.classification_conf,
                "ocr_text": "\n".join(" ".join(w[0] for w in l["words"]) for l in self.ocr.get("lines", []))}


def looks_readable(page: OcrPage) -> bool:
    """False for empty output or the repetition loops a model can fall into (same few words over and over)."""
    words = [w.text.lower() for l in page.lines for w in l.words if w.text.strip()]
    if len(words) < 5:
        return False
    return len(words) < 40 or len(set(words)) / len(words) >= 0.2


class Engine:
    def __init__(self, ocr: str = "auto", unlimited_url: str = "http://127.0.0.1:8001",
                 cache_dir: Path | None = None, files_dir: Path | None = None):
        self.ocr = ocr
        self.files_dir = files_dir  # "files": OCR text prepared earlier as <stem>.md (tests, offline demos)
        self.url = unlimited_url
        self.cache_dir = cache_dir

    def engine_name(self) -> str:
        if self.ocr == "auto":
            return "unlimited" if unlimited.health(self.url) else "tesseract"
        return self.ocr

    def _cached(self, sha: str, w: int, h: int) -> OcrPage | None:
        if not self.cache_dir:
            return None
        p = self.cache_dir / f"{sha}.json"
        if not p.is_file():
            return None
        d = json.loads(p.read_text())
        page = unlimited.parse(d["text"], w, h)
        page.engine, page.ms = "unlimited (cached GPU run)", d.get("ms", 0)
        return page

    def page_ocr(self, data: bytes, filename: str, img) -> OcrPage:
        h, w = img.shape[:2]
        sha = hashlib.sha256(data).hexdigest()
        cached = self._cached(sha, w, h)
        if cached is not None:
            return cached
        name = self.engine_name()
        if name == "files":
            src = Path(self.files_dir or ".") / f"{Path(filename).stem}.md"
            if not src.is_file():
                raise FileNotFoundError(f"no prepared OCR output {src.name}")
            page = unlimited.parse(src.read_text(encoding="utf-8"), w, h)
            page.engine = "files"
            return page
        if name == "unlimited":
            ok, buf = cv2.imencode(".png", img)
            try:
                page = unlimited.run(buf.tobytes(), filename, self.url, w, h, timeout=600 if self.ocr == "unlimited" else 180)
            except Exception as e:  # GPU server down, timed out or errored mid-request
                if self.ocr == "unlimited":
                    raise
                log.warning("Unlimited-OCR failed (%s), reading %s with Tesseract", e, filename)
                return self._tesseract(img, note="GPU OCR failed")
            if self.ocr != "unlimited" and not looks_readable(page):
                log.warning("Unlimited-OCR output for %s looks garbled, reading with Tesseract", filename)
                return self._tesseract(img, note="GPU output unreadable")
            return page
        return self._tesseract(img)

    @staticmethod
    def _tesseract(img, note: str | None = None) -> OcrPage:
        import pytesseract
        try:
            page = tesseract.run(remove_rules(img), psm=6)
        except pytesseract.TesseractNotFoundError as e:
            raise RuntimeError("Tesseract isn't installed on this computer and the Unlimited-OCR server isn't "
                               "answering. Install Tesseract (brew install tesseract) or start ocr_server.") from e
        if note:
            page.engine = f"tesseract ({note})"
        return page

    def process(self, data: bytes, filename: str = "upload.jpg") -> Result:
        t0 = time.perf_counter()
        try:
            img = load(data)[0]
        except ValueError:
            if self.ocr != "files":
                raise
            img = np.full((1100, 850, 3), 255, np.uint8)  # prepared text, image not needed
        img, _ = deskew(img)
        # cached / GPU outputs refer to the original image, so OCR the bytes as uploaded when cached
        page = self.page_ocr(data, filename, img)
        doc_type, cconf = classify(page)
        tables: dict[str, list] = {}
        if doc_type in ("patient_encounter_form", "encounter_form_child"):
            form_page = page if not page.engine.startswith("tesseract") else tesseract.run(img)  # sparse mode for anchors
            res = extract_form(img, form_page, doc_type, zone_ocr=page.engine.startswith("tesseract"))
            fields = res["fields"]
            tables["registration"] = [res["registration"]]
        elif doc_type in PARSERS:
            parsed: Parsed = PARSERS[doc_type](page)
            fields, tables = parsed.fields, parsed.tables
        else:
            fields = {}
        h, w = img.shape[:2]
        return Result(doc_type, TITLES[doc_type], fields, tables, page.to_json(), w, h, page.engine,
                      int((time.perf_counter() - t0) * 1000), cconf)
