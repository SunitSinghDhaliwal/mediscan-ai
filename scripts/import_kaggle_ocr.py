"""Turn a Kaggle Unlimited-OCR run into the OCR cache the app reads.

    python scripts/import_kaggle_ocr.py <ocr output folder> [--images demo/data]

The Kaggle notebook (kaggle/run_unlimited_ocr.py) and scripts/ocr_batch.py write <relative path>.json for every
image they read;
the app looks results up by the image's SHA-256, so this copies each one to ocr_cache/unlimited/<sha>.json.
It also writes ocr_cache/unlimited_by_path/ (same files, original layout) for eval/eval_forms.py --ocr-dir.
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".pdf")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("ocr_dir", type=Path)
    ap.add_argument("--images", type=Path, default=ROOT / "demo" / "data")
    args = ap.parse_args()
    out = ROOT / "ocr_cache" / "unlimited"
    by_path = ROOT / "ocr_cache" / "unlimited_by_path"
    out.mkdir(parents=True, exist_ok=True)
    n = bad = missing = 0
    for j in sorted(args.ocr_dir.rglob("*.json")):
        if j.name.startswith("_"):
            continue
        rel = j.relative_to(args.ocr_dir)
        img = next((args.images / rel.with_suffix(ext) for ext in IMAGE_EXTS
                    if (args.images / rel.with_suffix(ext)).is_file()), None)
        if img is None:
            missing += 1
            continue
        d = json.loads(j.read_text())
        if str(d.get("text", "")).startswith("ERROR"):
            bad += 1
            continue
        sha = hashlib.sha256(img.read_bytes()).hexdigest()
        (out / f"{sha}.json").write_text(json.dumps(d))
        dst = by_path / j.relative_to(args.ocr_dir)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(j, dst)
        n += 1
    print(f"cached {n} results in {out} ({bad} OCR errors skipped, {missing} without a matching image)")


if __name__ == "__main__":
    main()
