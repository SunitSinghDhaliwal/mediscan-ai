"""Kept for compatibility: generates the synthetic dataset. See mediscan/synth/generate.py."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mediscan.synth.generate import main  # noqa: E402

if __name__ == "__main__":
    main()
