"""PaddleOCR backend, for the OCR benchmark (eval/ocr_bench.py). The app itself does not use it.

    pip install paddlepaddle-gpu paddleocr      # or paddlepaddle on CPU; PaddleOCR 3.x (PP-OCRv5), 2.x also works

PaddleOCR returns one text line per detected box. Lines are split into words (boxes spread by character
position, like the Unlimited-OCR adapter) and merged into rows the same way as Tesseract's output, so the
result is the app's common OcrPage.
"""
from __future__ import annotations

import time

import numpy as np

from .base import Line, OcrPage, Word
from .tesseract import merge_rows

_ENGINES: dict[tuple, object] = {}


def engine(lang: str = "en", orientation: bool = True, unwarp: bool = False, device: str | None = None):
    """Loads the model once per setting. orientation: the document-orientation classifier (pages turned
    90/180/270), unwarp: UVDoc page unwarping."""
    key = (lang, orientation, unwarp, device)
    if key not in _ENGINES:
        from paddleocr import PaddleOCR
        try:  # 3.x
            kw = {"lang": lang, "use_doc_orientation_classify": orientation, "use_doc_unwarping": unwarp,
                  "use_textline_orientation": True}
            if device:
                kw["device"] = device
            _ENGINES[key] = PaddleOCR(**kw)
        except (TypeError, ValueError):  # 2.x
            _ENGINES[key] = PaddleOCR(lang=lang, use_angle_cls=True, show_log=False)
    return _ENGINES[key]


def _field(r, k):
    try:
        return r[k]
    except (KeyError, TypeError):
        return r.json["res"][k]


def raw_lines(img: np.ndarray, **kw) -> list[tuple[list[list[float]], str, float]]:
    """img: BGR uint8. -> [(4-point polygon, text, score)] in PaddleOCR's order."""
    ocr = engine(**kw)
    out = []
    if hasattr(ocr, "predict"):
        for r in ocr.predict(img):
            texts, scores = _field(r, "rec_texts"), _field(r, "rec_scores")
            try:
                polys = _field(r, "rec_polys")
            except KeyError:
                polys = _field(r, "dt_polys")
            for p, t, s in zip(polys, texts, scores):
                out.append((np.asarray(p, float).reshape(-1, 2).tolist(), str(t), float(s)))
    else:
        res = ocr.ocr(img, cls=True)
        for item in (res[0] or []) if res else []:
            p, (t, s) = item
            out.append((np.asarray(p, float).reshape(-1, 2).tolist(), str(t), float(s)))
    return out


def run(img: np.ndarray, **kw) -> OcrPage:
    t0 = time.perf_counter()
    found = raw_lines(img, **kw)
    lines = []
    for poly, text, score in found:
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        toks = text.split()
        if not toks:
            continue
        total = sum(len(t) + 1 for t in toks)
        pos, words = 0, []
        for t in toks:
            words.append(Word(t, (x0 + (x1 - x0) * pos / total, y0, x0 + (x1 - x0) * (pos + len(t)) / total, y1), score))
            pos += len(t) + 1
        lines.append(Line(words))
    h, w = img.shape[:2]
    page = OcrPage(w, h, merge_rows(lines), "paddle", raw="\n".join(t for _, t, _ in found))
    page.ms = int((time.perf_counter() - t0) * 1000)
    return page
