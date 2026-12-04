# Reference files for the GPU machine

Kept for whoever sets up Unlimited-OCR again. The app does not import either file.

- `runScript.py`: the team's script that is known to work on the RTX A6000 (bfloat16). `ocr_server/server.py`
  uses the same settings.
- `modeling_unlimitedocr.py`: a copy of the model code (`trust_remote_code`) from the Unlimited-OCR model
  folder, for reading what `infer()` / `infer_multi()` do. The model loads its own copy from the weights
  folder, not this one.
