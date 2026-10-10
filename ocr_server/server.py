"""Unlimited-OCR as a small HTTP service, for the GPU machine.

Loads baidu/Unlimited-OCR once (Transformers, bf16, CUDA) and serves:
    POST /ocr     multipart "file" (PNG/JPEG/TIFF/WEBP image or PDF) -> {"text", "pages", "ms"}
    GET  /health

Run it in the Python environment where Unlimited-OCR already works:
    pip install -r ocr_server/requirements.txt
    python ocr_server/server.py                 # http://127.0.0.1:8001

Environment: UNLIMITED_OCR_MODEL (HF id or local folder, default baidu/Unlimited-OCR),
UNLIMITED_OCR_MODE (gundam | base, default gundam), OCR_HOST, OCR_PORT.
"""
import os
import tempfile
import threading
import time
from pathlib import Path

import torch
import uvicorn
from fastapi import FastAPI, File, HTTPException, UploadFile
from transformers import AutoModel, AutoTokenizer

MODEL = os.environ.get("UNLIMITED_OCR_MODEL", "baidu/Unlimited-OCR")
MODE = os.environ.get("UNLIMITED_OCR_MODE", "gundam")
# from the model card: gundam = tiled crops (better on dense small text), base = one 1024px view
SIZES = {"gundam": {"base_size": 1024, "image_size": 640, "crop_mode": True},
         "base": {"base_size": 1024, "image_size": 1024, "crop_mode": False}}
PDF_DPI = 300

app = FastAPI(title="Unlimited-OCR server")
_gpu = threading.Lock()  # one inference at a time; the model is not re-entrant
_tokenizer = AutoTokenizer.from_pretrained(MODEL, trust_remote_code=True)
_model = AutoModel.from_pretrained(MODEL, trust_remote_code=True, use_safetensors=True,
                                   torch_dtype=torch.bfloat16).eval().cuda()


def _read_result(returned: object, out_dir: Path) -> str:
    """infer() may return the text, or only write it (result.mmd / .md) when save_results=True."""
    if isinstance(returned, str) and returned.strip():
        return returned
    files = sorted(out_dir.rglob("*.mmd")) + sorted(out_dir.rglob("*.md")) + sorted(out_dir.rglob("*.txt"))
    if not files:
        raise RuntimeError(f"Unlimited-OCR produced no text (looked in {out_dir})")
    return "\n\n".join(f.read_text(encoding="utf-8") for f in files)


def _pdf_to_pngs(pdf: Path, out_dir: Path) -> list[str]:
    import fitz  # pymupdf

    paths = []
    with fitz.open(pdf) as doc:
        for i, page in enumerate(doc):
            path = out_dir / f"page_{i + 1:03d}.png"
            page.get_pixmap(dpi=PDF_DPI).save(path)
            paths.append(str(path))
    return paths


def run_ocr(data: bytes, suffix: str) -> tuple[str, int]:
    with tempfile.TemporaryDirectory(prefix="ocr-") as tmp:
        tmp_dir = Path(tmp)
        src = tmp_dir / f"input{suffix}"
        src.write_bytes(data)
        out_dir = tmp_dir / "out"
        out_dir.mkdir()
        common = {"output_path": str(out_dir), "max_length": 32768, "no_repeat_ngram_size": 35,
                  "save_results": True}
        with _gpu, torch.inference_mode():
            if suffix == ".pdf":
                pages = _pdf_to_pngs(src, tmp_dir)
                if len(pages) == 1:
                    returned = _model.infer(_tokenizer, prompt="<image>document parsing.", image_file=pages[0],
                                            ngram_window=128, **SIZES[MODE], **common)
                else:  # multi-page only supports the base configuration
                    returned = _model.infer_multi(_tokenizer, prompt="<image>Multi page parsing.", image_files=pages,
                                                  image_size=1024, ngram_window=1024, **common)
            else:
                pages = [str(src)]
                returned = _model.infer(_tokenizer, prompt="<image>document parsing.", image_file=str(src),
                                        ngram_window=128, **SIZES[MODE], **common)
        return _read_result(returned, out_dir), len(pages)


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
        text, pages = run_ocr(data, suffix)
    except Exception as e:
        raise HTTPException(500, f"{type(e).__name__}: {e}") from e
    return {"text": text, "pages": pages, "ms": int((time.perf_counter() - t0) * 1000)}


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "model": MODEL, "mode": MODE, "gpu": torch.cuda.get_device_name(0)}


if __name__ == "__main__":
    uvicorn.run(app, host=os.environ.get("OCR_HOST", "127.0.0.1"), port=int(os.environ.get("OCR_PORT", "8001")))
