"""Extraction engine: multi-page documents, OCR engine selection and fallback, Unlimited-OCR output parsing,
and (when Tesseract is installed) a real read of demo papers."""
import json

import cv2
import numpy as np
import pymupdf
import pytest

from conftest import DEMO, needs_tesseract
from mediscan.extract.engine import Engine, looks_readable
from mediscan.extract.image import PAGE_GAP, load_pages, stack
from mediscan.ocr import unlimited
from mediscan.ocr.base import Line, OcrPage, Word, merge


def page_of(*texts: str, w: int = 800, h: int = 1000, engine: str = "tesseract") -> OcrPage:
    lines = [Line([Word(t, (50, 40 + 30 * i, 50 + 12 * len(t), 60 + 30 * i), 0.9) for t in [text]])
             for i, text in enumerate(texts)]
    return OcrPage(w, h, lines, engine)


def pdf_bytes(sizes: list[tuple[int, int]]) -> bytes:
    """A PDF with one blank page per (width, height) in points."""
    doc = pymupdf.open()
    for w, h in sizes:
        doc.new_page(width=w, height=h)
    return doc.tobytes()


# ---- stacking and merging pages -------------------------------------------------------------------

def test_stack_puts_pages_under_each_other():
    a, b = np.zeros((100, 80, 3), np.uint8), np.zeros((50, 120, 3), np.uint8)
    img, offsets = stack([a, b])
    assert offsets == [0, 100 + PAGE_GAP]
    assert img.shape == (150 + PAGE_GAP, 120, 3)


def test_single_page_is_unchanged():
    a = np.zeros((100, 80, 3), np.uint8)
    img, offsets = stack([a])
    assert img is a and offsets == [0]


def test_merge_shifts_boxes_of_later_pages():
    p1, p2 = page_of("first page"), page_of("second page", engine="unlimited")
    merged = merge([p1, p2], [0, 1024], 800, 2024)
    assert [l.text for l in merged.lines] == ["first page", "second page"]
    assert merged.lines[0].box[1] == 40 and merged.lines[1].box[1] == 40 + 1024
    assert merged.engine == "tesseract + unlimited"
    assert p2.lines[0].box[1] == 40  # the input pages are not modified


def test_load_pages_reads_every_pdf_page():
    pages, total = load_pages(pdf_bytes([(300, 400), (300, 400), (200, 300)]))
    assert total == 3 and len(pages) == 3


def test_load_pages_caps_long_pdfs(monkeypatch):
    from mediscan.extract import image
    monkeypatch.setattr(image, "MAX_PAGES", 2)
    pages, total = image.load_pages(pdf_bytes([(200, 200)] * 4))
    assert total == 4 and len(pages) == 2


def test_engine_reads_all_pages_of_a_pdf(monkeypatch):
    seen = []

    def fake_ocr(self, data, filename, img, page_no=0, name=None):
        seen.append((page_no, img.shape[:2]))
        h, w = img.shape[:2]
        text = ["DISCHARGE SUMMARY", "Patient Name: Asha Rani"] if page_no == 0 else ["Advice on discharge", "Review after 7 days"]
        return page_of(*text, w=w, h=h)

    monkeypatch.setattr(Engine, "page_ocr", fake_ocr)
    res = Engine(ocr="tesseract").process(pdf_bytes([(400, 500), (400, 500)]), "two.pdf")
    assert [p for p, _ in seen] == [0, 1]
    first_h = seen[0][1][0]
    assert res.doc_type == "discharge_summary"
    assert (res.pages, res.pages_total) == (2, 2)
    assert res.height == 2 * first_h + PAGE_GAP
    ys = [w[1][1] for line in res.ocr["lines"] for w in line["words"]]
    assert max(ys) > first_h  # page-2 words sit below page 1 in the stacked image
    assert "Review after 7 days" in res.to_json()["ocr_text"]


# ---- engine selection, timeout and fallback --------------------------------------------------------

def blank_png() -> bytes:
    ok, buf = cv2.imencode(".png", np.full((200, 160, 3), 255, np.uint8))
    return buf.tobytes()


def test_auto_uses_gpu_server_with_configured_timeout(monkeypatch):
    calls = {}
    monkeypatch.setattr(unlimited, "health", lambda url: {"status": "ok"})

    def fake_run(data, filename, url, w, h, timeout):
        calls["timeout"] = timeout
        return page_of("Prescription", "OPD No: 1", "Rx", "Tab. Dolo 650 1-0-1", "Follow-up 7 days", w=w, h=h,
                       engine="unlimited")

    monkeypatch.setattr(unlimited, "run", fake_run)
    res = Engine(ocr="auto", timeout=42).process(blank_png(), "rx.png")
    assert calls["timeout"] == 42
    assert res.engine == "unlimited"


def test_auto_falls_back_to_tesseract_when_gpu_fails(monkeypatch):
    monkeypatch.setattr(unlimited, "health", lambda url: {"status": "ok"})

    def boom(*a, **k):
        raise TimeoutError("read timed out")

    monkeypatch.setattr(unlimited, "run", boom)
    monkeypatch.setattr(Engine, "_tesseract", staticmethod(lambda img, note=None: page_of("x", engine=f"tesseract ({note})")))
    res = Engine(ocr="auto").process(blank_png(), "x.png")
    assert res.engine == "tesseract (GPU OCR failed)"


def test_forced_unlimited_does_not_fall_back(monkeypatch):
    def boom(*a, **k):
        raise TimeoutError("read timed out")

    monkeypatch.setattr(unlimited, "run", boom)
    with pytest.raises(TimeoutError):
        Engine(ocr="unlimited").process(blank_png(), "x.png")


def test_garbled_gpu_output_is_reread(monkeypatch):
    monkeypatch.setattr(unlimited, "health", lambda url: {"status": "ok"})
    loop = " ".join(["the table"] * 60)
    monkeypatch.setattr(unlimited, "run", lambda *a, **k: OcrPage(160, 200, [Line([Word(t, (0, 0, 1, 1), .9) for t in loop.split()])],
                                                                  "unlimited"))
    monkeypatch.setattr(Engine, "_tesseract", staticmethod(lambda img, note=None: page_of("x", engine=f"tesseract ({note})")))
    assert Engine(ocr="auto").process(blank_png(), "x.png").engine == "tesseract (GPU output unreadable)"


def test_looks_readable():
    assert not looks_readable(page_of("a"))
    assert looks_readable(page_of(*"Patient name Asha Rani age 40 sex F".split()))


def test_cached_gpu_result_per_page(tmp_path, monkeypatch):
    data = pdf_bytes([(300, 400), (300, 400)])
    import hashlib
    sha = hashlib.sha256(data).hexdigest()
    (tmp_path / f"{sha}.json").write_text(json.dumps({"text": "<|det|>title [10, 10, 500, 40]<|/det|>DISCHARGE SUMMARY", "ms": 5}))
    (tmp_path / f"{sha}_p2.json").write_text(json.dumps({"text": "<|det|>text [10, 10, 500, 40]<|/det|>Second page text", "ms": 5}))
    monkeypatch.setattr(Engine, "engine_name", lambda self: "tesseract")
    res = Engine(ocr="auto", cache_dir=tmp_path).process(data, "two.pdf")
    assert res.pages == 2 and res.engine == "unlimited (cached GPU run)"
    assert "Second page text" in res.to_json()["ocr_text"]


# ---- Unlimited-OCR output ---------------------------------------------------------------------------

def test_unlimited_parse_scales_boxes_and_reads_tables():
    text = ("<|det|>title [100, 50, 600, 80]<|/det|>LAB REPORT\n"
            "<|det|>table [100, 100, 900, 200]<|/det|><table><tr><td>Test</td><td>Result</td></tr>"
            "<tr><td>Haemoglobin</td><td>11.2</td></tr></table>")
    page = unlimited.parse(text, 999 * 2, 999)
    assert page.lines[0].text == "LAB REPORT"
    assert page.lines[0].box[0] == pytest.approx(200, abs=1)  # x scaled by width / 999
    assert page.tables == [[["Test", "Result"], ["Haemoglobin", "11.2"]]]


def test_unlimited_parse_without_grounding_keeps_lines():
    page = unlimited.parse("Name: Asha\nAge: 40\n", 800, 1000)
    assert [l.text for l in page.lines] == ["Name: Asha", "Age: 40"]


# ---- real reads with Tesseract -----------------------------------------------------------------------

@needs_tesseract
@pytest.mark.parametrize("name", ["P001_prescription_1", "P001_lab_report_1", "P002_discharge_summary_1"])
def test_tesseract_reads_demo_papers(name):
    truth = json.loads((DEMO / "clinical" / "truth" / f"{name}.json").read_text())
    res = Engine(ocr="tesseract").process((DEMO / "clinical" / f"{name}.jpg").read_bytes(), f"{name}.jpg")
    assert res.doc_type == truth["doc_type"]
    assert res.fields["patient_name"]["value"] == truth["patient_name"]


@needs_tesseract
def test_tesseract_reads_a_two_page_pdf():
    doc = pymupdf.open()
    for name in ("P002_discharge_summary_1", "P002_lab_report_1"):
        img = pymupdf.open(DEMO / "clinical" / f"{name}.jpg")
        rect = img[0].rect
        doc.new_page(width=rect.width, height=rect.height).insert_image(rect, filename=str(DEMO / "clinical" / f"{name}.jpg"))
    res = Engine(ocr="tesseract").process(doc.tobytes(), "two.pdf")
    assert res.doc_type == "discharge_summary" and res.pages == 2
    lab = json.loads((DEMO / "clinical" / "truth" / "P002_lab_report_1.json").read_text())
    assert lab["lab_id"] in res.to_json()["ocr_text"]  # text from page 2 was read


def test_gpu_readings_can_be_saved_and_replayed(monkeypatch, tmp_path):
    """--save-ocr on the GPU machine writes each page's raw Unlimited-OCR reading under the key the cache uses;
    a later run anywhere reads the page from there without the GPU."""
    raw = "<|det|>Patient Name: Asha Rao [10, 10, 400, 40]<|/det|>"
    monkeypatch.setattr(unlimited, "run", lambda data, filename, url, w, h, timeout: unlimited.parse(raw, w, h))
    data = cv2.imencode(".png", np.full((200, 160, 3), 255, np.uint8))[1].tobytes()
    Engine(ocr="unlimited", save_dir=tmp_path).process(data, "a.png")
    saved = list(tmp_path.glob("*.json"))
    assert len(saved) == 1 and json.loads(saved[0].read_text())["text"] == raw
    monkeypatch.setattr(unlimited, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("GPU called")))
    r = Engine(ocr="tesseract", cache_dir=tmp_path).process(data, "a.png")
    assert r.engine == "unlimited (cached GPU run)" and "Asha Rao" in r.to_json()["ocr_text"]
