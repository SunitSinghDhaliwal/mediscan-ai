"""Build the check set: one clean page of every document kind, each with its answer key.

    .venv/bin/python checks/make_checks.py            # writes checks/images and checks/truth

The pages come from the same generator as the 4,000-image OCR benchmark (mediscan/synth/ocrbench.py), captured
as a clean digital export so a failure points at the parser, not at the photo. The IRDAI claim form is made as
Part A, Part B, and both parts of the same claim in one two-page PDF. Same command, same pages (fixed seed).
"""
import json
import random
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from PIL import Image  # noqa: E402

from mediscan.synth import ocrbench  # noqa: E402
from mediscan.synth.insurance import make_claim  # noqa: E402

SEED = 4242
PROFILE = "digital"


def build(i: int, kind: str, name: str, out: Path) -> dict:
    """One page through the benchmark builder, renamed to <name>.<ext>."""
    row = ocrbench.build_one((i, kind, PROFILE, SEED, out, False))
    src = out / row["file"]
    dst = out / "images" / f"{name}{src.suffix}"
    src.rename(dst)
    truth_src = out / "truth" / f"{row['id']}.json"
    rec = json.loads(truth_src.read_text(encoding="utf-8"))
    rec["id"], rec["file"] = name, f"images/{dst.name}"
    truth_src.unlink()
    (out / "truth" / f"{name}.json").write_text(json.dumps(rec, ensure_ascii=False, default=str), encoding="utf-8")
    return rec


def main() -> None:
    out = HERE
    for d in ("images", "truth"):
        shutil.rmtree(out / d, ignore_errors=True)
        (out / d).mkdir(parents=True)
    made = []
    for i, kind in enumerate(ocrbench.KINDS, start=1):
        if kind == "claim_form":
            continue
        made.append(build(i, kind, kind, out))
    # the claim form: both parts of one claim, as two images and as one two-page PDF
    case = make_claim(901, random.Random(f"checks:{SEED}"), 0, [])
    parts = [(page, truth) for k, page, truth in case.docs if k == "claim_form"]
    render = ocrbench.render
    pages = []
    try:
        for n, (page, truth) in enumerate(parts):
            label = "a" if n == 0 else "b"
            ocrbench.render = lambda kind, rng, bil, _p=page, _t=truth: (_p, {"doc_type": "claim_form", **_t})
            rec = build(100 + n, "claim_form", f"claim_form_part_{label}", out)
            made.append(rec)
            pages.append(Image.open(out / rec["file"]).convert("RGB"))
    finally:
        ocrbench.render = render
    # the other variants of the two new official formats
    from mediscan.synth import official
    variants = [("vaccination_card", "vaccination_card_year1", lambda t: t["layout"] == "mcp_immunization_year1"),
                ("vaccination_card", "vaccination_card_year2", lambda t: t["layout"] == "mcp_immunization_year2"),
                ("medical_certificate", "medical_certificate_leave", lambda t: t["kind"] == "leave")]
    try:
        for n, (kind, name, want) in enumerate(variants):
            seed = 0
            while True:
                holder, truth = official.BUILDERS[kind](random.Random(f"checks:{name}:{seed}"))
                if want(truth):
                    break
                seed += 1
            ocrbench.render = lambda kind, rng, bil, _h=holder, _t=truth: (_h, _t)
            made.append(build(200 + n, kind, name, out))
    finally:
        ocrbench.render = render
    pdf = out / "images" / "claim_form_both_parts.pdf"
    pages[0].save(pdf, save_all=True, append_images=pages[1:], resolution=200)
    both = {"id": "claim_form_both_parts", "file": "images/claim_form_both_parts.pdf", "kind": "claim_form",
            "app_doc_type": "claim_form", "app_supported": True, "capture": PROFILE,
            "key_values": [kv for r in made if r["kind"] == "claim_form" for kv in r["key_values"]],
            "parts": [r["id"] for r in made if r["kind"] == "claim_form"]}
    (out / "truth" / "claim_form_both_parts.json").write_text(json.dumps(both, ensure_ascii=False), encoding="utf-8")
    print(f"{len(made) + 1} check documents in {out / 'images'}")


if __name__ == "__main__":
    main()
