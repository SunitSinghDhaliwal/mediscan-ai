"""MediScan AI API.  Run from backend/:  uvicorn app.main:app --reload"""
import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .db import init_db
from .routers import auth, documents, patients, users, ws
from .services import ocr
from .services.pipeline import JobRunner

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await asyncio.to_thread(init_db)
    app.state.loop = asyncio.get_running_loop()
    app.state.jobs = JobRunner(ocr.get_engine())
    await app.state.jobs.start()
    yield
    await app.state.jobs.stop()


app = FastAPI(title="MediScan AI", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
for r in (auth.router, users.router, patients.router, documents.router, ws.router):
    app.include_router(r)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "ocr_backend": get_settings().ocr_backend}
