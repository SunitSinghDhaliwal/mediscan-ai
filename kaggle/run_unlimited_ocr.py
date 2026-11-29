"""Run Unlimited-OCR over every image in a folder tree on a Kaggle GPU and save the raw grounded output.

Kaggle notebook (GPU T4 or P100, Internet ON):
    !pip -q install transformers==4.57.1 einops==0.8.2 addict==2.4.0 easydict==1.13 pymupdf
    !python /kaggle/input/<dataset>/run_unlimited_ocr.py /kaggle/input/<dataset>/images /kaggle/working/ocr

Output: <out>/<same relative path>.json = {"text", "ms", "width", "height"}; already-done files are skipped,
so the run can be resumed. Copy the out folder back into ocr_cache/unlimited/ in the repo.
"""
import json
import sys
import tempfile
import time
from pathlib import Path

import torch
from PIL import Image
from transformers import AutoModel, AutoTokenizer

src, out = Path(sys.argv[1]), Path(sys.argv[2])
MODEL = sys.argv[3] if len(sys.argv) > 3 else "baidu/Unlimited-OCR"
out.mkdir(parents=True, exist_ok=True)
major, _ = torch.cuda.get_device_capability(0)
# T4/P100 have no bfloat16, and in float16 the model fails (masked_scatter_: Half vs Float), so use float32
dtype = torch.bfloat16 if major >= 8 else torch.float32
print("GPU", torch.cuda.get_device_name(0), dtype, flush=True)
tok = AutoTokenizer.from_pretrained(MODEL, trust_remote_code=True)
model = AutoModel.from_pretrained(MODEL, trust_remote_code=True, use_safetensors=True, torch_dtype=dtype).eval().cuda()

files = sorted(p for p in src.rglob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
print(len(files), "images", flush=True)
t_all = time.time()
for i, f in enumerate(files):
    dst = out / f.relative_to(src).with_suffix(".json")
    if dst.exists():
        continue
    dst.parent.mkdir(parents=True, exist_ok=True)
    w, h = Image.open(f).size
    t0 = time.time()
    try:
        with torch.inference_mode(), tempfile.TemporaryDirectory() as tmp:
            text = model.infer(tok, prompt="<image>Document parsing", image_file=str(f), output_path=tmp,
                               base_size=1024, image_size=1024, crop_mode=False, max_length=8192,
                               no_repeat_ngram_size=35, ngram_window=128, save_results=False, eval_mode=True)
    except Exception as e:  # keep going; record the failure
        text = f"ERROR {type(e).__name__}: {e}"
    ms = int((time.time() - t0) * 1000)
    dst.write_text(json.dumps({"text": text, "ms": ms, "width": w, "height": h}))
    print(f"[{i + 1}/{len(files)}] {f.name} {ms} ms  (elapsed {int(time.time() - t_all)} s)", flush=True)
print("done", flush=True)
