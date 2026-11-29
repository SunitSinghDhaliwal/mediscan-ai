"""Quick Unlimited-OCR check on the 10 papers used in the live demo (one Kaggle T4, runs in the foreground).

Paste into a Kaggle notebook cell (GPU T4, Internet on, dataset mediscan-ocr-input attached):
    !pip -q install transformers==4.57.1 einops==0.8.2 addict==2.4.0 easydict==1.13
    then run this file's code (the notebook cell runs it base64-encoded, see kaggle/README note in the code). Every page prints a line as it finishes; the result is /kaggle/working/ocr_demo.zip.
Import on the laptop:  python scripts/import_kaggle_ocr.py <unzipped folder> --images demo/data
"""
import glob
import json
import shutil
import tempfile
import time
from pathlib import Path

import torch
from PIL import Image
from transformers import AutoModel, AutoTokenizer

DEMO = [  # the papers shown in the demo script
    "emr_0001.jpg", "emr_0002.jpg", "emr_0003.jpg",                        # encounter forms, adult + child
    "P001_intake_1.jpg", "P001_prescription_2.jpg", "P004_lab_report_3.jpg",  # allergy clash, potassium trend
    "C103_claim_form.jpg", "C103_discharge_summary.jpg", "C103_hospital_bill.jpg",  # flagged claim
    "C101_hospital_bill.jpg",                                              # the patient's claim
]
# the dataset holds the images as a zip split into mediscan_partNN.bin pieces
pkg = Path("/kaggle/temp/demo")
if not (pkg / "images").exists():
    import zipfile
    parts = sorted(glob.glob("/kaggle/input/**/mediscan_part*.bin", recursive=True))
    pkg.mkdir(parents=True, exist_ok=True)
    with open(pkg / "all.zip", "wb") as z:
        for part in parts:
            z.write(Path(part).read_bytes())
    zipfile.ZipFile(pkg / "all.zip").extractall(pkg)
root = pkg / "images"
out = Path("/kaggle/working/ocr_demo")
out.mkdir(parents=True, exist_ok=True)
files = []
for name in DEMO:
    hit = next(iter(root.rglob(name)), None)
    print(("found  " if hit else "MISSING"), name, flush=True)
    if hit:
        files.append(hit)

# T4/P100 have no bfloat16, and in float16 the model fails (masked_scatter_: Half vs Float), so use float32
dtype = torch.bfloat16 if torch.cuda.get_device_capability(0)[0] >= 8 else torch.float32
print("GPU", torch.cuda.get_device_name(0), dtype, flush=True)
t = time.time()
tok = AutoTokenizer.from_pretrained("baidu/Unlimited-OCR", trust_remote_code=True)
model = AutoModel.from_pretrained("baidu/Unlimited-OCR", trust_remote_code=True, use_safetensors=True,
                                  torch_dtype=dtype).eval().cuda()
print(f"model loaded in {time.time() - t:.0f} s", flush=True)

t_all = time.time()
for i, f in enumerate(files):
    dst = out / f.relative_to(root).with_suffix(".json")
    dst.parent.mkdir(parents=True, exist_ok=True)
    w, h = Image.open(f).size
    t0 = time.time()
    try:
        with torch.inference_mode(), tempfile.TemporaryDirectory() as tmp:
            text = model.infer(tok, prompt="<image>Document parsing", image_file=str(f), output_path=tmp,
                               base_size=1024, image_size=1024, crop_mode=False, max_length=2048,
                               no_repeat_ngram_size=35, ngram_window=128, save_results=False, eval_mode=True)
    except Exception as e:  # keep going, record the failure
        text = f"ERROR {type(e).__name__}: {e}"
    ms = int((time.time() - t0) * 1000)
    dst.write_text(json.dumps({"text": text, "ms": ms, "width": w, "height": h}))
    print(f"[{i + 1}/{len(files)}] {f.name}: {ms / 1000:.0f} s, {len(text)} chars (total {time.time() - t_all:.0f} s)", flush=True)

shutil.make_archive("/kaggle/working/ocr_demo", "zip", out)
print("done: /kaggle/working/ocr_demo.zip", flush=True)
