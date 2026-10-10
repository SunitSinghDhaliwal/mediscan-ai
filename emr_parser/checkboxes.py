"""Normalise the many ways OCR engines render checkboxes into two sentinels.

Everything downstream only has to understand CHECKED / UNCHECKED, so supporting
a new OCR engine's checkbox style means adding a glyph or a pattern here.
"""
import re

# Private-use code points: they never occur in real OCR text.
CHECKED = ""
UNCHECKED = ""

CHECKED_GLYPHS = "☒☑✅✓✔✗✘⊠⊗▣■◼◉⦿●🗹🗷"
UNCHECKED_GLYPHS = "□☐◻◽▢❑❒❏○◯⚪⬜"

_GLYPHS = str.maketrans(
    {**{g: CHECKED for g in CHECKED_GLYPHS}, **{g: UNCHECKED for g in UNCHECKED_GLYPHS}}
)

_PATTERNS = [
    (re.compile(r":selected:"), CHECKED),  # Azure Document Intelligence
    (re.compile(r":unselected:"), UNCHECKED),
    (re.compile(r"\[\s*[xX✓✔✗✘vV*•]\s*\]"), CHECKED),  # [x] [✓] [v]
    (re.compile(r"\[\s*\]"), UNCHECKED),  # [ ]
    (re.compile(r"\(\s*[xX✓✔✗✘•*]\s*\)"), CHECKED),  # (x) (•)
    (re.compile(r"\(\s*\)"), UNCHECKED),  # ( )
]

# A ticked box that OCR read as a plain letter: "□Male X Female". Only applied on
# lines that already contain boxes, and only before a capitalised option.
_LONE_X = re.compile(r"(?<!\S)[xX](?=\s+[A-Z(])")


def normalize(text: str) -> str:
    for pattern, sentinel in _PATTERNS:
        text = pattern.sub(sentinel, text)
    text = text.translate(_GLYPHS)
    return "\n".join(
        _LONE_X.sub(CHECKED, line) if CHECKED in line or UNCHECKED in line else line
        for line in text.split("\n")
    )
