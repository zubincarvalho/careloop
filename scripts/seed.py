"""Reset the SQLite database and load the demo data. Run from backend/ via `make seed`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.db import SessionLocal  # noqa: E402
from app.seed import reset_db, seed  # noqa: E402

if __name__ == "__main__":
    reset_db()
    with SessionLocal() as db:
        print("seeded", seed(db))
