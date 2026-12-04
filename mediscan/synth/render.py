"""Minimal flow-layout page renderer (Pillow): text, wrapped paragraphs, bordered tables, checkboxes,
plus a 'scanner' pass that adds skew, noise, blur and JPEG artefacts."""
import io
import random
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageFilter, ImageFont

from .textlog import Draw

W, H = 1654, 2339  # A4 at 200 dpi
MARGIN = 100
INK = (25, 25, 30)

_BUNDLED = Path(__file__).resolve().parents[1] / "fonts"
_FONT_DIRS = [_BUNDLED, Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/msttcorefonts"),
              Path("/System/Library/Fonts/Supplemental"), Path("/Library/Fonts")]
_FONTS = {  # style -> candidate file names (Windows / Linux msttcorefonts / macOS)
    "regular": ["DejaVuSans.ttf", "arial.ttf", "Arial.ttf"],
    "bold": ["DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf", "Arial_Bold.ttf"],
    "hand": ["DejaVuSans-Oblique.ttf", "comic.ttf", "Comic Sans MS.ttf", "Comic_Sans_MS.ttf"],
    "mono": ["DejaVuSansMono.ttf"],
}
_FALLBACK = {"regular": "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
             "bold": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "hand": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf"}


@lru_cache
def font(size: int, style: str = "regular") -> ImageFont.FreeTypeFont:
    for d in _FONT_DIRS:
        for name in _FONTS[style]:
            if (d / name).is_file():
                return ImageFont.truetype(str(d / name), size)
    if Path(_FALLBACK[style]).is_file():
        return ImageFont.truetype(_FALLBACK[style], size)
    print("warning: Arial not found, using Pillow's default font", file=sys.stderr)
    return ImageFont.load_default(size)


@dataclass
class Box:
    """An inline checkbox followed by its label."""
    label: str
    checked: bool


Segment = str | Box  # cell / line content is a list of segments


class Page:
    def __init__(self, tick_style: str = "x"):
        self.img = Image.new("RGB", (W, H), "white")
        self.d = Draw(self.img)  # records every string drawn (textlog.py)
        self.y = MARGIN
        self.tick_style = tick_style  # "x" or "tick"

    # ---- primitives ---------------------------------------------------------------------------
    def _wrap(self, text: str, f: ImageFont.FreeTypeFont, width: int) -> list[str]:
        lines: list[str] = []
        for para in text.split("\n"):
            line = ""
            for word in para.split(" "):
                trial = f"{line} {word}".strip()
                if f.getlength(trial) <= width or not line:
                    line = trial
                else:
                    lines.append(line)
                    line = word
            lines.append(line)
        return lines

    def _box(self, x: int, y: int, size: int, checked: bool) -> None:
        self.d.rectangle([x, y, x + size, y + size], outline=INK, width=2)
        if not checked:
            return
        p = 4
        if self.tick_style == "x":
            self.d.line([x + p, y + p, x + size - p, y + size - p], fill=INK, width=3)
            self.d.line([x + p, y + size - p, x + size - p, y + p], fill=INK, width=3)
        else:
            self.d.line([x + p, y + size * 0.55, x + size * 0.42, y + size - p, x + size + 2, y - 4], fill=INK, width=3)

    def _flow(self, segments: list[Segment], x: int, y: int, width: int, f: ImageFont.FreeTypeFont,
              hand: ImageFont.FreeTypeFont | None = None, draw: bool = True) -> int:
        """Lay segments out left-to-right with wrapping; returns the height used. Text after a ':' in a
        string segment is drawn in `hand` (a filled-in value) when given."""
        line_h = int(f.size * 1.35)
        cx, cy = x, y
        for seg in segments:
            if isinstance(seg, Box):
                size = int(f.size * 0.8)
                need = size + 8 + f.getlength(seg.label) + 22
                if cx + need > x + width and cx > x:
                    cx, cy = x, cy + line_h
                if draw:
                    self._box(int(cx), int(cy + (line_h - size) / 2 - 2), size, seg.checked)
                    self.d.text((cx + size + 8, cy), seg.label, font=f, fill=INK)
                cx += need
                continue
            label, sep, value = seg.partition(": ") if hand else (seg, "", "")
            for text, fnt in ((label + sep, f), (value, hand or f)):
                for i, word in enumerate(text.split(" ")):
                    if not word:
                        continue
                    piece = word + " "
                    wlen = fnt.getlength(piece)
                    if cx + wlen > x + width and cx > x:
                        cx, cy = x, cy + line_h
                    if draw:
                        self.d.text((cx, cy + (f.size - fnt.size)), piece, font=fnt, fill=INK)
                    cx += wlen
        return cy - y + line_h

    # ---- flow API (advances self.y) ----------------------------------------------------------
    def gap(self, h: int = 20) -> None:
        self.y += h

    def text(self, s: str, size: int = 26, bold: bool = False, align: str = "left", style: str | None = None) -> None:
        f = font(size, style or ("bold" if bold else "regular"))
        for line in self._wrap(s, f, W - 2 * MARGIN):
            w = f.getlength(line)
            x = {"left": MARGIN, "center": (W - w) / 2, "right": W - MARGIN - w}[align]
            self.d.text((x, self.y), line, font=f, fill=INK)
            self.y += int(size * 1.35)

    def pair_line(self, left: str, right: str, size: int = 26, bold: bool = False) -> None:
        f = font(size, "bold" if bold else "regular")
        self.d.text((MARGIN, self.y), left, font=f, fill=INK)
        self.d.text((W - MARGIN - f.getlength(right), self.y), right, font=f, fill=INK)
        self.y += int(size * 1.35)

    def hr(self, width: int = 3) -> None:
        self.y += 6
        self.d.line([MARGIN, self.y, W - MARGIN, self.y], fill=INK, width=width)
        self.y += 14

    def section(self, title: str, size: int = 28) -> None:
        self.gap(10)
        self.text(title, size=size, bold=True)
        self.gap(4)

    def para(self, s: str, size: int = 25, label: str | None = None) -> None:
        if label:
            self.text(label, size=size, bold=True)
        self.text(s, size=size)
        self.gap(6)

    def segments(self, segs: list[Segment], size: int = 26) -> None:
        self.y += self._flow(segs, MARGIN, self.y, W - 2 * MARGIN, font(size))

    def table(self, rows: list[list[str | list[Segment]]], widths: list[float], size: int = 24,
              header: bool = True, heads: set[int] | None = None, hand_values: bool = False,
              pad: int = 10) -> None:
        """rows of cells; a cell is text or a list of segments. widths are fractions of the line width.
        A row with fewer cells than columns widens its first cell (like colspan). `heads` marks
        extra heading rows (bold, shaded); row 0 is one when header=True. hand_values draws the text
        after "Label: " in a handwriting font, like a filled-in form."""
        total = W - 2 * MARGIN
        col_w = [int(total * w) for w in widths]
        f, fb = font(size), font(size, "bold")
        hand = font(size + 2, "hand") if hand_values else None
        for r, row in enumerate(rows):
            extra = len(col_w) - len(row)
            widths_r = [sum(col_w[: extra + 1])] + col_w[extra + 1:]
            cells = list(zip(row, widths_r))
            is_head = (header and r == 0) or r in (heads or set())
            heights = []
            for cell, cw in cells:
                segs = [cell] if isinstance(cell, str) else cell
                heights.append(self._flow(segs, 0, 0, cw - 2 * pad, fb if is_head else f,
                                          None if is_head else hand, draw=False))
            row_h = max(heights) + 2 * pad
            x = MARGIN
            for (cell, cw) in cells:
                if is_head:
                    self.d.rectangle([x, self.y, x + cw, self.y + row_h], fill=(232, 232, 232))
                self.d.rectangle([x, self.y, x + cw, self.y + row_h], outline=INK, width=2)
                segs = [cell] if isinstance(cell, str) else cell
                self._flow(segs, x + pad, self.y + pad, cw - 2 * pad, fb if is_head else f,
                           None if is_head else hand)
                x += cw
            self.y += row_h
        self.gap(16)

    def footer(self, s: str) -> None:
        f = font(18)
        self.d.text(((W - f.getlength(s)) / 2, H - 60), s, font=f, fill=(110, 110, 110))

    # ---- output --------------------------------------------------------------------------------
    def save(self, path: Path, rng: random.Random, scan: bool = True) -> None:
        img = self.img
        if scan:
            img = scanned(img, rng)
        img.save(path)


def scanned(img: Image.Image, rng: random.Random) -> Image.Image:
    """Look like a flatbed scan: slight skew, paper tint, sensor noise, softness, JPEG artefacts."""
    angle = rng.uniform(-1.2, 1.2)
    img = img.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=(250, 250, 248))
    tint = Image.new("RGB", img.size, (246, 243, 232))
    img = Image.blend(img, tint, 0.18)
    noise = Image.effect_noise(img.size, rng.uniform(10, 22)).convert("RGB")
    img = Image.blend(img, noise, 0.06)
    img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 0.7)))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=rng.randint(55, 75))
    buf.seek(0)
    return Image.open(buf).convert("RGB")
