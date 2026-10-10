"""Parse OCR output of medical forms (tables, checkboxes, free text) into structured JSON."""
from pathlib import Path

from .extract import Field, Form, Option, extract, to_flat, to_generic
from .schema import apply_schema, load_schema

__all__ = ["Field", "Form", "Option", "extract", "parse", "to_flat", "to_generic", "apply_schema", "load_schema"]


def parse(text: str, schema: dict | str | Path | None = None, include_unmapped: bool = False) -> dict:
    """OCR text -> dict. With a schema: its keys, in its order. Without: every field found, generic keys."""
    form = extract(text)
    if schema is None:
        return to_flat(form)
    if not isinstance(schema, dict):
        schema = load_schema(schema)
    return apply_schema(form, schema, include_unmapped)
