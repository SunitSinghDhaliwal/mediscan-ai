"""Unlimited-OCR as a small HTTP service, for the GPU machine.

Loads Unlimited-OCR once (Transformers) and serves:
    POST /ocr     multipart "file" (PNG/JPEG/TIFF/WEBP image or PDF) -> {"text", "pages", "ms", "output_file"}
    GET  /health

Run it in the Python environment where Unlimited-OCR already works (the one runScript.py uses):
    pip install -r ocr_server/requirements.txt
    set UNLIMITED_OCR_MODEL=C:\\path\\to\\Unlimited-OCR       (folder with the downloaded model files)
    python ocr_server/server.py                               (http://127.0.0.1:8001)

Settings (environment variables; defaults match runScript.py, which is known to work on the A6000):
    UNLIMITED_OCR_MODEL   local model folder or HF id      default baidu/Unlimited-OCR
    OCR_PROMPT            prompt for single images         default "<image>Document parsing"
    OCR_MODE              base | gundam                    default base
    OCR_MAX_LENGTH        max tokens generated per page    default 8192
    OCR_NO_REPEAT_NGRAM   0 = off (runScript.py), 35 = model card's loop guard   default 0
    OCR_KEEP_DIR          if set, keep each request's raw output folder there (for debugging)
    OCR_HOST, OCR_PORT    default 127.0.0.1, 8001
"""
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path

import torch
import uvicorn
from fastapi import FastAPI, File, HTTPException, UploadFile
from transformers import AutoModel, AutoTokenizer

MODEL = os.environ.get("UNLIMITED_OCR_MODEL", "baidu/Unlimited-OCR")
PROMPT = os.environ.get("OCR_PROMPT", "<image>Document parsing")
MODE = os.environ.get("OCR_MODE", "base")
MAX_LENGTH = int(os.environ.get("OCR_MAX_LENGTH", "8192"))
NO_REPEAT_NGRAM = int(os.environ.get("OCR_NO_REPEAT_NGRAM", "0"))
KEEP_DIR = os.environ.get("OCR_KEEP_DIR")
# from the model card: base = one 1024px view, gundam = tiled crops (can help on dense small text)
SIZES = {"base": {"base_size": 1024, "image_size": 1024, "crop_mode": False},
         "gundam": {"base_size": 1024, "image_size": 640, "crop_mode": True}}
PDF_DPI = 300
# text files infer(save_results=True) may write, best first; images it writes are ignored
TEXT_EXTS = (".html", ".mmd", ".md", ".txt")


def _dtype() -> torch.dtype:
    major, _ = torch.cuda.get_device_capability(0)
    return torch.bfloat16 if major >= 8 else torch.float16  # RTX A6000 (Ampere, 8.6) -> bf16


if not torch.cuda.is_available():
    raise SystemExit("CUDA is not available - run this on the GPU machine")
app = FastAPI(title="Unlimited-OCR server")
_gpu = threading.Lock()  # one inference at a time; the model is not re-entrant
_tokenizer = AutoTokenizer.from_pretrained(MODEL, trust_remote_code=True)
_model = AutoModel.from_pretrained(MODEL, trust_remote_code=True, use_safetensors=True, dtype=_dtype(),
                                   device_map="cuda").eval()


def _read_result(returned: object, out_dir: Path) -> tuple[str, str]:
    """infer() may return the text, or only write it to out_dir when save_results=True.
    Returns (text, where it came from)."""
    if isinstance(returned, str) and returned.strip():
        return returned, "return value"
    for ext in TEXT_EXTS:
        files = sorted(p for p in out_dir.rglob(f"*{ext}") if p.is_file())
        if files:  # several files of one kind = one per page
            return "\n\n".join(f.read_text(encoding="utf-8") for f in files), ", ".join(f.name for f in files)
    found = ", ".join(p.name for p in out_dir.rglob("*") if p.is_file()) or "nothing"
    raise RuntimeError(f"Unlimited-OCR produced no text file (output folder had: {found})")


def _pdf_to_pngs(pdf: Path, out_dir: Path) -> list[str]:
    import fitz  # pymupdf

    paths = []
    with fitz.open(pdf) as doc:
        for i, page in enumerate(doc):
            path = out_dir / f"page_{i + 1:03d}.png"
            page.get_pixmap(dpi=PDF_DPI).save(path)
            paths.append(str(path))
    return paths


def run_ocr(data: bytes, suffix: str) -> tuple[str, int, str]:
    with tempfile.TemporaryDirectory(prefix="ocr-") as tmp:
        tmp_dir = Path(tmp)
        src = tmp_dir / f"input{suffix}"
        src.write_bytes(data)
        out_dir = tmp_dir / "out"
        out_dir.mkdir()
        common = {"output_path": str(out_dir), "max_length": MAX_LENGTH, "no_repeat_ngram_size": NO_REPEAT_NGRAM,
                  "save_results": True}
        pages = _pdf_to_pngs(src, tmp_dir) if suffix == ".pdf" else [str(src)]
        with _gpu, torch.inference_mode():
            if len(pages) == 1:
                returned = _model.infer(_tokenizer, prompt=PROMPT, image_file=pages[0], ngram_window=128,
                                        **SIZES[MODE], **common)
            else:  # the model card's multi-page call; it only supports the base configuration
                returned = _model.infer_multi(_tokenizer, prompt="<image>Multi page parsing.", image_files=pages,
                                              image_size=1024, ngram_window=1024, **common)
        if KEEP_DIR:
            shutil.copytree(out_dir, Path(KEEP_DIR) / f"{time.strftime('%Y%m%d-%H%M%S')}-{tmp_dir.name}")
        text, source = _read_result(returned, out_dir)
        return text, len(pages), source


@app.post("/ocr")
def ocr(file: UploadFile = File(...)) -> dict:
    data = file.file.read()
    if data.startswith(b"%PDF-"):
        suffix = ".pdf"
    else:
        suffix = Path(file.filename or "").suffix.lower() or ".png"
        if suffix not in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"}:
            raise HTTPException(415, "send an image or a PDF")
    t0 = time.perf_counter()
    try:
        text, pages, source = run_ocr(data, suffix)
    except Exception as e:
        raise HTTPException(500, f"{type(e).__name__}: {e}") from e
    return {"text": text, "pages": pages, "ms": int((time.perf_counter() - t0) * 1000), "output_file": source}


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "model": MODEL, "mode": MODE, "prompt": PROMPT, "max_length": MAX_LENGTH,
            "no_repeat_ngram_size": NO_REPEAT_NGRAM, "gpu": torch.cuda.get_device_name(0)}


if __name__ == "__main__":
    uvicorn.run(app, host=os.environ.get("OCR_HOST", "127.0.0.1"), port=int(os.environ.get("OCR_PORT", "8001")))
