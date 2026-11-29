"""Map a known form layout onto a scanned page.

Printed labels found by OCR are matched to the same labels in the reference layout; a similarity
transform (scale, rotation, shift) is fitted to those point pairs with outlier rejection. Every
reference zone / checkbox can then be located on the scan, whichever OCR engine produced the words.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from rapidfuzz import fuzz

from ..ocr.base import OcrPage, norm


@dataclass
class Transform:
    a: float  # s*cos
    b: float  # s*sin
    tx: float
    ty: float
    matched: int
    residual: float

    def point(self, x: float, y: float) -> tuple[float, float]:
        return self.a * x - self.b * y + self.tx, self.b * x + self.a * y + self.ty

    def box(self, b: list[float] | tuple) -> tuple[float, float, float, float]:
        pts = [self.point(x, y) for x, y in ((b[0], b[1]), (b[2], b[1]), (b[0], b[3]), (b[2], b[3]))]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)

    @property
    def scale(self) -> float:
        return float(np.hypot(self.a, self.b))


def _find(page: OcrPage, text: str) -> tuple[float, float] | None:
    """Centre of the best OCR match for a printed label, or None if not confidently found."""
    target = norm(text)
    if len(target) < 4:
        return None
    k = len(target.split())
    best, best_c = 0.0, None
    for line in page.lines:
        ws = line.words
        for i in range(len(ws)):
            for n in (k - 1, k, k + 1):
                if n < 1 or i + n > len(ws):
                    continue
                cand = norm(" ".join(w.text for w in ws[i:i + n]))
                if abs(len(cand) - len(target)) > max(3, len(target) * 0.3):
                    continue
                r = fuzz.ratio(cand, target)
                if r > best:
                    x0 = min(w.box[0] for w in ws[i:i + n]); x1 = max(w.box[2] for w in ws[i:i + n])
                    y0 = min(w.box[1] for w in ws[i:i + n]); y1 = max(w.box[3] for w in ws[i:i + n])
                    best, best_c = r, ((x0 + x1) / 2, (y0 + y1) / 2)
    return best_c if best >= 86 else None


def fit(page: OcrPage, anchors: list[dict]) -> Transform | None:
    src, dst = [], []
    for a in anchors:
        c = _find(page, a["text"])
        if c is None:
            continue
        b = a["bbox"]
        src.append(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2))
        dst.append(c)
    if len(src) < 3:
        return None
    s, d = np.array(src, float), np.array(dst, float)
    keep = np.ones(len(s), bool)
    for _ in range(4):
        t = _solve(s[keep], d[keep])
        pred = np.stack([t[0] * s[:, 0] - t[1] * s[:, 1] + t[2], t[1] * s[:, 0] + t[0] * s[:, 1] + t[3]], 1)
        err = np.hypot(*(pred - d).T)
        med = float(np.median(err[keep]))
        new = err < max(6.0, 3 * med)
        if new.sum() < 3 or (new == keep).all():
            break
        keep = new
    t = _solve(s[keep], d[keep])
    pred = np.stack([t[0] * s[:, 0] - t[1] * s[:, 1] + t[2], t[1] * s[:, 0] + t[0] * s[:, 1] + t[3]], 1)
    res = float(np.median(np.hypot(*(pred - d).T)[keep]))
    return Transform(*t, matched=int(keep.sum()), residual=res)


def _solve(s: np.ndarray, d: np.ndarray) -> tuple[float, float, float, float]:
    """Least squares for x' = a x - b y + tx, y' = b x + a y + ty."""
    n = len(s)
    A = np.zeros((2 * n, 4))
    A[0::2] = np.stack([s[:, 0], -s[:, 1], np.ones(n), np.zeros(n)], 1)
    A[1::2] = np.stack([s[:, 1], s[:, 0], np.zeros(n), np.ones(n)], 1)
    sol, *_ = np.linalg.lstsq(A, d.reshape(-1), rcond=None)
    return tuple(float(v) for v in sol)
