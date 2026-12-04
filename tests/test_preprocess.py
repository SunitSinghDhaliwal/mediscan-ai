"""Image preprocessing: contrast correction for faded scans (clean scans must pass through untouched)."""
import glob

import cv2
import numpy as np

from conftest import DEMO, needs_tesseract
from mediscan.extract import image
from mediscan.extract.engine import Engine

LAB = DEMO / "clinical" / "P001_lab_report_1.jpg"


def fade(img: np.ndarray, ink: int = 110, paper: int = 210) -> np.ndarray:
    """A grey, washed-out copy: black becomes `ink`, white becomes `paper`."""
    return (ink + img.astype(np.float32) / 255 * (paper - ink)).astype(np.uint8)


def test_clean_demo_pages_are_not_touched():
    for f in sorted(glob.glob(str(DEMO / "**" / "*.jpg"), recursive=True))[::7]:
        img = cv2.imread(f)
        out, changed = image.correct_contrast(img)
        assert not changed and out is img, f


def test_faded_page_is_stretched_back():
    faded = fade(cv2.imread(str(LAB)))
    ink, paper = image.contrast(faded)
    assert paper - ink < image.LOW_CONTRAST
    out, changed = image.correct_contrast(faded)
    ink2, paper2 = image.contrast(out)
    assert changed and paper2 - ink2 > 200


def test_blank_page_is_left_alone():
    blank = np.full((200, 200, 3), 230, np.uint8)
    assert image.correct_contrast(blank)[1] is False


@needs_tesseract
def test_faded_lab_report_reads_like_the_clean_one(monkeypatch):
    clean = Engine(ocr="tesseract").process(LAB.read_bytes(), "lab.jpg")
    ok, buf = cv2.imencode(".jpg", fade(cv2.imread(str(LAB))))
    corrected = Engine(ocr="tesseract").process(buf.tobytes(), "faded.jpg")
    monkeypatch.setattr(image, "correct_contrast", lambda im: (im, False))
    uncorrected = Engine(ocr="tesseract").process(buf.tobytes(), "faded.jpg")
    tests = lambda r: {row["test"] for row in r.tables.get("results", [])}  # noqa: E731
    assert len(tests(clean)) >= 8
    assert tests(clean) <= tests(corrected)
    assert len(tests(uncorrected)) < len(tests(clean)) // 2  # without the correction most rows are lost
