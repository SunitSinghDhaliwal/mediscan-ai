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
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from rapidfuzz import fuzz

from ..ocr import tesseract, unlimited

log = logging.getLogger("mediscan.engine")
from ..ocr.base import OcrPage, merge, norm
from .documents import PARSERS, Parsed
from .forms import extract_form
from .image import load_pages, remove_rules, stack, turn, upright_turns
from .claim_ticks import read_claim_ticks
from .tickboxes import find_boxes, mask_boxes, read_tickboxes

REVIEW_THRESHOLD = 0.80

SIGNATURES = [  # (doc type, phrases; first match in the page's top text wins)
    ("medical_certificate", ["medical certificate", "form of certificate recommended for leave", "certify hereby that",
                             "signature of medical attendant", "fit to join service", "absence from duty"]),
    ("vaccination_card", ["mother and child protection card", "mcts/rch id", "next vaccination date",
                          "date given mm/dd/yyyy", "missed dose tracking", "neonatal care", "protection card"]),
    ("patient_encounter_form", ["patient encounter form"]),
    ("encounter_form_child", ["name of child", "encounter form"]),
    ("claim_form", ["claim form", "to be filled in by the insured"]),
    ("policy_schedule", ["policy schedule"]),
    ("payment_receipt", ["payment receipt", "received with thanks"]),
    ("hospital_bill", ["final bill", "in-patient bill", "gross total"]),
    ("discharge_summary", ["discharge summary"]),
    ("lab_report", ["biological ref", "lab id", "nabl", "end of report"]),
    ("intake", ["intake form", "patient information", "emergency contact"]),
    # OPD case sheets (running clinical notes) have no reader yet; their "c/o" and "Rx" would pass them off
    # as prescriptions with nothing useful read, so they are kept as unknown documents
    ("unknown", ["opd case sheet"]),
    ("prescription", ["opd no", "rx", "c/o", "follow-up"]),
]
TITLES = {"patient_encounter_form": "Patient encounter form", "encounter_form_child": "Child encounter form",
          "claim_form": "Insurance claim form", "policy_schedule": "Policy schedule", "payment_receipt": "Payment receipt",
          "hospital_bill": "Hospital bill", "discharge_summary": "Discharge summary", "lab_report": "Lab report",
          "intake": "Patient intake form", "prescription": "Prescription", "medical_certificate": "Medical certificate",
          "vaccination_card": "Vaccination card (MCP)", "unknown": "Unknown document"}


def classify(page: OcrPage) -> tuple[str, float]:
    text = norm(" ".join(l.text for l in page.lines[:40]))
    full = norm(page.text)
    for doc_type, phrases in SIGNATURES:
        for ph in phrases:
            if ph in text or (doc_type == "prescription" and f" {ph} " in f" {full} "):
                return doc_type, 0.95 if doc_type != "unknown" else 0.5
    # fuzzy fallback on the first lines (OCR may garble the title). Every word of the phrase must be on the line
    # too, so "to be filled in by the applicant" doesn't pass for "to be filled in by the insured".
    best, best_t = 0, "unknown"
    for doc_type, phrases in SIGNATURES:
        for ph in phrases:
            if len(ph) <= 6:
                continue
            for l in page.lines[:12]:
                t = norm(l.text)
                r = fuzz.partial_ratio(ph, t)
                if r > best and all(any(fuzz.ratio(pw, tw) >= 75 for tw in t.split()) for pw in ph.split()):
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
    pages: int = 1  # pages read
    pages_total: int = 1  # pages in the file (more than `pages` when a long PDF was cut at MAX_PAGES)
    timings: dict[str, int] = field(default_factory=dict)  # ms per stage: preprocess, ocr, parse, bert
    layers: dict = field(default_factory=dict)  # what the optional BioClinicalBERT check did
    rotations: list[int] = field(default_factory=list)  # quarter turns clockwise applied to each page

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
                "classification_conf": self.classification_conf, "pages": self.pages, "pages_total": self.pages_total,
                "timings": self.timings, "layers": self.layers, "rotations": self.rotations,
                "ocr_text": "\n".join(" ".join(w[0] for w in l["words"]) for l in self.ocr.get("lines", []))}


def looks_readable(page: OcrPage) -> bool:
    """False for empty output or the repetition loops a model can fall into (same few words over and over)."""
    words = [w.text.lower() for l in page.lines for w in l.words if w.text.strip()]
    if len(words) < 5:
        return False
    return len(words) < 40 or len(set(words)) / len(words) >= 0.2


class Engine:
    def __init__(self, ocr: str = "auto", unlimited_url: str = "http://127.0.0.1:8001",
                 cache_dir: Path | None = None, files_dir: Path | None = None, timeout: float = 300,
                 term_check=None, save_dir: Path | None = None):
        self.ocr = ocr
        # save_dir: write every Unlimited-OCR page reading as <save_dir>/<cache key>.json, the layout cache_dir
        # reads, so a run on the GPU machine can be replayed anywhere (checks/run_checks.py --save-ocr / --cache)
        self.save_dir = save_dir
        # optional, off unless passed in: clinical_bert.ClinicalBert checks medical terms the dictionary doesn't
        # know, on this computer (no network)
        self.term_check = term_check
        self.files_dir = files_dir  # "files": OCR text prepared earlier as <stem>.md (tests, offline demos)
        self.url = unlimited_url
        self.cache_dir = cache_dir
        # seconds to wait for one page from the GPU server; in "auto" mode Tesseract reads the page after that.
        # The server stops generating on its own after OCR_MAX_SECONDS, so it doesn't stay busy after we give up.
        self.timeout = timeout

    def engine_name(self) -> str:
        if self.ocr == "auto":
            return "unlimited" if unlimited.health(self.url) else "tesseract"
        return self.ocr

    def _cached(self, key: str, w: int, h: int) -> OcrPage | None:
        if not self.cache_dir:
            return None
        p = self.cache_dir / f"{key}.json"
        if not p.is_file():
            return None
        d = json.loads(p.read_text())
        page = unlimited.parse(d["text"], w, h)
        page.engine, page.ms = "unlimited (cached GPU run)", d.get("ms", 0)
        return page

    def page_ocr(self, data: bytes, filename: str, img, page_no: int = 0, name: str | None = None) -> OcrPage:
        """OCR one page. The cache key is the file's SHA-256 for the first page, <sha>_p<n> for page n > 1."""
        h, w = img.shape[:2]
        sha = hashlib.sha256(data).hexdigest()
        key = sha if page_no == 0 else f"{sha}_p{page_no + 1}"
        cached = self._cached(key, w, h)
        if cached is not None:
            return cached
        name = name or self.engine_name()
        if name == "files":
            if page_no > 0:  # prepared text covers the whole file
                return OcrPage(w, h, [], "files")
            src = Path(self.files_dir or ".") / f"{Path(filename).stem}.md"
            if not src.is_file():
                raise FileNotFoundError(f"no prepared OCR output {src.name}")
            page = unlimited.parse(src.read_text(encoding="utf-8"), w, h)
            page.engine = "files"
            return page
        if name == "unlimited":
            ok, buf = cv2.imencode(".png", img)
            try:
                page = unlimited.run(buf.tobytes(), filename, self.url, w, h, timeout=self.timeout)
            except Exception as e:  # GPU server down, timed out or errored mid-request
                if self.ocr == "unlimited":
                    raise
                log.warning("Unlimited-OCR failed (%s), reading %s with Tesseract", e, filename)
                return self._tesseract(img, note="GPU OCR failed")
            if self.ocr != "unlimited" and not looks_readable(page):
                log.warning("Unlimited-OCR output for %s looks garbled, reading with Tesseract", filename)
                return self._tesseract(img, note="GPU output unreadable")
            if self.save_dir is not None and page.raw:
                self.save_dir.mkdir(parents=True, exist_ok=True)
                (self.save_dir / f"{key}.json").write_text(json.dumps({"text": page.raw, "ms": page.ms}),
                                                           encoding="utf-8")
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

    @staticmethod
    def _looks_unread(doc_type: str, pages: list[OcrPage]) -> bool:
        """Worth checking the page orientation: the type wasn't recognised, or Tesseract read few real words."""
        if doc_type == "unknown":
            return True
        if not all(p.engine.startswith("tesseract") for p in pages):
            return False
        good = sum(1 for p in pages for w in p.words() if w.conf >= 0.7 and re.fullmatch(r"[A-Za-z]{3,}", w.text))
        return good < 15 * len(pages)

    def _claim_ticks(self, imgs: list, pages: list[OcrPage], offsets: list[int]) -> dict[str, dict]:
        """Tick boxes of the IRDAI claim form, page by page (Part A's answers first when a file holds both).
        The boxes are found by their printed labels; a Tesseract reading gives exact word positions, so it is
        used for the labels even when Unlimited-OCR read the page. Without Tesseract they are not read."""
        out: dict[str, dict] = {}
        found = []
        for im, pg, dy in zip(imgs, pages, offsets):
            m = re.search(r"FILLED\s*IN\s*BY\s*THE\s*(INSURED|HOSPITAL)|PART\s*([AB])\b", pg.text, re.I)
            if not m:
                continue
            part = "A" if (m.group(1) or "").upper() == "INSURED" or m.group(2) == "A" else "B"
            try:
                boxes = find_boxes(im)
                anchor = pg
                if not pg.engine.startswith("tesseract"):
                    try:
                        anchor = tesseract.run(remove_rules(im), psm=6)
                    except Exception as e:
                        # no Tesseract on this machine: Unlimited-OCR's word boxes are spread by character count,
                        # too rough to tell which box belongs to which option. Leave the ticks for the reviewer
                        # rather than guess.
                        log.warning("claim tick boxes skipped: Tesseract is needed for exact label positions (%s)", e)
                        continue
                found.append((part, self._shift(read_claim_ticks(im, anchor, boxes, part), dy)))
            except Exception:  # a tick box reader problem must never lose the rest of the claim form
                log.exception("claim tick boxes failed on one page")
        for _, f in sorted(found, key=lambda x: x[0]):
            for k, v in f.items():
                if out.get(k, {}).get("value") in (None, "", []):
                    out[k] = v
        return out

    @staticmethod
    def _vaccine_grid(imgs: list, offsets: list[int], img) -> Parsed | None:
        """The MCP card's immunisation pages are a grid of coloured cells. Tesseract's block mode reads across
        the columns and loses names printed on colour, so these pages are read again with the cell fills painted
        white, in sparse mode (each word placed on its own; the parser pairs names and dates by position)."""
        try:
            alt = []
            for im in imgs:
                hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
                clean = im.copy()
                clean[(hsv[..., 1] > 35) & (hsv[..., 2] > 170)] = 255  # light fills; dark text and ink stay
                alt.append(tesseract.run(remove_rules(clean), psm=11))
            page = merge(alt, offsets, img.shape[1], img.shape[0])
            return PARSERS["vaccination_card"](page)
        except Exception:
            log.exception("second reading of the vaccination grid failed")
            return None

    @staticmethod
    def _shift(fields: dict[str, dict], dy: int) -> dict[str, dict]:
        if dy:
            for f in fields.values():
                for o in f.get("options", []):
                    o["box"] = [o["box"][0], o["box"][1] + dy, o["box"][2], o["box"][3] + dy]
                if f.get("box"):
                    f["box"] = [f["box"][0], f["box"][1] + dy, f["box"][2], f["box"][3] + dy]
        return fields

    def process(self, data: bytes, filename: str = "upload.jpg") -> Result:
        t0 = time.perf_counter()
        timings: dict[str, int] = {}
        lap = [t0]

        def mark(stage: str) -> None:
            now = time.perf_counter()
            timings[stage] = timings.get(stage, 0) + int((now - lap[0]) * 1000)
            lap[0] = now

        try:
            imgs, total = load_pages(data)
        except ValueError:
            if self.ocr != "files":
                raise
            imgs, total = [np.full((1100, 850, 3), 255, np.uint8)], 1  # prepared text, image not needed
        # every page of a PDF is read; the pages are stacked into one tall image so the parsers (and the
        # review screen's boxes) work on a single coordinate system
        mark("preprocess")  # decode, resize, deskew, contrast correction
        name = self.engine_name() if self.ocr == "auto" else self.ocr  # one health check per document
        pages = [self.page_ocr(data, filename, im, i, name) for i, im in enumerate(imgs)]
        mark("ocr")
        img, offsets = stack(imgs)
        page = merge(pages, offsets, img.shape[1], img.shape[0])
        doc_type, cconf = classify(page)
        rotations = [0] * len(imgs)
        if self._looks_unread(doc_type, pages):
            # a page photographed or scanned sideways / upside down reads as noise: turn it upright, read again
            try:
                turns = [upright_turns(im) for im in imgs]
            except Exception as e:  # no Tesseract here: pages are read as they come
                log.info("page orientation check skipped (%s)", e)
                turns = rotations
            if any(turns):
                for i, k in enumerate(turns):
                    if k:
                        imgs[i] = turn(imgs[i], k)
                        # a different cache key: a saved reading of the file is of the unturned page
                        pages[i] = self.page_ocr(data + f"#turn{k}".encode(), filename, imgs[i], i, name)
                rotations = turns
                img, offsets = stack(imgs)
                page = merge(pages, offsets, img.shape[1], img.shape[0])
                doc_type, cconf = classify(page)
                mark("ocr")
        page_boxes: list[list] = []
        if doc_type == "intake":
            # tick boxes: found on each page, and pages Tesseract read are read again with the boxes painted
            # out, so tick marks don't turn into junk ("XlPhone", "LlYes") in the words around them
            page_boxes = [find_boxes(im) for im in imgs]
            for i, (im, bx) in enumerate(zip(imgs, page_boxes)):
                if bx and pages[i].engine.startswith("tesseract"):
                    note = pages[i].engine[len("tesseract ("):-1] if "(" in pages[i].engine else None
                    pages[i] = self._tesseract(mask_boxes(im, bx), note=note)
            page = merge(pages, offsets, img.shape[1], img.shape[0])
            mark("ocr")
        tables: dict[str, list] = {}
        if doc_type in ("patient_encounter_form", "encounter_form_child"):
            # encounter forms are one page: register the template on the first page (it sits at y = 0)
            img0, page0 = imgs[0], pages[0]
            zone_ocr = page0.engine.startswith("tesseract")
            form_page = page0 if not zone_ocr else tesseract.run(img0)  # sparse mode for anchors
            res = extract_form(img0, form_page, doc_type, zone_ocr=zone_ocr)
            fields = res["fields"]
            tables["registration"] = [res["registration"]]
        elif doc_type in PARSERS:
            parsed: Parsed = PARSERS[doc_type](page)
            fields, tables = parsed.fields, parsed.tables
            if doc_type == "intake":  # tick boxes (gender, conditions, allergies yes/no, smoking, ...), from pixels
                boxes = [(x0, y0 + dy, x1, y1 + dy) for bx, dy in zip(page_boxes, offsets) for x0, y0, x1, y1 in bx]
                for key, f in read_tickboxes(img, page, boxes).items():
                    fields.setdefault(key, f)
        else:
            fields = {}
        if doc_type == "vaccination_card" and str(fields.get("card_page", {}).get("value", "")).startswith("Immunisation") \
                and all(pg.engine.startswith("tesseract") for pg in pages):
            alt = self._vaccine_grid(imgs, offsets, img)
            if alt is not None and len(alt.tables.get("vaccinations", [])) > len(tables.get("vaccinations", [])):
                fields, tables = alt.fields, alt.tables
        if doc_type == "claim_form" and fields.get("part", {}).get("value") in ("A", "B", "A+B"):
            for key, f in self._claim_ticks(imgs, pages, offsets).items():
                if fields.get(key, {}).get("value") in (None, "", []):
                    fields[key] = f
        mark("parse")  # classification, parsers / template zones, validators, tick boxes
        layers: dict = {}
        if self.term_check is not None:
            try:
                layers["bert"] = self.term_check.validate(fields)
            except Exception as e:  # model missing or failed to load: the dictionary check still applies
                log.warning("BioClinicalBERT check failed: %s", e)
                layers["bert"] = {"error": f"{type(e).__name__}: {e}"[:300]}
            mark("bert")
        h, w = img.shape[:2]
        return Result(doc_type, TITLES[doc_type], fields, tables, page.to_json(), w, h, page.engine,
                      int((time.perf_counter() - t0) * 1000), cconf, len(imgs), total, timings, layers,
                      rotations if any(rotations) else [])
