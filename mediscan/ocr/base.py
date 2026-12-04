"""Common OCR result format. Every backend (Unlimited-OCR on GPU, Tesseract on CPU) is converted to this,
so extraction never depends on which engine ran."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

Box = tuple[float, float, float, float]  # x0, y0, x1, y1 in image pixels


@dataclass
class Word:
    text: str
    box: Box
    conf: float  # 0..1


@dataclass
class Line:
    words: list[Word]
    block: str = "text"  # layout type when the engine reports one (title, table, text, ...)

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def box(self) -> Box:
        return (min(w.box[0] for w in self.words), min(w.box[1] for w in self.words),
                max(w.box[2] for w in self.words), max(w.box[3] for w in self.words))

    @property
    def conf(self) -> float:
        return sum(w.conf for w in self.words) / len(self.words) if self.words else 0.0


@dataclass
class OcrPage:
    width: int
    height: int
    lines: list[Line]
    engine: str
    raw: str = ""  # engine's own output (markdown / det-tagged text), kept for debugging and display
    tables: list[list[list[str]]] = field(default_factory=list)  # tables the engine returned as structure
    ms: int = 0

    @property
    def text(self) -> str:
        return "\n".join(l.text for l in self.lines)

    def words(self) -> list[Word]:
        return [w for l in self.lines for w in l.words]

    def to_json(self) -> dict:
        return {"width": self.width, "height": self.height, "engine": self.engine, "ms": self.ms,
                "lines": [{"block": l.block, "words": [[w.text, [round(v) for v in w.box], round(w.conf, 3)]
                                                       for w in l.words]} for l in self.lines],
                "tables": self.tables, "raw": self.raw}

    @classmethod
    def from_json(cls, d: dict) -> "OcrPage":
        lines = [Line([Word(t, tuple(b), c) for t, b, c in l["words"]], l.get("block", "text")) for l in d["lines"]]
        return cls(d["width"], d["height"], lines, d["engine"], d.get("raw", ""), d.get("tables", []), d.get("ms", 0))


def merge(pages: list[OcrPage], offsets: list[int], width: int, height: int) -> OcrPage:
    """Join the OCR of a multi-page document into one page, shifting each page's boxes down by its offset
    in the stacked image (see extract.image.stack)."""
    if len(pages) == 1:
        return pages[0]
    lines = [Line([Word(w.text, (w.box[0], w.box[1] + dy, w.box[2], w.box[3] + dy), w.conf) for w in l.words], l.block)
             for p, dy in zip(pages, offsets) for l in p.lines]
    engines = list(dict.fromkeys(p.engine for p in pages))
    return OcrPage(width, height, lines, " + ".join(engines), raw="\n<PAGE>\n".join(p.raw for p in pages),
                   tables=[t for p in pages for t in p.tables], ms=sum(p.ms for p in pages))


def norm(s: str) -> str:
    """Lower-case, strip punctuation that OCR adds or drops around labels."""
    s = s.lower().replace("’", "'")
    s = re.sub(r"[^a-z0-9/#%.+&-]+", " ", s)
    return re.sub(r"\s+", " ", s).strip(" .")
