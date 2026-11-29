"""Medical dictionary used to validate and repair OCR'd clinical terms (stands in for BioClinicalBERT
term validation: a term that matches the dictionary is accepted, a near miss is corrected and flagged)."""
from __future__ import annotations

from functools import lru_cache

from ..synth import catalog, encounter


@lru_cache
def drugs() -> list[str]:
    names = {m.brand for m in catalog.MEDS.values()} | {g.strip().title() for m in catalog.MEDS.values()
                                                           for g in m.generic.split("+")}
    names |= {m for m in encounter.MEDS if m != "None"} | {"Lisinopril", "Salbutamol", "Insulin", "Losartan"}
    return sorted(names)


@lru_cache
def allergens() -> list[str]:
    return sorted(set(catalog.ALLERGENS) | set(encounter.ALLERGIES) | {"Dust mites", "Egg", "Shellfish"})


@lru_cache
def conditions() -> list[str]:
    return sorted({c.name for c in catalog.CONDITIONS.values()} | set(encounter.PAST) | set(encounter.CHILD_DX)
                  | {"Diabetes", "Hypertension", "Asthma", "Thyroid disorder"})


@lru_cache
def complaints() -> list[str]:
    return sorted(set(encounter.COMPLAINTS))


@lru_cache
def provider_levels() -> list[str]:
    return list(encounter.PROVIDER_LEVELS)
