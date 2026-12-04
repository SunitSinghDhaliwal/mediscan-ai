"""Image loading and clean-up (OpenCV): PDF/image bytes -> resized, straightened, contrast-corrected BGR pages."""
from __future__ import annotations

import cv2
import numpy as np


def load(data: bytes, max_side: int = 2400) -> list[np.ndarray]:
    """Returns one BGR image per page. PDFs are rendered at 200 dpi (needs pymupdf)."""
    if data[:5] == b"%PDF-":
        import pymupdf as fitz

        pages = []
        with fitz.open(stream=data, filetype="pdf") as doc:
            for page in doc:
                pix = page.get_pixmap(dpi=200)
                arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)
                pages.append(cv2.cvtColor(arr, cv2.COLOR_RGB2BGR if pix.n == 3 else cv2.COLOR_RGBA2BGR))
        return [_limit(p, max_side) for p in pages]
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("not an image or PDF")
    return [_limit(img, max_side)]


MAX_PAGES = 10  # longer PDFs are cut here (and the cut is reported); each page is one OCR call
PAGE_GAP = 24  # pixels between stacked pages


def preprocess(img: np.ndarray) -> np.ndarray:
    """One page ready for OCR: straightened (deskew) and, if it is faded, contrast-corrected. Size was
    already limited in load()."""
    return correct_contrast(deskew(img)[0])[0]


def load_pages(data: bytes) -> tuple[list[np.ndarray], int]:
    """Every page, preprocessed, up to MAX_PAGES. Returns (pages, total page count in the file)."""
    pages = load(data)
    return [preprocess(p) for p in pages[:MAX_PAGES]], len(pages)


def stack(pages: list[np.ndarray]) -> tuple[np.ndarray, list[int]]:
    """Pages one under another on a white sheet, so a multi-page PDF is one tall image whose coordinates the
    extraction (and the review screen's boxes) can use. Returns (image, y offset of each page)."""
    if len(pages) == 1:
        return pages[0], [0]
    width = max(p.shape[1] for p in pages)
    height = sum(p.shape[0] for p in pages) + PAGE_GAP * (len(pages) - 1)
    out = np.full((height, width, 3), 255, np.uint8)
    offsets, y = [], 0
    for p in pages:
        out[y:y + p.shape[0], : p.shape[1]] = p
        offsets.append(y)
        y += p.shape[0] + PAGE_GAP
    return out, offsets


def document_image(data: bytes, rotations: list[int] | None = None) -> np.ndarray:
    """The image the extraction coordinates refer to: all pages, straightened, turned upright as the engine
    turned them (its result's "rotations") and stacked."""
    pages = load_pages(data)[0]
    if rotations:
        pages = [turn(p, k) for p, k in zip(pages, list(rotations) + [0] * len(pages))]
    return stack(pages)[0]


_TURN = {1: cv2.ROTATE_90_CLOCKWISE, 2: cv2.ROTATE_180, 3: cv2.ROTATE_90_COUNTERCLOCKWISE}


def turn(img: np.ndarray, k: int) -> np.ndarray:
    """The page turned k quarter turns clockwise."""
    return cv2.rotate(img, _TURN[k % 4]) if k % 4 else img


def upright_turns(img: np.ndarray) -> int:
    """Quarter turns clockwise that put a sideways or upside-down page upright (0 when it already is, or when
    it can't tell). Each of the four ways is read with Tesseract on a small copy, and the one with the most
    confidently read words wins, only if it wins clearly: an upright page is never turned on a weak hint.
    (Tesseract's own orientation detection turned upright forms upside down on the benchmark set.)"""
    import re

    import pytesseract

    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    s = 1400 / max(g.shape[:2])
    if s < 1:
        g = cv2.resize(g, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)

    def score(k: int) -> int:
        d = pytesseract.image_to_data(turn(g, k), config="--psm 6", output_type=pytesseract.Output.DICT)
        return sum(1 for t, c in zip(d["text"], d["conf"])
                   if float(c) >= 70 and re.fullmatch(r"[A-Za-z]{3,}", str(t).strip()))

    scores = {k: score(k) for k in range(4)}
    best = max(scores, key=lambda k: (scores[k], k == 0))
    return best if best and scores[best] >= max(8, 2 * scores[0] + 3) else 0


def _limit(img: np.ndarray, max_side: int) -> np.ndarray:
    h, w = img.shape[:2]
    s = max_side / max(h, w)
    return cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else img


def skew_angle(img: np.ndarray) -> float:
    """Angle (degrees) of the page's long near-horizontal lines (table rules, underlines)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    edges = cv2.Canny(gray, 60, 180)
    w = gray.shape[1]
    lines = cv2.HoughLinesP(edges, 1, np.pi / 1800, threshold=120, minLineLength=w // 5, maxLineGap=8)
    if lines is None:
        return 0.0
    angles = []
    for x0, y0, x1, y1 in lines.reshape(-1, 4):
        a = np.degrees(np.arctan2(y1 - y0, x1 - x0))
        if abs(a) < 5:
            angles.append(a)
    return float(np.median(angles)) if len(angles) >= 3 else 0.0


def deskew(img: np.ndarray) -> tuple[np.ndarray, float]:
    a = skew_angle(img)
    if abs(a) < 0.08:
        return img, 0.0
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), a, 1.0)
    out = cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_CUBIC, borderValue=(250, 250, 250))
    return out, a


LOW_CONTRAST = 100  # paper minus ink, in grey levels; the clean demo scans measure 139-240


def contrast(img: np.ndarray) -> tuple[float, float]:
    """(ink level, paper level): the darkest 0.3% of the page and its median, after a light blur so single
    noisy pixels don't count as ink."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    g = cv2.GaussianBlur(gray, (3, 3), 0)[::2, ::2]
    ink, paper = np.percentile(g, (0.3, 50))
    return float(ink), float(paper)


def correct_contrast(img: np.ndarray) -> tuple[np.ndarray, bool]:
    """Faded, grey or under-exposed scans: stretch the ink-to-paper range back to black-on-white, then even
    out local contrast (CLAHE on lightness). Pages with normal contrast are returned untouched, so clean
    scans read exactly as before. Returns (image, corrected?)."""
    ink, paper = contrast(img)
    if paper - ink >= LOW_CONTRAST or paper - ink < 8:  # fine already, or a blank page
        return img, False
    scale = 255.0 / (paper - ink)
    out = np.clip((img.astype(np.float32) - ink) * scale, 0, 255).astype(np.uint8)
    lab = cv2.cvtColor(out if out.ndim == 3 else cv2.cvtColor(out, cv2.COLOR_GRAY2BGR), cv2.COLOR_BGR2LAB)
    lab[:, :, 0] = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[:, :, 0])
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR), True


def ink_fraction(gray: np.ndarray, box: tuple[float, float, float, float], shrink: float = 0.22) -> float:
    """Fraction of dark pixels inside a box (shrunk to skip its border) - the checkbox reader."""
    x0, y0, x1, y1 = box
    dx, dy = (x1 - x0) * shrink, (y1 - y0) * shrink
    xa, ya, xb, yb = int(round(x0 + dx)), int(round(y0 + dy)), int(round(x1 - dx)), int(round(y1 - dy))
    h, w = gray.shape[:2]
    xa, ya, xb, yb = max(0, xa), max(0, ya), min(w, xb), min(h, yb)
    if xb <= xa or yb <= ya:
        return 0.0
    crop = gray[ya:yb, xa:xb]
    return float((crop < 140).mean())


def snap_square(gray: np.ndarray, box: tuple[float, float, float, float], search: float = 10) -> tuple | None:
    """Find the printed checkbox square near an expected position; returns its box or None."""
    x0, y0, x1, y1 = box
    size = (x1 - x0 + y1 - y0) / 2
    h, w = gray.shape[:2]
    xa, ya = max(0, int(x0 - search)), max(0, int(y0 - search))
    xb, yb = min(w, int(x1 + search)), min(h, int(y1 + search))
    crop = gray[ya:yb, xa:xb]
    if crop.size == 0:
        return None
    bw = cv2.adaptiveThreshold(crop, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 15, 8)
    contours, _ = cv2.findContours(bw, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    best, best_d = None, 1e9
    for c in contours:
        bx, by, bw_, bh = cv2.boundingRect(c)
        if not (0.65 * size <= bw_ <= 1.4 * size and 0.65 * size <= bh <= 1.4 * size):
            continue
        if abs(bw_ - bh) > 0.3 * size:
            continue
        d = abs(xa + bx - x0) + abs(ya + by - y0)
        if d < best_d:
            best, best_d = (xa + bx, ya + by, xa + bx + bw_, ya + by + bh), d
    return best


def remove_rules(img: np.ndarray) -> np.ndarray:
    """Grayscale page with table borders and underlines whited out - Tesseract reads ruled tables
    badly otherwise. Unlimited-OCR gets the original image."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img.copy()
    bw = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 25, 15)
    w = gray.shape[1]
    horiz = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (max(30, w // 40), 1)))
    vert = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(25, w // 45))))
    mask = cv2.dilate(horiz | vert | box_walls(bw, horiz), np.ones((3, 3), np.uint8))
    out = gray.copy()
    out[mask > 0] = 255
    return out


def box_walls(bw: np.ndarray, horiz: np.ndarray) -> np.ndarray:
    """The short vertical walls of character boxes ("write one capital per box" fields on official forms) and of
    small table cells: vertical strokes that run from one printed horizontal line to the next. Tesseract reads
    those walls as letters (|, l, I, 1), so "B|A|N|S|A|L" comes out as "BlalNlslalL". A handwritten or printed
    letter inside a box doesn't touch both lines, so letters are kept."""
    h = bw.shape[0]
    k = max(8, round(h * 0.005))
    short = cv2.morphologyEx(bw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, k)))
    n, _, stats, _ = cv2.connectedComponentsWithStats(short, connectivity=8)
    out = np.zeros_like(bw)
    hl = cv2.dilate(horiz, np.ones((5, 3), np.uint8))  # a little slack where the wall meets the line
    for i in range(1, n):
        x, y, cw, ch = stats[i, :4]
        if cw > 6 or ch > h * 0.06:  # thick strokes are ink; long ones were already removed as rules
            continue
        top = hl[max(0, y - 3):y + 3, x:x + cw].any()
        bottom = hl[max(0, y + ch - 3):min(h, y + ch + 3), x:x + cw].any()
        if top and bottom:
            out[y:y + ch, x:x + cw] = 255
    return out
