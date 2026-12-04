import importlib.util
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # the mediscan package lives at the repo root
    sys.path.insert(0, str(ROOT))

DEMO = ROOT / "demo" / "data"

needs_tesseract = pytest.mark.skipif(shutil.which("tesseract") is None, reason="Tesseract is not installed")


def load_script(rel: str):
    """Import a script that isn't part of a package (e.g. eval/eval_claims.py) as a module."""
    path = ROOT / rel
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
