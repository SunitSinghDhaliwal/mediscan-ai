"""OCR + extraction engine for the API. Wraps mediscan.extract.Engine (Unlimited-OCR on the GPU server,
Tesseract on the CPU, plus a cache of earlier GPU results)."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Protocol

from ..config import ROOT, get_settings

if str(ROOT) not in sys.path:  # the mediscan package lives at the repo root
    sys.path.insert(0, str(ROOT))

from mediscan.extract.engine import Engine  # noqa: E402
from mediscan.ocr import unlimited  # noqa: E402


class OcrError(RuntimeError):
    pass


class OcrEngine(Protocol):
    def extract(self, data: bytes, filename: str) -> dict: ...


class MediscanEngine:
    def __init__(self) -> None:
        s = get_settings()
        backend = {"http": "unlimited"}.get(s.ocr_backend, s.ocr_backend)
        term_check = None
        if s.clinical_bert:
            from mediscan.extract.clinical_bert import ClinicalBert
            term_check = ClinicalBert(model=s.clinical_bert_model)
        self.engine = Engine(ocr=backend, unlimited_url=s.ocr_url,
                             cache_dir=s.ocr_cache_dir if s.ocr_cache_dir.is_dir() and backend != "files" else None,
                             files_dir=s.ocr_samples_dir, timeout=s.ocr_timeout_s,
                             term_check=term_check)

    def extract(self, data: bytes, filename: str) -> dict:
        return self.engine.process(data, filename).to_json()

    def status(self) -> dict:
        s = get_settings()
        h = unlimited.health(s.ocr_url)
        cache = s.ocr_cache_dir
        return {"backend": s.ocr_backend, "unlimited_url": s.ocr_url, "unlimited_online": bool(h),
                "unlimited": h, "active_engine": self.engine.engine_name(),
                "cached_gpu_results": len(list(cache.glob("*.json"))) if cache.is_dir() else 0,
                "clinical_bert": s.clinical_bert_model if s.clinical_bert else None}


def get_engine() -> MediscanEngine:
    return MediscanEngine()
