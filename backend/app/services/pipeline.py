"""Background processing of uploaded documents: queued -> OCR -> extraction -> needs_review.

One worker by default: the OCR model owns the GPU, so parallel jobs would only queue up there.
DB work is synchronous SQLAlchemy and runs in threads so the event loop stays free.
"""
import asyncio
import logging
import time
from typing import Any

from sqlalchemy import select

from ..config import get_settings
from ..db import new_session
from ..models import ClaimDocument, Document, DocStatus
from . import claims as claim_service
from . import records, storage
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


def _store(doc_id: int, result: dict) -> dict[str, Any]:
    with new_session() as db:
        doc = db.get(Document, doc_id)
        assert doc is not None
        records.store_extraction(db, doc, result, get_settings().review_threshold)
        if doc.patient_id is None:
            patient, note = records.match_patient(db, doc)
            doc.match_note = note
            if patient is not None:
                doc.patient_id = patient.id
        doc.status = DocStatus.needs_review
        doc.error = None
        db.commit()
        claim_ids = list(db.scalars(select(ClaimDocument.claim_id).where(ClaimDocument.document_id == doc_id)))
        return {"type": "document", "id": doc.id, "status": doc.status.value, "doc_type": doc.doc_type.value,
                "patient_id": doc.patient_id, "confidence": doc.confidence, "claims": claim_ids}


async def process_document(doc_id: int, ocr: OcrEngine) -> None:
    """queued -> OCR + extraction (mediscan engine) -> needs_review; claims holding the document re-validate."""
    meta = await asyncio.to_thread(_load_meta, doc_id)
    if meta is None:
        return
    sha256, filename, content_type = meta
    bus.publish(await asyncio.to_thread(_update, doc_id, DocStatus.ocr_running, error=None))
    try:
        data = await asyncio.to_thread(storage.load, sha256)
        result = await asyncio.to_thread(ocr.extract, data, filename)
        bus.publish(await asyncio.to_thread(_update, doc_id, DocStatus.extracting))
        event = await asyncio.to_thread(_store, doc_id, result)
        for cid in event.get("claims", []):
            await asyncio.to_thread(claim_service.revalidate_if_waiting, cid)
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
