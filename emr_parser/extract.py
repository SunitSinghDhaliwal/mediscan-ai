"""Turn rows of cells into labelled fields, grouped by form section.

This layer knows nothing about any particular form. It recognises:
  * section headings        a row whose only cell is a short bare phrase
  * "Label: value" pairs    several per cell are allowed ("State: ND Zip: 63984")
  * checkbox groups         "Label: □A ☒B", "Question? □Yes ☒No", unlabeled "□Male ☒Female",
                            a label in one cell with its boxes in the next,
                            a prompt on one row with its boxes on the next
  * key/value cells         "Occupation" | "Chef" (no colon)
  * follow-up questions     "If yes, list medications:" is linked to the choice before it
"""
import re
from dataclasses import dataclass, field as dc_field

from .checkboxes import CHECKED, UNCHECKED
from .grid import Cell, read_rows


@dataclass
class Option:
    label: str
    checked: bool


@dataclass
class Field:
    label: str | None
    value: str = ""
    options: list[Option] | None = None  # None = text field, list = checkbox group
    multi: bool = False  # "check all that apply"
    section: str = ""
    row: int = 0
    parent: "Field | None" = dc_field(default=None, repr=False)  # the question an "If yes, ..." answers

    @property
    def is_choice(self) -> bool:
        return self.options is not None

    @property
    def selected(self) -> list[str]:
        return [o.label for o in self.options or [] if o.checked]


@dataclass
class Form:
    fields: list[Field] = dc_field(default_factory=list)
    sections: list[str] = dc_field(default_factory=list)
    statements: list[str] = dc_field(default_factory=list)


@dataclass
class _Bare:  # text with no colon and no boxes: a heading, a question, a label or a value
    text: str


@dataclass
class _Blank:  # an empty cell
    pass


@dataclass
class _Prompt:  # a question whose boxes come later ("High-risk conditions? (Check all that apply)")
    text: str


# Words that commonly make up form labels. Used only to find where one label starts
# when several "Label: value" pairs are squashed into one cell.
_LABEL_WORDS = set(
    """name phone number contact emergency method preferred date of birth address email e-mail
    zip code postal policy group member id insurance relationship to patient primary reason for
    visit city state home work cell mobile street signature pharmacy provider holder policyholder
    social security ssn marital status gender sex pronouns race ethnicity language occupation
    employer referring physician doctor guardian last first middle full dob age height weight
    blood type allergies medications history medical family surgical""".split()
)
_COLON = re.compile(r"(?<=\S):(?=\s|$)")
_BOX_SPLIT = re.compile(f"([{CHECKED}{UNCHECKED}])")
_PROMPT = re.compile(
    r"\?\s*(\(.*\))?\s*$|\b(check|select|mark|tick) all\b|all that apply|\b(choose|select) one\b", re.I
)
_MULTI = re.compile(r"all that apply|\b(check|select|mark|tick) all\b", re.I)
_FOLLOW_UP = re.compile(
    r"^\s*(if\s+(yes|no|so|other|checked|applicable|positive)\b|please\s+(describe|explain|specify|list)\b)", re.I
)
_FOLLOW_UP_IN_OPTION = re.compile(r"\bif\s+(yes|no|so|other|checked|applicable)\b.*$", re.I)


def normalize_label(text: str) -> str:
    """'DOB (MM/DD/YYYY)' -> 'dob', 'If yes, list medications:' -> 'list medications'."""
    text = re.sub(r"\(.*?\)", " ", text.lower()).replace("&", " and ")
    text = re.sub(r"^\s*if\s+(yes|no|so|other|checked|applicable|positive)\b,?\s*(please\s+)?", "", text)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def normalize_option(text: str) -> str:
    """'She / Her' -> 'she/her'."""
    return " ".join(re.sub(r"\s*/\s*", "/", text.lower()).split())


def extract(source: str | list[list[Cell]]) -> Form:
    rows = read_rows(source) if isinstance(source, str) else source
    builder = _Builder()
    for index, row in enumerate(rows):
        builder.add_row(index, row)
    builder.finish()
    return builder.form


# ---------------------------------------------------------------- cell level


def _looks_like_label(text: str) -> bool:
    text = text.strip()
    return bool(text) and text[0].isalpha() and len(text.split()) <= 8 and not text.endswith(".")


def _is_heading(text: str) -> bool:
    return len(text.split()) <= 8 and not text.endswith((".", ":")) and not _PROMPT.search(text)


def _label_suffix_len(words: list[str]) -> int:
    """How many trailing words form the next label: ['ND', 'Zip'] -> 1, ['Pharmacy', 'Phone', 'Number'] -> 3."""
    n = 1
    while n < len(words) and words[-n].startswith("("):  # "DOB (MM/DD/YYYY)"
        n += 1
    if not words or not words[-n][:1].isupper():
        return 0
    while n < len(words) - 1 and words[-n - 1].lower().strip("(),/") in _LABEL_WORDS:
        n += 1
    return n


def _text_items(text: str) -> list:
    """Split box-free text into Field(label, value) pairs, or a single _Bare."""
    text = text.strip()
    if not text:
        return []
    colons = [m.start() for m in _COLON.finditer(text)]
    if not colons or not _looks_like_label(text[: colons[0]]):
        return [_Bare(text)]
    items, label, start = [], text[: colons[0]].strip(), colons[0] + 1
    for colon in colons[1:]:
        words = text[start:colon].split()
        n = _label_suffix_len(words)
        if n:  # otherwise the colon belongs to the value
            items.append(Field(label, " ".join(words[:-n])))
            label, start = " ".join(words[-n:]), colon + 1
    items.append(Field(label, text[start:].strip()))
    return items


def _split_option(text: str) -> tuple[str, str | None]:
    """'F Pronouns:' -> ('F', 'Pronouns'): the label of the next group glued to an option."""
    if not text.endswith(":"):
        return text, None
    words = text[:-1].split()
    n = _label_suffix_len(words)
    if 0 < n < len(words):
        return " ".join(words[:-n]), " ".join(words[-n:])
    return text[:-1].strip(), None  # "Other:" -> "Other"


def _parse_line(line: str) -> list:
    parts = _BOX_SPLIT.split(line)
    items = _text_items(parts[0])
    if len(parts) == 1:
        return items

    # The text right before the first box labels the group: "Method:", "Treated before?"
    label = None
    if items and isinstance(items[-1], Field) and not items[-1].value:
        label = items.pop().label
    elif items and isinstance(items[-1], _Bare):
        label = items.pop().text

    group, trailing = Field(label, options=[]), []

    def close(group):
        if group.options:
            items.append(group)
        elif group.label:
            items.append(_Prompt(group.label))

    for mark, raw in zip(parts[1::2], parts[2::2]):
        text = raw.strip()
        follow = _FOLLOW_UP_IN_OPTION.search(text)  # "☒No If yes, list medications:"
        if follow and follow.start() > 0:
            text, trailing = text[: follow.start()].strip(), _text_items(follow.group(0))
        if _PROMPT.search(text) and mark == UNCHECKED:  # a prompt OCR'd with a box in front of it
            close(group)
            group = Field(text, options=[])
            continue
        text, next_label = _split_option(text)
        if text:
            group.options.append(Option(text, mark == CHECKED))
        if next_label:
            close(group)
            group = Field(next_label, options=[])
    close(group)
    return items + trailing


def _parse_cell(text: str) -> list:
    if not text:
        return [_Blank()]
    return [item for line in text.split("\n") for item in _parse_line(line)]


# ---------------------------------------------------------------- row / document level


class _Builder:
    def __init__(self):
        self.form = Form()
        self.section = ""
        self.prompt: str | None = None  # an unanswered question carried to the next row
        self.last_choice: Field | None = None
        self.row = 0

    def add_row(self, index: int, cells: list[Cell]):
        self.row = index
        items = [item for cell in cells for item in _parse_cell(cell.text)]
        filled = [c for c in cells if c.text]
        if len(filled) == 1 and len(items) == 1 and isinstance(items[0], _Bare) and _is_heading(items[0].text):
            self._flush_prompt()
            self.section = items[0].text
            self.form.sections.append(self.section)
            return

        i = 0
        while i < len(items):
            item = items[i]
            nxt = items[i + 1] if i + 1 < len(items) else None
            i += 1
            if isinstance(item, _Blank):
                continue
            if isinstance(item, Field) and item.is_choice and item.label is None and self.prompt:
                item.label, self.prompt = self.prompt, None  # boxes answering last row's prompt
                self._emit(item)
                continue
            self._flush_prompt()
            if isinstance(item, Field):
                self._emit(item)
            elif isinstance(item, _Prompt):
                self.prompt = item.text
            elif isinstance(nxt, Field) and nxt.is_choice and nxt.label is None:
                nxt.label = item.text  # "Smoke/tobacco use?" | "□Yes ☒No"
            elif isinstance(nxt, (_Bare, _Blank)) and _looks_like_label(item.text):
                self._emit(Field(item.text, nxt.text if isinstance(nxt, _Bare) else ""))
                i += 1  # "Occupation" | "Chef"
            elif _PROMPT.search(item.text):
                self.prompt = item.text
            else:
                self.form.statements.append(item.text)

    def finish(self):
        self._flush_prompt()

    def _flush_prompt(self):
        if self.prompt:
            self._emit(Field(self.prompt, ""))
            self.prompt = None

    def _emit(self, f: Field):
        f.section, f.row = self.section, self.row
        if f.is_choice:
            f.multi = f.multi or bool(_MULTI.search(f.label or ""))
            self.last_choice = f
        elif f.label and _FOLLOW_UP.match(f.label) and self.last_choice:
            f.parent = self.last_choice
        self.form.fields.append(f)


# ---------------------------------------------------------------- generic output


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "field"


def field_value(f: Field):
    if not f.is_choice:
        return f.value
    if f.multi:
        return f.selected
    return f.selected[0] if len(f.selected) == 1 else (f.selected or "")


def assign_keys(fields: list[Field]) -> dict[int, str]:
    """Stable snake_case keys; repeats get the section name, then a number."""
    keys: dict[int, str] = {}
    taken: set[str] = set()
    for f in fields:
        if f.parent is not None and id(f.parent) in keys:
            base = keys[id(f.parent)] + "_details"
        elif f.label:
            base = _slug(normalize_label(f.label))
        else:
            base = "_or_".join(_slug(o.label) for o in f.options or []) or "field"
        key = base
        if key in taken and f.section:
            key = f"{_slug(normalize_label(f.section))}_{base}"
        n = 2
        while key in taken:
            key, n = f"{base}_{n}", n + 1
        taken.add(key)
        keys[id(f)] = key
    return keys


def to_generic(form: Form) -> dict:
    keys = assign_keys(form.fields)
    fields = []
    for f in form.fields:
        entry = {
            "key": keys[id(f)],
            "label": f.label,
            "section": f.section,
            "type": ("multi_choice" if f.multi else "single_choice") if f.is_choice else "text",
            "value": field_value(f),
        }
        if f.is_choice:
            entry["options"] = [{"label": o.label, "checked": o.checked} for o in f.options]
        if f.parent is not None:
            entry["follow_up_of"] = keys[id(f.parent)]
        fields.append(entry)
    return {"sections": form.sections, "fields": fields, "statements": form.statements}


def to_flat(form: Form) -> dict:
    keys = assign_keys(form.fields)
    return {keys[id(f)]: field_value(f) for f in form.fields}
