"""OCR benchmark set: transcription recording, capture geometry, builder output, scoring, PaddleOCR adapter."""
import json
import random
from collections import Counter

import numpy as np
import pytest
from PIL import Image

from mediscan.ocr import paddle
from mediscan.ocr.textmetrics import clean_markup, contains, score_page, tokens
from mediscan.synth import capture, extra_docs, ocrbench, official
from mediscan.synth.canvas import Canvas
from mediscan.synth.textlog import lines, reading_text


def test_every_drawn_string_is_recorded_and_grouped_into_lines():
    c = Canvas(800, 400)
    c.text(40, 40, "Patient Name:", 20)
    c.value("name", "Asha Rao", 192, 37, 20)
    c.text(600, 40, "Date:", 20)
    c.text(40, 120, "Rx", 30, "bold")
    ls = lines(c.d.spans)
    assert [l["text"] for l in ls] == ["Patient Name: Asha Rao", "Date:", "Rx"]
    assert ls[0]["hand"] == [0, 0, 1, 1]
    assert reading_text(ls).splitlines() == ["Patient Name: Asha Rao Date:", "Rx"]


@pytest.mark.parametrize("profile", list(capture.PROFILES))
def test_capture_matrix_keeps_boxes_on_the_ink(profile):
    for seed in range(3):
        img = Image.new("RGB", (1000, 1400), (252, 252, 250))
        boxes = [(100, 100, 220, 160), (700, 1150, 860, 1250), (450, 600, 560, 700)]
        for b in boxes:
            img.paste((0, 0, 0), b)
        out, M, meta, fmt, q = capture.apply(profile, img, random.Random(seed))
        a = np.array(out.convert("L"))
        for b in boxes:
            quad = np.array(capture.transform_box(M, list(b)))
            cx, cy = quad.mean(axis=0)
            assert 0 <= cx < a.shape[1] and 0 <= cy < a.shape[0], (profile, meta)
            assert a[int(cy), int(cx)] < 110, (profile, seed, meta, a[int(cy), int(cx)])


@pytest.mark.parametrize("kind", list(ocrbench.KINDS))
def test_builder_writes_a_complete_truth_file(tmp_path, kind):
    (tmp_path / "images").mkdir()
    (tmp_path / "truth").mkdir()
    row = ocrbench.build_one((7, kind, "phone", 36, tmp_path, True))
    t = json.loads((tmp_path / "truth" / f"{row['id']}.json").read_text(encoding="utf-8"))
    assert (tmp_path / t["file"]).is_file()
    assert t["lines"] and t["key_values"], kind
    if not kind.startswith("encounter"):  # the encounter forms copy the original dataset's layout, no footer
        assert "SYNTHETIC SAMPLE" in t["text"]
    W, H = t["width"], t["height"]
    assert all(-2 <= x <= W + 2 and -2 <= y <= H + 2 for l in t["lines"] for x, y in l["quad"])
    assert all(len(l["hand"]) == len(l["text"].split()) for l in t["lines"])
    assert score_page(t, t["text"])["recall"] == 1.0


def test_builder_is_deterministic(tmp_path):
    for d in ("a", "b"):
        (tmp_path / d / "images").mkdir(parents=True)
        (tmp_path / d / "truth").mkdir()
        ocrbench.build_one((3, "rx_handwritten", "flatbed", 36, tmp_path / d, False))
    ta = json.loads((tmp_path / "a" / "truth" / "0003_rx_handwritten.json").read_text(encoding="utf-8"))
    tb = json.loads((tmp_path / "b" / "truth" / "0003_rx_handwritten.json").read_text(encoding="utf-8"))
    assert ta["text"] == tb["text"] and ta["lines"] == tb["lines"]


def test_plan_is_stratified():
    rows = ocrbench.plan(4000, 36)
    assert len(rows) == 4000 and len({i for i, _, _ in rows}) == 4000
    kinds = Counter(k for _, k, _ in rows)
    assert set(kinds) == set(ocrbench.KINDS) and min(kinds.values()) >= 100
    caps = Counter(p for _, _, p in rows)
    assert abs(caps["phone"] / 4000 - capture.PROFILES["phone"]) < 0.01
    smoke = ocrbench.smoke_ids(rows)
    assert len(smoke) == len({(k, p) for _, k, p in rows})


def test_tokens_and_markup_cleaning():
    assert tokens("Name: (Aspirin) 140/90, 5.6% 1-0-1 —") == ["name", "aspirin", "140/90", "5.6", "1-0-1"]
    raw = ("<|det|>title [10, 10, 500, 40]<|/det|># LAB REPORT\n<|det|>table [10, 50, 900, 300]<|/det|>"
           "<table><tr><td>Haemoglobin</td><td>13.5</td></tr><tr><td>TSH</td><td>2.1</td></tr></table>\n"
           "<|ref|>image<|/ref|>**Dr.&nbsp;Rao**")
    plain = clean_markup(raw)
    assert tokens(plain) == ["lab", "report", "haemoglobin", "13.5", "tsh", "2.1", "dr", "rao"]
    assert contains(" ".join(tokens(plain)), "Haemoglobin 13.5")


def test_score_page_counts_handwriting_and_ignores_stamps():
    truth = {"text": "Name: Asha Rao\nTSH 2.10", "key_values": [{"key": "n", "value": "Asha Rao"}],
             "lines": [{"text": "Name: Asha Rao", "hand": [0, 1, 1]}, {"text": "TSH 2.10", "hand": [0, 0]}]}
    s = score_page(truth, "Name Asha Roa TSH 2.10 PAID", ignore=["PAID"])
    assert s["recall"] == pytest.approx(4 / 5) and s["precision"] == pytest.approx(4 / 5)  # "roa" is extra
    assert s["hand_m"] / s["hand_n"] == pytest.approx(0.5)
    assert s["kv_hit"] == 0 and s["num_m"] == 1


def test_paddle_adapter_reads_v3_results(monkeypatch):
    class Fake:
        def predict(self, img):
            return [{"rec_texts": ["Patient Name: Asha Rao", "Date: 01/02/2026", "TSH 2.1"],
                     "rec_scores": [0.98, 0.95, 0.9],
                     "rec_polys": [np.array([[10, 10], [300, 10], [300, 40], [10, 40]]),
                                   np.array([[400, 12], [600, 12], [600, 38], [400, 38]]),
                                   np.array([[10, 80], [120, 80], [120, 110], [10, 110]])]}]
    monkeypatch.setattr(paddle, "engine", lambda **kw: Fake())
    page = paddle.run(np.zeros((200, 700, 3), np.uint8))
    assert page.engine == "paddle"
    assert page.text.splitlines() == ["Patient Name: Asha Rao Date: 01/02/2026", "TSH 2.1"]


@pytest.mark.parametrize("kind", list(extra_docs.BUILDERS) + list(official.BUILDERS))
def test_new_page_types_keep_their_text_on_the_paper(kind):
    builders = {**extra_docs.BUILDERS, **official.BUILDERS}
    for seed in range(25):
        sheet, _ = builders[kind](random.Random(seed), seed % 3 == 0)
        w, h = sheet.img.size
        for sp in sheet.d.spans:
            x0, y0, x1, y1 = sp["bbox"]
            assert x0 >= -1 and y0 >= -1 and x1 <= w + 1 and y1 <= h + 1, (kind, seed, sp)
