"""Download DDInter's drug-drug interaction tables into datasets/raw/ddinter/ (gitignored).

    python scripts/fetch_datasets.py [--force]

Optional. With these files present, the clinical alerts add DDInter's major and moderate interactions to the
curated list in mediscan/clinical/alerts.py (see mediscan/clinical/ddinter.py); without them the curated list
is used alone.

DDInter (ddinter.scbdd.com) publishes CSVs for ATC groups A, B, D, H, L, P, R, V only, so pairs where both drugs
are e.g. cardiovascular (C) are missing; the curated list covers the important ones. Free for academic,
non-commercial use - see https://ddinter.scbdd.com/terms/ - which is why the files are not committed.

Standard library only.
"""
import argparse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "datasets" / "raw" / "ddinter"
DDINTER = "https://ddinter.scbdd.com/static/media/download/ddinter_downloads_code_{}.csv"
DDINTER_CODES = "ABDHLPRV"


def _download(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "mediscan-fetch/1.0"})
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 16):
            f.write(chunk)
    tmp.replace(dest)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="download again even if present")
    args = ap.parse_args()
    DEST.mkdir(parents=True, exist_ok=True)
    for code in DDINTER_CODES:
        dest = DEST / f"code_{code}.csv"
        if dest.exists() and not args.force:
            continue
        print(f"DDInter {code} ...")
        _download(DDINTER.format(code), dest)
    print(f"DDInter tables ready in {DEST}")


if __name__ == "__main__":
    main()
