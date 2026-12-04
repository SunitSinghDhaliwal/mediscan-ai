"""One-time download of the BioClinicalBERT model for the optional term check.  python scripts/fetch_models.py

This is the only step that uses the internet, and it sends no patient data: it fetches the public model files
(emilyalsentzer/Bio_ClinicalBERT, about 440 MB) into the Hugging Face cache (~/.cache/huggingface), or into
--out for a computer without internet (copy that folder over and set MEDISCAN_CLINICAL_BERT_MODEL to it).
After this, MediScan loads the model from local files only and never goes online.
Needs: pip install -r requirements-ai.txt
"""
import argparse

MODEL = "emilyalsentzer/Bio_ClinicalBERT"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--out", help="save to this folder instead of the Hugging Face cache")
    a = ap.parse_args()
    from transformers import AutoModelForMaskedLM, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForMaskedLM.from_pretrained(a.model)
    if a.out:
        tok.save_pretrained(a.out)
        model.save_pretrained(a.out)
        print(f"saved to {a.out}; set MEDISCAN_CLINICAL_BERT_MODEL={a.out}")
    else:
        print(f"{a.model} is in the Hugging Face cache; MediScan will load it from there, offline")


if __name__ == "__main__":
    main()
