"""Download the third-party drug datasets into datasets/raw/ (gitignored).  python scripts/fetch_datasets.py

- DDInter (ddinter.scbdd.com): drug-drug interactions with severity (Major/Moderate/Minor/Unknown).
  The site publishes CSVs for ATC groups A, B, D, H, L, P, R, V only - so pairs where both drugs are
  e.g. cardiovascular (C) are missing; datasets/curated_interactions.json fills the important ones.
  Free for academic, non-commercial use - see https://ddinter.scbdd.com/terms/
- A-Z Medicine Dataset of India (Kaggle, shudhanshusingh): ~254k Indian brands -> compositions.
  Needs KAGGLE_API_TOKEN (environment or repo-root .env).

Standard library only.
"""
import argparse
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "datasets" / "raw"
DDINTER = "https://ddinter.scbdd.com/static/media/download/ddinter_downloads_code_{}.csv"
DDINTER_CODES = "ABDHLPRV"
KAGGLE = "https://www.kaggle.com/api/v1/datasets/download/shudhanshusingh/az-medicine-dataset-of-india"


def _token() -> str | None:
    if os.environ.get("KAGGLE_API_TOKEN"):
        return os.environ["KAGGLE_API_TOKEN"]
    env = ROOT / ".env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("KAGGLE_API_TOKEN=") and line.split("=", 1)[1].strip():
                return line.split("=", 1)[1].strip()
    return None


def _download(url: str, dest: Path, headers: dict[str, str] | None = None) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "mediscan-fetch/1.0", **(headers or {})})
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 16):
            f.write(chunk)
    tmp.replace(dest)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true", help="download again even if present")
    args = ap.parse_args()

    ddinter = RAW / "ddinter"
    ddinter.mkdir(parents=True, exist_ok=True)
    for code in DDINTER_CODES:
        dest = ddinter / f"code_{code}.csv"
        if dest.exists() and not args.force:
            continue
        print(f"DDInter {code} ...")
        _download(DDINTER.format(code), dest)

    india = RAW / "india"
    india.mkdir(parents=True, exist_ok=True)
    csv_path = india / "A_Z_medicines_dataset_of_India.csv"
    if not csv_path.exists() or args.force:
        token = _token()
        if not token:
            sys.exit("set KAGGLE_API_TOKEN (Kaggle > Settings > API > Create New Token) in .env or the environment")
        print("Kaggle A-Z Medicine Dataset of India ...")
        zip_path = india / "az.zip"
        _download(KAGGLE, zip_path, {"Authorization": f"Bearer {token}"})
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(india)
        zip_path.unlink()
    print(f"datasets ready in {RAW}")


if __name__ == "__main__":
    main()
