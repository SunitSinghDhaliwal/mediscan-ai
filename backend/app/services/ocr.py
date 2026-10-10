"""OCR engines. `http` calls ocr_server/ (Unlimited-OCR on the GPU machine); `files` reads text that
was OCR'd elsewhere, so the rest of the system can be developed and tested without a GPU."""
from pathlib import Path
from typing import Protocol

import httpx

from ..config import get_settings


class OcrError(RuntimeError):
    pass


class OcrEngine(Protocol):
    async def run(self, data: bytes, filename: str, content_type: str) -> str: ...


class HttpOcr:
    def __init__(self, url: str, timeout_s: float):
        self.url = url.rstrip("/")
        self.timeout_s = timeout_s

    async def run(self, data: bytes, filename: str, content_type: str) -> str:
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                r = await client.post(f"{self.url}/ocr", files={"file": (filename, data, content_type)})
        except httpx.HTTPError as e:
            raise OcrError(f"OCR server unreachable at {self.url}: {e}") from e
        if r.status_code != 200:
            raise OcrError(f"OCR server returned {r.status_code}: {r.text[:300]}")
        return r.json()["text"]


class FileOcr:
    """Looks for <dir>/<upload name without extension>.md (or .mmd / .txt / .html)."""

    def __init__(self, directory: Path):
        self.directory = directory

    async def run(self, data: bytes, filename: str, content_type: str) -> str:
        stem = Path(filename).stem
        for ext in (".md", ".mmd", ".txt", ".html"):
            path = self.directory / f"{stem}{ext}"
            if path.is_file():
                return path.read_text(encoding="utf-8")
        raise OcrError(f"files OCR backend: no {stem}.md in {self.directory}")


def get_engine() -> OcrEngine:
    s = get_settings()
    if s.ocr_backend == "http":
        return HttpOcr(s.ocr_url, s.ocr_timeout_s)
    return FileOcr(s.ocr_samples_dir)
