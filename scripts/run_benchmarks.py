"""Thin CLI wrapper invoking ``backend/run_experiments.py``.

    python scripts/run_benchmarks.py
"""

from __future__ import annotations

import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT_DIR, "backend"))

from run_experiments import main  # noqa: E402

if __name__ == "__main__":
    main()
