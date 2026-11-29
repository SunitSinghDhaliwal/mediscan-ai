"""Unlimited-OCR backend: calls ocr_server/ (on the GPU machine or a Kaggle tunnel) and converts its
grounded output into the common OcrPage.

The model returns blocks like  <|det|>text [x1, y1, x2, y2]<|/det|>Last Name: Chavez  with boxes on a 0-999
grid. Tables come back as HTML or as tab-separated rows. Block boxes are exact; word boxes inside a block
are spread by character position, which is close enough to assign words to form zones.
"""
from __future__ import annotations

import html
import re
import time

import httpx

from .base import Line, OcrPage, Word

DET = re.compile(r"<\|det\|>\s*([a-zA-Z_]+)\s*\[\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*\]\s*<\|/det\|>")
REF = re.compile(r"<\|/?ref\|>")


def _cells_html(s: str) -> list[list[str]]:
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", s, flags=re.S | re.I):
        cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, flags=re.S | re.I)
        rows.append([html.unescape(re.sub(r"<[^>]+>", " ", c)).strip() for c in cells])
    return rows


def _line(cells: list[str], box: tuple[float, float, float, float], block: str) -> Line | None:
    x0, y0, x1, y1 = box
    cells = [c for c in cells]
    n = max(1, len(cells))
    cw = (x1 - x0) / n
    words = []
    for i, cell in enumerate(cells):
        toks = cell.split()
        if not toks:
            continue
        total = sum(len(t) + 1 for t in toks)
        pos = 0
        for t in toks:
            a = x0 + i * cw + cw * pos / total
            b = x0 + i * cw + cw * (pos + len(t)) / total
            words.append(Word(t, (a, y0, b, y1), 0.95))
            pos += len(t) + 1
    return Line(words, block) if words else None


def parse(text: str, width: int, height: int) -> OcrPage:
    text = REF.sub("", text)
    sx, sy = width / 999, height / 999
    lines: list[Line] = []
    tables: list[list[list[str]]] = []
    marks = list(DET.finditer(text))
    if not marks:  # no grounding: plain markdown, one line per row, no geometry
        for i, row in enumerate(l for l in text.splitlines() if l.strip()):
            ln = _line([row], (0, i * 20, width, i * 20 + 18), "text")
            if ln:
                lines.append(ln)
        return OcrPage(width, height, lines, "unlimited", raw=text)
    for i, m in enumerate(marks):
        kind = m.group(1).lower()
        bx = (float(m.group(2)) * sx, float(m.group(3)) * sy, float(m.group(4)) * sx, float(m.group(5)) * sy)
        body = text[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(text)].strip("\n")
        if "<table" in body.lower() or "<tr" in body.lower():
            rows = _cells_html(body)
        elif "\t" in body or kind == "table":
            rows = [r.split("\t") for r in body.splitlines() if r.strip()]
        else:
            rows = [[r] for r in body.splitlines() if r.strip()]
        if kind == "table" or len(rows[0] if rows else []) > 1:
            tables.append(rows)
        if not rows:
            continue
        h = (bx[3] - bx[1]) / len(rows)
        for j, cells in enumerate(rows):
            ln = _line(cells, (bx[0], bx[1] + j * h, bx[2], bx[1] + (j + 1) * h), kind)
            if ln:
                lines.append(ln)
    return OcrPage(width, height, lines, "unlimited", raw=text, tables=tables)


def run(data: bytes, filename: str, url: str, width: int, height: int, timeout: float = 600) -> OcrPage:
    t0 = time.perf_counter()
    r = httpx.post(f"{url.rstrip('/')}/ocr", files={"file": (filename, data, "application/octet-stream")},
                   timeout=timeout)
    r.raise_for_status()
    page = parse(r.json()["text"], width, height)
    page.ms = int((time.perf_counter() - t0) * 1000)
    return page


def health(url: str) -> dict | None:
    try:
        r = httpx.get(f"{url.rstrip('/')}/health", timeout=4)
        return r.json() if r.status_code == 200 else None
    except httpx.HTTPError:
        return None
