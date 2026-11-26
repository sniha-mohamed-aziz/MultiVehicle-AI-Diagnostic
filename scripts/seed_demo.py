"""Load clearly-labelled DEMO data into the configured database.

Usage (from repo root, with the backend venv active):
    python scripts/seed_demo.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.database import session as db_session  # noqa: E402
from app.database.seed import seed_demo_data  # noqa: E402
from app.services.catalog import seed_catalog  # noqa: E402

if __name__ == "__main__":
    db_session.init_db()
    with db_session.SessionLocal() as db:
        seed_catalog(db)
        seed_demo_data(db)
    print("DEMO data loaded (records are flagged is_demo=true).")
