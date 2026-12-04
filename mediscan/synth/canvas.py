"""Absolute-position page renderer for fixed-layout forms.

Every filled-in value and every checkbox is recorded with its bounding box, so a generated form comes
with complete ground truth (text fields, checkbox states, table cells) - not only a handful of fields.
"""
from __future__ import annotations

import io
import math
import random
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageFilter, ImageFont

from .textlog import Draw

FONT_DIR = Path(__file__).resolve().parents[1] / "fonts"
PRINT = {"regular": "DejaVuSans.ttf", "bold": "DejaVuSans-Bold.ttf", "mono": "DejaVuSansMono.ttf",
         # extra printed families for the OCR benchmark set (letterheads, receipts, bilingual headers)
         "serif": "DejaVuSerif.ttf", "serif_bold": "DejaVuSerif-Bold.ttf",
         "lsans": "LiberationSans-Regular.ttf", "lsans_bold": "LiberationSans-Bold.ttf",
         "lserif": "LiberationSerif-Regular.ttf", "lserif_bold": "LiberationSerif-Bold.ttf",
         "lmono": "LiberationMono-Regular.ttf", "lmono_bold": "LiberationMono-Bold.ttf",
         "deva": "Lohit-Devanagari.ttf"}
# handwriting-like fonts for filled-in values; "oblique" matches the original dataset's look
HAND = {"oblique": "DejaVuSans-Oblique.ttf", "kalam": "Kalam-Regular.ttf", "patrick": "PatrickHand-Regular.ttf",
        "caveat": "Caveat.ttf", "architect": "ArchitectsDaughter-Regular.ttf"}
HAND_SCALE = {"oblique": 1.0, "kalam": 1.05, "patrick": 1.15, "caveat": 1.35, "architect": 1.0}
BLACK = (20, 20, 24)
INKS = [(25, 35, 140), (20, 20, 90), (30, 30, 35), (15, 60, 150)]


@lru_cache(maxsize=256)
def font(size: int, style: str = "regular") -> ImageFont.FreeTypeFont:
    name = PRINT.get(style) or HAND[style]
    return ImageFont.truetype(str(FONT_DIR / name), size)


@dataclass
class Canvas:
    w: int
    h: int
    hand: str = "oblique"  # font family used for filled-in values
    ink: tuple[int, int, int] = INKS[0]
    tick: str = "x"  # x | tick | fill
    fields: dict[str, dict] = field(default_factory=dict)
    boxes: list[dict] = field(default_factory=list)
    printed: list[dict] = field(default_factory=list)  # printed labels with boxes: registration anchors
    zones: dict[str, list[float]] = field(default_factory=dict)  # where each value may be written

    def __post_init__(self) -> None:
        self.img = Image.new("RGB", (self.w, self.h), (252, 252, 250))
        self.d = Draw(self.img)  # records every string drawn (textlog.py)

    # ---- printed form ---------------------------------------------------------------------------
    def text(self, x: float, y: float, s: str, size: int = 15, style: str = "regular",
             fill: tuple[int, int, int] = BLACK, anchor: str = "la") -> float:
        """Draws printed text; returns the x where it ends."""
        f = font(size, style)
        self.d.text((x, y), s, font=f, fill=fill, anchor=anchor)
        self.printed.append({"text": s, "bbox": list(self.d.textbbox((x, y), s, font=f, anchor=anchor))})
        if anchor[0] == "m":
            return x + f.getlength(s) / 2
        return x + f.getlength(s)

    def line(self, x0: float, y0: float, x1: float, y1: float, width: int = 1) -> None:
        self.d.line([x0, y0, x1, y1], fill=BLACK, width=width)

    def rect(self, x0: float, y0: float, x1: float, y1: float, width: int = 2, fill=None) -> None:
        self.d.rectangle([x0, y0, x1, y1], outline=BLACK, width=width, fill=fill)

    # ---- filled-in values -----------------------------------------------------------------------
    def value(self, key: str, s: str, x: float, y: float, size: int = 17, max_w: float | None = None) -> None:
        """Handwritten-looking value whose top-left is (x, y). Shrinks to fit max_w. Recorded as ground truth."""
        s = str(s)
        if key not in self.zones:
            self.zones[key] = [x - 6, y - 3, x + (max_w or 330) + 8, y + size * 1.4]
        size = int(size * HAND_SCALE[self.hand])
        f = font(size, self.hand)
        while max_w and s and f.getlength(s) > max_w and size > 9:
            size -= 1
            f = font(size, self.hand)
        if s:
            self.d.text((x, y), s, font=f, fill=self.ink)
            x0, y0, x1, y1 = self.d.textbbox((x, y), s, font=f)
            bbox = [x0, y0, x1, y1]
        else:
            bbox = None
        self.fields[key] = {"value": s, "bbox": bbox}

    def labeled(self, key: str, label: str, s: str, x: float, y: float, size: int = 15, vsize: int = 17,
                style: str = "regular", gap: int = 12, underline_to: float | None = None,
                max_w: float | None = None) -> None:
        """'Label:  value' on one line; the value never overlaps the label (a bug in the old dataset)."""
        end = self.text(x, y, label, size, style)
        vx = end + gap
        if underline_to:
            self.line(vx - 4, y + size + 6, underline_to, y + size + 6)
            max_w = max_w or underline_to - vx
        self.value(key, s, vx, y - 3, vsize, max_w)

    def multiline(self, key: str, s: str, x: float, y: float, width: float, line_h: int, lines: int,
                  size: int = 16, rule: bool = True) -> None:
        """Wrapped value over ruled lines; recorded as one field."""
        self.zones[key] = [x, y - 2, x + width, y + lines * line_h]
        f = font(int(size * HAND_SCALE[self.hand]), self.hand)
        words, rows, cur = s.split(), [], ""
        for w_ in words:
            t = f"{cur} {w_}".strip()
            if f.getlength(t) <= width - 10 or not cur:
                cur = t
            else:
                rows.append(cur)
                cur = w_
        if cur:
            rows.append(cur)
        rows = rows[:lines]
        bbox = None
        for i in range(lines):
            ly = y + i * line_h
            if rule:
                self.line(x, ly + line_h - 4, x + width, ly + line_h - 4)
            if i < len(rows):
                self.d.text((x + 4, ly + 2), rows[i], font=f, fill=self.ink)
                b = self.d.textbbox((x + 4, ly + 2), rows[i], font=f)
                bbox = list(b) if bbox is None else [min(bbox[0], b[0]), min(bbox[1], b[1]),
                                                     max(bbox[2], b[2]), max(bbox[3], b[3])]
        self.fields[key] = {"value": " ".join(rows), "bbox": bbox}

    # ---- checkboxes -------------------------------------------------------------------------------
    def checkbox(self, group: str, option: str, checked: bool, x: float, y: float, size: int = 15,
                 label: str | None = None, label_size: int = 13) -> float:
        self.d.rectangle([x, y, x + size, y + size], outline=BLACK, width=2)
        if checked:
            p = 3
            if self.tick == "x":
                self.d.line([x + p, y + p, x + size - p, y + size - p], fill=self.ink, width=3)
                self.d.line([x + p, y + size - p, x + size - p, y + p], fill=self.ink, width=3)
            elif self.tick == "tick":
                self.d.line([x + p, y + size * 0.55, x + size * 0.42, y + size - p, x + size + 3, y - 5],
                            fill=self.ink, width=3)
            else:
                self.d.rectangle([x + 2, y + 2, x + size - 2, y + size - 2], fill=self.ink)
        self.boxes.append({"group": group, "option": option, "checked": checked,
                           "bbox": [x, y, x + size, y + size]})
        lab = option if label is None else label
        return self.text(x + size + 6, y, lab, label_size) if lab else x + size

    def truth(self, groups: dict[str, str]) -> dict:
        """groups: checkbox group -> 'one' (single choice) | 'many'. Folds boxes into field values."""
        out = {k: v["value"] for k, v in self.fields.items()}
        for g, kind in groups.items():
            chosen = [b["option"] for b in self.boxes if b["group"] == g and b["checked"]]
            out[g] = (chosen[0] if chosen else "") if kind == "one" else chosen
        return out

    # ---- scanning ---------------------------------------------------------------------------------
    def scanned(self, rng: random.Random, strength: float = 1.0) -> tuple[Image.Image, float]:
        """Flatbed-scan look. Returns (image, rotation in degrees); boxes are rotated with rotate_box()."""
        angle = rng.uniform(-1.2, 1.2) * strength
        img = self.img.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=(248, 248, 246))
        tint = Image.new("RGB", img.size, (246, 243, 232))
        img = Image.blend(img, tint, 0.15 * strength)
        noise = Image.effect_noise(img.size, rng.uniform(10, 22)).convert("RGB")
        img = Image.blend(img, noise, 0.05 * strength)
        img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.2, 0.6) * strength))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=rng.randint(60, 85))
        buf.seek(0)
        return Image.open(buf).convert("RGB"), angle

    def boxes_after_rotation(self, angle: float) -> tuple[dict, list[dict]]:
        fields = {k: {**v, "bbox": rotate_box(v["bbox"], angle, self.w, self.h)} for k, v in self.fields.items()}
        boxes = [{**b, "bbox": rotate_box(b["bbox"], angle, self.w, self.h)} for b in self.boxes]
        return fields, boxes


def rotate_box(b: list[float] | None, angle: float, w: int, h: int) -> list[int] | None:
    """PIL rotates counter-clockwise about the centre; map a box's corners the same way."""
    if b is None:
        return None
    cx, cy = w / 2, h / 2
    a = math.radians(angle)
    pts = []
    for x, y in ((b[0], b[1]), (b[2], b[1]), (b[0], b[3]), (b[2], b[3])):
        dx, dy = x - cx, y - cy
        pts.append((cx + dx * math.cos(a) + dy * math.sin(a), cy - dx * math.sin(a) + dy * math.cos(a)))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys))]
