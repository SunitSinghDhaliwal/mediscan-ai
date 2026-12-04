# MediScan AI

Capstone project (TIET, CPG 36): it reads scanned medical papers and insurance claim papers, turns them into
patient records, raises clinical alerts and checks claims. Start with `README.md`, then `docs/ARCHITECTURE.md`.

- **"Carry out the tasks" / "do the GPU tasks"** means: follow `docs/GPU_MACHINE_TASKS.md`, step by step.
- **Patient data must never leave the machine.** Use no external or cloud APIs (OCR, LLM or anything else). Models
  run locally.
- **All papers are synthetic** (`mediscan/synth`). Fix readers to match the printed forms. Never edit answer keys
  (`checks/truth`, `data/ocr_bench/truth`, `demo/data/**/truth`) to make a check pass.
- **Before committing, run:**
  - `python -m pytest tests`
  - `cd backend && python -m pytest`
  - `python checks/run_checks.py --engine tesseract`
  The Tesseract path is the fallback on every laptop and must keep working.
- **Never commit to `main`:** use a branch and a pull request. Never commit `.env`, `data/` or `ocr_out/`.
