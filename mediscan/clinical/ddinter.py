"""DDInter drug-drug interactions (optional data).

DDInter (ddinter.scbdd.com) publishes interaction pairs with a severity level as one CSV per ATC group.
`python scripts/fetch_datasets.py` downloads them into datasets/raw/ddinter/ (gitignored: DDInter's terms
allow academic, non-commercial use but not redistribution). When the files are there, interaction alerts use
them on top of the curated list in alerts.py; when they aren't, only the curated list is used.

Set MEDISCAN_DDINTER_DIR to read the CSVs from somewhere else.
"""
from __future__ import annotations

import csv
import os
from functools import lru_cache
from pathlib import Path

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "datasets" / "raw" / "ddinter"

# Indian / British generic names -> the names DDInter uses
SYNONYMS = {
    "aspirin": "acetylsalicylic acid",
    "paracetamol": "acetaminophen",
    "amoxycillin": "amoxicillin",
    "prednisolone acetate": "prednisolone",
    "vitamin d3": "cholecalciferol",
    "frusemide": "furosemide",
    "salbutamol": "albuterol",
    "glibenclamide": "glyburide",
    "adrenaline": "epinephrine",
}
# DDInter levels used for alerts ("Minor" and "Unknown" are left out: too many, too little to act on)
LEVELS = {"major": "major", "moderate": "moderate"}


def canonical(generic: str) -> str:
    g = " ".join(generic.lower().split())
    return SYNONYMS.get(g, g)


def data_dir() -> Path:
    return Path(os.environ.get("MEDISCAN_DDINTER_DIR") or DEFAULT_DIR)


@lru_cache(maxsize=4)
def _load(folder: str) -> dict[frozenset[str], str]:
    pairs: dict[frozenset[str], str] = {}
    for path in sorted(Path(folder).glob("*.csv")):
        with open(path, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                level = LEVELS.get((row.get("Level") or "").strip().lower())
                a, b = (row.get("Drug_A") or "").strip().lower(), (row.get("Drug_B") or "").strip().lower()
                if level and a and b and a != b:
                    pairs[frozenset({a, b})] = level
    return pairs


def table() -> dict[frozenset[str], str]:
    """{frozenset({generic_a, generic_b}): "major" | "moderate"}; empty when the CSVs aren't downloaded."""
    folder = data_dir()
    return _load(str(folder)) if folder.is_dir() else {}


def lookup(a: str, b: str) -> str | None:
    t = table()
    return t.get(frozenset({canonical(a), canonical(b)})) if t else None
