"""Tesseract backend (CPU). Offline fallback when the Unlimited-OCR server is not reachable."""
from __future__ import annotations

import time

import numpy as np

from .base import Line, OcrPage, Word


def run(img: np.ndarray, psm: int = 11) -> OcrPage:
    """img: BGR or grayscale uint8 array. psm 11 (sparse text) suits forms with scattered fields."""
    import pytesseract

    t0 = time.perf_counter()
    data = pytesseract.image_to_data(img, config=f"--oem 1 --psm {psm}", output_type=pytesseract.Output.DICT)
    groups: dict[tuple[int, int, int], list[Word]] = {}
    for i, text in enumerate(data["text"]):
        text = text.strip()
        conf = float(data["conf"][i])
        if not text or conf < 0:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        groups.setdefault(key, []).append(Word(text, (x, y, x + w, y + h), conf / 100))
    lines = [Line(sorted(ws, key=lambda w: w.box[0])) for ws in groups.values()]
    lines = merge_rows(lines)
    h, w = img.shape[:2]
    page = OcrPage(w, h, lines, "tesseract", ms=int((time.perf_counter() - t0) * 1000))
    page.raw = page.text
    return page


def merge_rows(lines: list[Line], gap_factor: float = 0.6) -> list[Line]:
    """Sparse mode returns many one-word 'lines'. Merge words that sit on the same baseline into rows;
    extraction later splits a row at large horizontal gaps."""
    words = sorted((w for l in lines for w in l.words), key=lambda w: (w.box[1] + w.box[3]) / 2)
    rows: list[list] = []
    for w in words:
        cy, hgt = (w.box[1] + w.box[3]) / 2, w.box[3] - w.box[1]
        for r in rows:
            rcy, rh = r[0], r[1]
            if abs(cy - rcy) < max(6, gap_factor * min(hgt, rh)):
                r[2].append(w)
                n = len(r[2])
                r[0] = (rcy * (n - 1) + cy) / n
                break
        else:
            rows.append([cy, hgt, [w]])
    return [Line(sorted(r[2], key=lambda w: w.box[0])) for r in sorted(rows, key=lambda r: r[0])]
