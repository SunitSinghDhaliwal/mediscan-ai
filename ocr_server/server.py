"""Unlimited-OCR as a small HTTP service, for the GPU machine.

Loads Unlimited-OCR once (Transformers) and serves:
    POST /ocr     multipart "file" (PNG/JPEG/TIFF/WEBP image or PDF) -> {"text", "pages", "ms"}
    GET  /health

"text" is the model's raw output, grounding tags included: every block starts with
<|det|>type [x1, y1, x2, y2]<|/det|> (type = header/title/text/table/..., box on a 0-999 grid).
result.md, which save_results writes, drops those tags and glues neighbouring blocks together,
so we take infer()'s return value instead and keep the layout for the parser.

Run it in the Python environment where Unlimited-OCR already works (the one ocr_server/reference/runScript.py uses):
    pip install -r ocr_server/requirements.txt
    $env:UNLIMITED_OCR_MODEL = "F:\\OCR-Capstone\\UnlimitedOCR"   (PowerShell; the folder with the model files)
    python ocr_server/server.py                               (http://127.0.0.1:8001)

Settings (environment variables; defaults match ocr_server/reference/runScript.py, which is known to work on the A6000):
    UNLIMITED_OCR_MODEL   local model folder or HF id      default baidu/Unlimited-OCR
    OCR_PROMPT            prompt for single images         default "<image>Document parsing"
    OCR_MODE              base | gundam                    default base
    OCR_MAX_LENGTH        max tokens generated per page    default 8192
    OCR_MAX_SECONDS       stop generating a page after this many seconds   default 180
    OCR_NO_REPEAT_NGRAM   0 = off (runScript.py), 35 = model card's loop guard   default 0
    OCR_HOST, OCR_PORT    default 127.0.0.1, 8001 (OCR_HOST=0.0.0.0 when the app runs on another machine;
                          the server has no login, so only on a trusted network)

OCR_MAX_LENGTH and OCR_MAX_SECONDS are enforced on the model's generate() call itself (see _cap_generation):
some versions of the model's infer() ignore max_length and allow up to 32768 new tokens, so a page that
falls into a repetition loop could otherwise keep the GPU busy for many minutes after the app gave up on it.
The app's MEDISCAN_OCR_TIMEOUT_S (default 300) should stay above OCR_MAX_SECONDS.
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
PROMPT = os.environ.get("OCR_PROMPT", "<image>Document parsing")
MODE = os.environ.get("OCR_MODE", "base")
MAX_LENGTH = int(os.environ.get("OCR_MAX_LENGTH", "8192"))
NO_REPEAT_NGRAM = int(os.environ.get("OCR_NO_REPEAT_NGRAM", "0"))
MAX_SECONDS = float(os.environ.get("OCR_MAX_SECONDS", "180"))
# from the model card: base = one 1024px view, gundam = tiled crops (can help on dense small text)
SIZES = {"base": {"base_size": 1024, "image_size": 1024, "crop_mode": False},
         "gundam": {"base_size": 1024, "image_size": 640, "crop_mode": True}}
PDF_DPI = 300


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


def _cap_generation(model, max_new_tokens: int, max_seconds: float) -> None:
    """Wrap model.generate so every call (infer() and infer_multi() call it internally) is capped in tokens
    and in wall-clock time, whatever limits the model code itself passes."""
    generate = model.generate

    def capped(*args, **kwargs):
        kwargs.pop("max_length", None)  # max_length counts the prompt (image tokens) too; cap new tokens instead
        kwargs["max_new_tokens"] = min(kwargs.get("max_new_tokens") or max_new_tokens, max_new_tokens)
        if max_seconds > 0:
            kwargs["max_time"] = min(kwargs.get("max_time") or max_seconds, max_seconds)
        return generate(*args, **kwargs)

    model.generate = capped


_cap_generation(_model, MAX_LENGTH, MAX_SECONDS)


def _pdf_to_pngs(pdf: Path, out_dir: Path) -> list[str]:
    import pymupdf as fitz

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
        pages = _pdf_to_pngs(src, tmp_dir) if suffix == ".pdf" else [str(src)]
        # output_path is required by infer() even though nothing is saved (save_results=False)
        common = {"output_path": str(tmp_dir / "out"), "max_length": MAX_LENGTH,
                  "no_repeat_ngram_size": NO_REPEAT_NGRAM, "save_results": False}
        with _gpu, torch.inference_mode():
            if len(pages) == 1:
                # eval_mode=True: return the decoded text instead of streaming it to stdout
                text = _model.infer(_tokenizer, prompt=PROMPT, image_file=pages[0], ngram_window=128,
                                    eval_mode=True, **SIZES[MODE], **common)
            else:  # one call for all pages (base configuration only); pages are separated by <PAGE>
                text, _tokens = _model.infer_multi(_tokenizer, prompt="<image>Multi page parsing.",
                                                   image_files=pages, image_size=1024, ngram_window=1024, **common)
        return text, len(pages)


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
    return {"status": "ok", "model": MODEL, "mode": MODE, "prompt": PROMPT, "max_length": MAX_LENGTH,
            "max_seconds": MAX_SECONDS,
            "no_repeat_ngram_size": NO_REPEAT_NGRAM, "gpu": torch.cuda.get_device_name(0)}


if __name__ == "__main__":
    uvicorn.run(app, host=os.environ.get("OCR_HOST", "127.0.0.1"), port=int(os.environ.get("OCR_PORT", "8001")))
