"""Map generically extracted fields onto a fixed output shape described by a JSON rule file.

A schema is {"name": ..., "fields": [rule, ...]}; output keys come out in rule order.
A rule is {"key", "type", <matcher>} or {"key", "type", "match": [<matcher>, ...]} (any matcher may hit),
or {"key", "type", "detail_of": "<other key>"} for the free-text answer to an "If yes, ..." question.

  type      text (default) | choice | yesno | multi
  matcher   labels    exact labels, compared after normalize_label ("DOB (MM/DD/YYYY)" -> "dob")
            contains  substrings of the normalized label ("smok" hits "smoke tobacco use")
            options   option labels a checkbox group must offer (for unlabeled groups like □Male □Female)
            section   the field's section must contain one of these (ignored when the form has no headings)
            same_row  another field on the same row must have one of these in its label

More specific rules (same_row, section, options) claim fields first, so "Phone" next to
"Emergency Contact Name" is taken by the emergency rule before the patient phone rule looks.
"""
import json
from pathlib import Path

from .extract import Field, Form, assign_keys, field_value, normalize_label, normalize_option


def load_schema(path: str | Path) -> dict:
    return json.loads(Path(path).read_text())


def apply_schema(form: Form, schema: dict, include_unmapped: bool = False) -> dict:
    rules = schema["fields"]
    claimed: dict[str, Field] = {}
    used: set[int] = set()

    def claim(rule, f):
        if f is not None:
            claimed[rule["key"]] = f
            used.add(id(f))

    direct = [r for r in rules if "detail_of" not in r]
    for rule in sorted(direct, key=_specificity, reverse=True):  # sorted() is stable
        claim(rule, _find(rule, form, used))
    for rule in (r for r in rules if "detail_of" in r):
        parent = claimed.get(rule["detail_of"])
        f = next((g for g in form.fields if parent and g.parent is parent and id(g) not in used), None)
        claim(rule, f or _find(rule, form, used))

    out = {r["key"]: _convert(claimed.get(r["key"]), r.get("type", "text")) for r in rules}
    if include_unmapped:
        keys = assign_keys(form.fields)
        out["_unmapped"] = {keys[id(f)]: field_value(f) for f in form.fields if id(f) not in used}
    return out


def _matchers(rule: dict) -> list[dict]:
    return rule.get("match") or [rule]


def _specificity(rule: dict) -> int:
    return max(
        2 * bool(m.get("same_row")) + bool(m.get("section")) + bool(m.get("options")) for m in _matchers(rule)
    )


def _find(rule: dict, form: Form, used: set[int]) -> Field | None:
    want_choice = rule.get("type", "text") != "text"
    candidates = [
        f for f in form.fields if id(f) not in used and any(_matches(m, f, form) for m in _matchers(rule))
    ]
    candidates.sort(key=lambda f: f.is_choice != want_choice)  # right kind first, then document order
    return candidates[0] if candidates else None


def _matches(m: dict, f: Field, form: Form) -> bool:
    label = normalize_label(f.label or "")
    hit = bool(label) and (
        label in {normalize_label(x) for x in m.get("labels", [])}
        or any(normalize_label(c) in label for c in m.get("contains", []))
    )
    if not hit and m.get("options") and f.is_choice:
        offered = {normalize_option(o.label) for o in f.options}
        hit = all(normalize_option(o) in offered for o in m["options"])
    if not hit:
        return False
    section = normalize_label(f.section)
    if m.get("section") and section and not any(normalize_label(s) in section for s in m["section"]):
        return False
    if m.get("same_row"):
        neighbours = [normalize_label(g.label or "") for g in form.fields if g.row == f.row and g is not f]
        if not any(normalize_label(s) in n for s in m["same_row"] for n in neighbours):
            return False
    return True


_YES_NO = {"y": "Yes", "yes": "Yes", "n": "No", "no": "No"}


def _convert(f: Field | None, kind: str):
    if kind == "multi":
        if f is None:
            return []
        return f.selected if f.is_choice else [v.strip() for v in f.value.split(",") if v.strip()]
    if f is None:
        return ""
    value = ", ".join(f.selected) if f.is_choice else f.value
    return _YES_NO.get(value.lower(), value) if kind == "yesno" else value
