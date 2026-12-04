"""Field validators and OCR repair. A value that passes its validator keeps its OCR confidence; one that
fails is penalised (and so lands in the review queue). Numeric fields get common OCR confusions fixed."""
from __future__ import annotations

import datetime as dt
import re
from collections.abc import Callable

from rapidfuzz import fuzz, process

DIGIT_FIX = str.maketrans({"O": "0", "o": "0", "D": "0", "Q": "0", "I": "1", "l": "1", "|": "1", "i": "1", "!": "1",
                           "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2", "g": "9", "q": "9", "G": "6", "b": "6",
                           "T": "7", "A": "4", "€": "6"})


def digits(s: str, keep: str = "") -> str:
    s = s.translate(DIGIT_FIX)
    return re.sub(rf"[^0-9{re.escape(keep)}]", "", s)


MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                          "dec"])}


def _date(s: str) -> str | None:
    named = re.search(r"(\d{1,2})\s*[-/. ]\s*([A-Za-z]{3,9})\.?\s*[-/. ,]\s*(\d{2,4})", s)  # 20 Nov 2025, 20-Nov-25
    if named and named.group(2)[:3].lower() in MONTHS:
        s = f"{named.group(1)}/{MONTHS[named.group(2)[:3].lower()]}/{named.group(3)}"
    s = s.translate(DIGIT_FIX)
    m = re.search(r"(\d{1,2})\s*[/\-.,]\s*(\d{1,2})\s*[/\-.,]\s*(\d{2,4})", s)
    if not m:
        d = re.sub(r"\D", "", s)
        if len(d) == 8:
            m = re.match(r"(\d{2})(\d{2})(\d{4})", d)
        else:
            return None
    dd, mm, yy = (int(g) for g in m.groups())
    if yy < 100:
        yy += 2000 if yy < 40 else 1900
    try:
        dt.date(yy, mm, dd)
    except ValueError:
        return None
    return f"{dd:02d}/{mm:02d}/{yy}"


def _date_mdy(s: str) -> str | None:
    """A US-style month/day/year date, returned as DD/MM/YYYY like every other date in the app."""
    m = re.search(r"(\d{1,2})(\s*[/\-.,]\s*)(\d{1,2})(\s*[/\-.,]\s*\d{2,4})", s.translate(DIGIT_FIX))
    return _date(f"{m.group(3)}/{m.group(1)}{m.group(4).strip()}" if m else s)


def _time(s: str) -> str | None:
    d = digits(s, ":.")
    m = re.search(r"(\d{1,2})[:.]?(\d{2})", d)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    return f"{h:02d}:{mi:02d}" if h < 24 and mi < 60 else None


def _num(lo: float, hi: float, decimals: int = 0) -> Callable[[str], str | None]:
    def f(s: str) -> str | None:
        d = digits(s, ".")
        if decimals and "." not in d and len(d) == 3:
            d = d[:2] + "." + d[2:]  # "373" -> "37.3" (dropped decimal point)
        try:
            v = float(d)
        except ValueError:
            return None
        if not lo <= v <= hi:
            return None
        return f"{v:.{decimals}f}" if decimals else str(int(v))
    return f


def _bp(s: str) -> str | None:
    d = digits(s, "/")
    m = re.match(r"(\d{2,3})/(\d{2,3})", d)
    if not m:
        d2 = re.sub(r"\D", "", d)
        if len(d2) in (5, 6):
            m = re.match(r"(\d{2,3})(\d{2,3})$", d2 if len(d2) == 6 else d2[:3] + d2[3:])
        if not m:
            return None
    a, b = int(m.group(1)), int(m.group(2))
    return f"{a}/{b}" if 60 <= a <= 250 and 30 <= b <= 150 and a > b else None


def _phone(s: str) -> str | None:
    d = digits(s, "+")
    d = d.replace("+", "")
    if d.startswith("91") and len(d) == 12:
        d = d[2:]
    if len(d) != 10:
        return None
    return f"+91 {d[:5]} {d[5:]}"


def _digits_n(n: int) -> Callable[[str], str | None]:
    return lambda s: (d if len(d := digits(s)) == n else None)


def _choice(options: str) -> Callable[[str], str | None]:
    def f(s: str) -> str | None:
        s = s.strip().upper().replace("0", "O")[:1]
        return s if s and s in options else None
    return f


LETTER_FIX = str.maketrans({"1": "I", "0": "O", "/": "I", "|": "I", "5": "S", "8": "B", "2": "Z", "6": "G", "l": "I"})


def _icd10(s: str) -> str | None:
    s = s.strip().replace(" ", "").upper()
    if not s:
        return None
    s = s[0].translate(LETTER_FIX) + s[1:].translate(DIGIT_FIX)
    return s if re.fullmatch(r"[A-Z]\d{2}(\.\d{1,3})?", s) else None


def _code(prefix_letters: int) -> Callable[[str], str | None]:
    """IDs like IPB/2026/12345, NB12345678: the leading letters are often OCR'd as digits."""
    def f(s: str) -> str | None:
        s = s.strip().replace(" ", "")
        if len(s) <= prefix_letters:
            return None
        head = s[:prefix_letters].translate(LETTER_FIX).upper()
        return head + s[prefix_letters:] if head.isalpha() else None
    return f


def _pan(s: str) -> str | None:
    """Indian PAN: five letters, four digits, a letter (ABCDE1234F). Each position takes only its own kind,
    so an OCR'd S among the digits is a 5 and a 0 among the letters is an O."""
    s = re.sub(r"[^A-Za-z0-9]", "", s).upper()
    if len(s) != 10:
        return None
    v = s[:5].translate(LETTER_FIX) + s[5:9].translate(DIGIT_FIX) + s[9].translate(LETTER_FIX)
    return v if re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", v) else None


def _ifsc(s: str) -> str | None:
    """Indian IFSC: four letters (the bank), always a zero, six letters or digits (the branch)."""
    s = re.sub(r"[^A-Za-z0-9]", "", s).upper()
    if len(s) != 11:
        return None
    v = s[:4].translate(LETTER_FIX) + s[4].translate(DIGIT_FIX) + s[5:]
    return v if re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", v) else None


def _account(s: str) -> str | None:
    d = digits(s)
    return d if 9 <= len(d) <= 18 else None


def _datetime(s: str) -> str | None:
    d = _date(s)
    t = re.search(r"(\d{1,2}\s*[:.]\s*\d{2})\s*$", s.translate(DIGIT_FIX))
    tt = _time(t.group(1)) if t else None
    return f"{d} {tt}" if d and tt else None


VALIDATORS: dict[str, Callable[[str], str | None]] = {
    "date": _date, "date_mdy": _date_mdy, "time": _time, "datetime": _datetime, "phone": _phone, "bp": _bp,
    "age": _num(0, 120), "temp": _num(30, 43, 1), "pulse": _num(25, 230), "rr": _num(4, 60), "sao2": _num(50, 100),
    "glucose": _num(20, 700), "gcs": _num(3, 15), "phn": _digits_n(10), "id4": _digits_n(4), "id5": _digits_n(5),
    "category": _choice("AEPSU"), "avpu": _choice("AVPU"), "icd10": _icd10,
    "code2": _code(2), "code3": _code(3), "policy": lambda s: _code(len(re.match(r"\D*", s.strip()).group(0)) or 2)(s),
    "pan": _pan, "ifsc": _ifsc, "pin": _digits_n(6), "account": _account,
}


def check(kind: str | None, raw: str) -> tuple[str, bool | None]:
    """Returns (cleaned value, valid). valid is None when the field has no validator."""
    raw = raw.strip()
    if not kind or kind not in VALIDATORS or not raw:
        return raw, None
    v = VALIDATORS[kind](raw)
    return (v, True) if v is not None else (raw, False)


def snap(value: str, vocab: list[str], cutoff: int = 82) -> tuple[str, bool]:
    """Snap free text to a medical vocabulary (drug names, allergens, conditions) when OCR is close."""
    if not value or not vocab:
        return value, False
    hit = process.extractOne(value, vocab, scorer=fuzz.WRatio, score_cutoff=cutoff)
    if hit and fuzz.ratio(value.lower(), hit[0].lower()) >= cutoff - 12:
        return hit[0], hit[0] != value
    return value, False
