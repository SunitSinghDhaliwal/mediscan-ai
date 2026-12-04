"""MediScan AI API.  Run from backend/:  uvicorn app.main:app --reload"""
import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import ROOT, get_settings
from .db import init_db
from .routers import auth, claims, documents, patients, system, users, ws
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


@app.middleware("http")
async def security_headers(request, call_next):
    """Basic hardening headers; HSTS only when the request actually came over HTTPS (MEDISCAN_HTTPS=1 or a
    TLS-terminating proxy that sets X-Forwarded-Proto)."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response


for r in (auth.router, users.router, patients.router, documents.router, claims.router, system.router, ws.router):
    app.include_router(r)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "ocr_backend": get_settings().ocr_backend}


# serve the built frontend (frontend/dist) from the same port, so the demo is one process
_DIST = ROOT / "frontend" / "dist"
if _DIST.is_dir():
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    app.mount("/assets", StaticFiles(directory=_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        f = _DIST / path
        return FileResponse(f if path and f.is_file() else _DIST / "index.html")
