"""Send every image in a folder through ocr_server and save the text next to it as <name>.md.

    python scripts/ocr_batch.py                                   # samples/synthetic -> samples/ocr
    python scripts/ocr_batch.py --src scans/ --out ocr_out/ --url http://127.0.0.1:8001

Skips files that already have output (use --force to redo). Writes timings to <out>/_timings.csv.
Standard library only.
"""
import argparse
import json
import mimetypes
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".pdf"}


def post_file(url: str, path: Path, timeout: float) -> dict:
    boundary = uuid.uuid4().hex
    ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{path.name}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n").encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(f"{url.rstrip('/')}/ocr", data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", type=Path, default=ROOT / "samples" / "synthetic")
    ap.add_argument("--out", type=Path, default=ROOT / "samples" / "ocr")
    ap.add_argument("--url", default="http://127.0.0.1:8001")
    ap.add_argument("--timeout", type=float, default=900)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in args.src.iterdir() if p.suffix.lower() in EXTS)
    timings = args.out / "_timings.csv"
    if not timings.exists():
        timings.write_text("file,pages,server_ms,total_ms,chars\n", encoding="utf-8")
    failed = 0
    for i, path in enumerate(files, 1):
        dest = args.out / f"{path.stem}.md"
        if dest.exists() and not args.force:
            continue
        t0 = time.perf_counter()
        try:
            res = post_file(args.url, path, args.timeout)
        except (urllib.error.URLError, TimeoutError) as e:
            failed += 1
            detail = e.read().decode(errors="replace")[:300] if isinstance(e, urllib.error.HTTPError) else str(e)
            print(f"[{i}/{len(files)}] {path.name}: FAILED {detail}")
            continue
        total_ms = int((time.perf_counter() - t0) * 1000)
        dest.write_text(res["text"], encoding="utf-8")
        with timings.open("a", encoding="utf-8") as f:
            f.write(f"{path.name},{res['pages']},{res['ms']},{total_ms},{len(res['text'])}\n")
        print(f"[{i}/{len(files)}] {path.name}: {res['ms'] / 1000:.1f}s, {len(res['text'])} chars"
              f" (from {res.get('output_file', '?')})")
    print(f"done; {failed} failed" if failed else "done")


if __name__ == "__main__":
    main()
