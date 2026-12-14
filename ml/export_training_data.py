#!/usr/bin/env python3
"""
Export training data from the backend database to ``ml/training_data.csv``.

One row per self-report label (Paas probes and slider ratings), with the
model's input features at the moment the label's window ends. The features
come from the backend's own code (``backend/app/load_features.py`` via
``backend/app/training_data.py``), the same code that builds live estimates,
so training and inference can't drift apart.

Usage:
    python ml/export_training_data.py                      # backend/adaptive_load.db
    DATABASE_URL=postgresql://... python ml/export_training_data.py
"""

import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(os.path.dirname(SCRIPT_DIR), "backend")
OUTPUT_PATH = os.environ.get("TRAINING_DATA_PATH", os.path.join(SCRIPT_DIR, "training_data.csv"))
SEQUENCES_PATH = os.environ.get("TRAINING_SEQUENCES_PATH", os.path.join(SCRIPT_DIR, "training_sequences.npz"))


def main() -> int:
    db_file = os.path.join(BACKEND_DIR, "adaptive_load.db")
    if "DATABASE_URL" not in os.environ:
        if not os.path.exists(db_file):
            print(f"ERROR: Database not found at {db_file}")
            print("Run the backend at least once, set DATABASE_URL, or use generate_synthetic_data.py "
                  "(for smoke tests only).")
            return 1
        os.environ["DATABASE_URL"] = f"sqlite:///{db_file}"
    sys.path.insert(0, BACKEND_DIR)

    from app.db import SessionLocal
    from app.training_data import write_csv

    with SessionLocal() as db:
        n = write_csv(db, OUTPUT_PATH, SEQUENCES_PATH)
    if n == 0:
        print("No effort labels found in the database. Nothing to export.")
        return 0
    print(f"Wrote {n} rows to {OUTPUT_PATH} (sequences: {SEQUENCES_PATH})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
