"""Turn OCR output (HTML tables, Markdown tables or plain lines) into rows of cells."""
import re
from dataclasses import dataclass
from html.parser import HTMLParser

from .checkboxes import CHECKED, UNCHECKED, normalize


@dataclass
class Cell:
    text: str
    colspan: int = 1


# DeepSeek-OCR / GOT-style grounding tokens: <|det|>table [x, y, ...]<|/det|>, <|ref|>...
_OCR_TAGS = re.compile(r"<\|det\|>.*?<\|/det\|>|<\|/?[a-z_]+\|>", re.S)
_BREAKS = {"br", "p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6"}
_PLACEHOLDER = re.compile(r"_{2,}|\.{4,}")  # blank write-in lines: "Name: ______"
_MD_SEPARATOR = re.compile(r"^\s*:?-{2,}:?\s*$")


def read_rows(text: str) -> list[list[Cell]]:
    builder = _GridBuilder()
    builder.feed(_OCR_TAGS.sub("\n", text))
    builder.close()
    builder.finish()
    return builder.rows


def _clean(text: str) -> str:
    lines = (" ".join(_PLACEHOLDER.sub(" ", line).split()) for line in normalize(text).split("\n"))
    return "\n".join(line for line in lines if line)


def _text_row(line: str) -> list[Cell] | None:
    """A line outside any <table>: a pipe-separated row or a single-cell row."""
    line = re.sub(r"^#{1,6}\s+", "", line.strip())  # Markdown heading marks
    if not line:
        return None
    if "|" in line:
        parts = line.strip("|").split("|")
        if all(_MD_SEPARATOR.match(p) for p in parts):
            return None
        return [Cell(_clean(p)) for p in parts]
    return [Cell(_clean(line))]


def _int(value: str | None) -> int:
    try:
        return max(1, int(value or 1))
    except ValueError:
        return 1


class _GridBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows: list[list[Cell]] = []
        self._row: list[Cell] | None = None
        self._cell: list[str] | None = None
        self._colspan = 1
        self._loose: list[str] = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "table":
            self._flush_loose()
        elif tag == "tr":
            self._close_row()
            self._row = []
        elif tag in ("td", "th"):
            self._close_cell()  # tolerate omitted </td>
            self._cell, self._colspan = [], _int(attrs.get("colspan"))
        elif tag == "input" and (attrs.get("type") or "").lower() in ("checkbox", "radio"):
            self._write(CHECKED if "checked" in attrs else UNCHECKED)
        elif tag in _BREAKS:
            self._write("\n")

    def handle_endtag(self, tag):
        if tag in ("td", "th"):
            self._close_cell()
        elif tag in ("tr", "table"):
            self._close_row()
        elif tag in _BREAKS:
            self._write("\n")

    def handle_data(self, data):
        self._write(data)

    def finish(self):
        self._close_row()
        self._flush_loose()

    def _write(self, text):
        (self._cell if self._cell is not None else self._loose).append(text)

    def _close_cell(self):
        if self._cell is None:
            return
        if self._row is None:
            self._row = []
        self._row.append(Cell(_clean("".join(self._cell)), self._colspan))
        self._cell = None

    def _close_row(self):
        self._close_cell()
        if self._row:
            self.rows.append(self._row)
        self._row = None

    def _flush_loose(self):
        for line in "".join(self._loose).splitlines():
            row = _text_row(line)
            if row:
                self.rows.append(row)
        self._loose = []
