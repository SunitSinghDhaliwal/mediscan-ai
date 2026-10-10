"""Background processing of uploaded documents: queued -> OCR -> extraction -> needs_review.

One worker by default: the OCR model owns the GPU, so parallel jobs would only queue up there.
DB work is synchronous SQLAlchemy and runs in threads so the event loop stays free.
"""
import asyncio
import logging
import time
from typing import Any

from sqlalchemy import select

from ..db import new_session
from ..models import Document, DocStatus
from . import storage
from .events import bus
from .ocr import OcrEngine

log = logging.getLogger(__name__)

UNFINISHED = (DocStatus.queued, DocStatus.ocr_running, DocStatus.extracting)


def _update(doc_id: int, status: DocStatus, **changes: Any) -> dict[str, Any]:
    with new_session() as db:
        doc = db.get(Document, doc_id)
        assert doc is not None
        doc.status = status
        for k, v in changes.items():
            setattr(doc, k, v)
        db.commit()
        return {"type": "document", "id": doc.id, "status": doc.status.value,
                "doc_type": doc.doc_type.value, "patient_id": doc.patient_id}


def _load_meta(doc_id: int) -> tuple[str, str, str] | None:
    with new_session() as db:
        doc = db.get(Document, doc_id)
        return None if doc is None else (doc.sha256, doc.filename, doc.content_type)


async def process_document(doc_id: int, ocr: OcrEngine) -> None:
    meta = await asyncio.to_thread(_load_meta, doc_id)
    if meta is None:
        return
    sha256, filename, content_type = meta
    bus.publish(await asyncio.to_thread(_update, doc_id, DocStatus.ocr_running, error=None))
    try:
        data = await asyncio.to_thread(storage.load, sha256)
        t0 = time.perf_counter()
        text = await ocr.run(data, filename, content_type)
        ocr_ms = int((time.perf_counter() - t0) * 1000)
        # TODO(day 2): classify document type, extract fields + confidence, match patient
        event = await asyncio.to_thread(_update, doc_id, DocStatus.needs_review, ocr_text=text, ocr_ms=ocr_ms)
    except Exception as e:  # a bad document must not kill the worker; the error is shown in the UI
        log.exception("document %s failed", doc_id)
        event = await asyncio.to_thread(_update, doc_id, DocStatus.failed, error=f"{type(e).__name__}: {e}"[:1000])
    bus.publish(event)


def _unfinished_ids() -> list[int]:
    with new_session() as db:
        return list(db.scalars(select(Document.id).where(Document.status.in_(UNFINISHED)).order_by(Document.id)))


class JobRunner:
    def __init__(self, ocr: OcrEngine, workers: int = 1):
        self.ocr = ocr
        self.workers = workers
        self.queue: asyncio.Queue[int] = asyncio.Queue()
        self._tasks: list[asyncio.Task[None]] = []

    def submit(self, doc_id: int) -> None:
        self.queue.put_nowait(doc_id)

    async def start(self) -> None:
        self._tasks = [asyncio.create_task(self._work()) for _ in range(self.workers)]
        for doc_id in await asyncio.to_thread(_unfinished_ids):  # resume jobs cut off by a restart
            self.submit(doc_id)

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _work(self) -> None:
        while True:
            doc_id = await self.queue.get()
            try:
                await process_document(doc_id, self.ocr)
            finally:
                self.queue.task_done()
