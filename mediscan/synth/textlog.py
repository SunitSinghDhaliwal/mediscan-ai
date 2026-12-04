"""Records every string drawn on a synthetic page, with its box, so each generated image carries a full
transcription (not only the form fields). Used by the OCR benchmark set (mediscan.synth.ocrbench).

Page (render.py) and Canvas (canvas.py) draw through `Draw`, which behaves exactly like PIL's ImageDraw and
appends one span per text call: {"text", "bbox": [x0, y0, x1, y1], "hand": bool}. `lines()` groups spans
into horizontally contiguous runs of text, the unit OCR engines report.
"""
from __future__ import annotations

from pathlib import Path

from PIL import ImageDraw

# fonts that stand in for handwriting (canvas.HAND and render.py's "hand" style)
HAND_FONTS = {"DejaVuSans-Oblique.ttf", "Kalam-Regular.ttf", "PatrickHand-Regular.ttf", "Caveat.ttf",
              "ArchitectsDaughter-Regular.ttf"}


class Draw(ImageDraw.ImageDraw):
    def __init__(self, im, mode=None):
        super().__init__(im, mode)
        self.spans: list[dict] = []

    def text(self, xy, text, fill=None, font=None, anchor=None, *args, **kwargs):
        super().text(xy, text, fill, font, anchor, *args, **kwargs)
        s = str(text).strip()
        if s and font is not None:
            box = self.textbbox(xy, str(text), font=font, anchor=anchor)
            self.spans.append({"text": s, "bbox": [round(v, 1) for v in box],
                               "hand": Path(getattr(font, "path", "") or "").name in HAND_FONTS})


def is_deva(s: str) -> bool:
    return any("ऀ" <= ch <= "ॿ" for ch in s)


def lines(spans: list[dict], gap_factor: float = 1.6) -> list[dict]:
    """Group spans into lines: same row (vertical centres close), split where the horizontal gap is wider
    than gap_factor x the text height. Returns [{"text", "bbox", "hand": [per-word 0/1]}] in reading order
    (top to bottom, left to right within a row)."""
    items = sorted((s for s in spans if s["text"].strip()), key=lambda s: (s["bbox"][1] + s["bbox"][3]) / 2)
    rows: list[dict] = []
    for s in items:
        x0, y0, x1, y1 = s["bbox"]
        cy, h = (y0 + y1) / 2, max(1.0, y1 - y0)
        for r in reversed(rows[-12:]):
            if abs(cy - r["cy"]) < 0.5 * min(h, r["h"]) + 1:
                r["spans"].append(s)
                n = len(r["spans"])
                r["cy"] = (r["cy"] * (n - 1) + cy) / n
                r["h"] = max(r["h"], h)
                break
        else:
            rows.append({"cy": cy, "h": h, "spans": [s]})
    out = []
    for r in sorted(rows, key=lambda r: r["cy"]):
        run: list[dict] = []
        for s in sorted(r["spans"], key=lambda s: s["bbox"][0]):
            if run and s["bbox"][0] - max(x["bbox"][2] for x in run) > gap_factor * r["h"]:
                out.append(_line(run))
                run = []
            run.append(s)
        if run:
            out.append(_line(run))
    return out


def _line(run: list[dict]) -> dict:
    words, hand = [], []
    for s in run:
        for w in s["text"].split():
            words.append(w)
            hand.append(1 if s["hand"] else 0)
    return {"text": " ".join(words), "hand": hand,
            "bbox": [min(s["bbox"][0] for s in run), min(s["bbox"][1] for s in run),
                     max(s["bbox"][2] for s in run), max(s["bbox"][3] for s in run)]}


def reading_text(ls: list[dict]) -> str:
    """Reference transcription: one row per output line, runs on the same row joined by a space."""
    rows: list[list[dict]] = []
    for l in ls:
        cy = (l["bbox"][1] + l["bbox"][3]) / 2
        h = l["bbox"][3] - l["bbox"][1]
        if rows and abs(cy - rows[-1][0]["_cy"]) < 0.5 * h:
            rows[-1].append({**l, "_cy": rows[-1][0]["_cy"]})
        else:
            rows.append([{**l, "_cy": cy}])
    return "\n".join(" ".join(x["text"] for x in r) for r in rows)
