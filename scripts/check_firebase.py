#!/usr/bin/env python3
"""Pre-flight check for linking AutoDiag Pro to YOUR Firebase project. Run from the repo root after filling backend/.env and frontend/.env:

    cd backend && python ../scripts/check_firebase.py            # offline consistency checks + live checks if credentials exist
    cd backend && python ../scripts/check_firebase.py --offline  # configuration checks only (no network)

Live checks (need the service-account key): Admin SDK init, Auth reachable (list 1 user), Firestore write/read/delete of one throw-away doc
in collection `_healthcheck`. Prints no secret. Exit code 0 = everything checked passed."""
import argparse
import re
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def read_env(p: Path) -> dict[str, str]:
    out = {}
    if p.exists():
        for ln in p.read_text().splitlines():
            m = re.match(r"\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*(#.*)?$", ln)
            if m and not ln.lstrip().startswith("#"):
                out[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return out


def config_problems(be: dict[str, str], fe: dict[str, str], base: Path = ROOT) -> list[str]:
    """Pure function (unit-tested): returns human-readable problems, [] when consistent."""
    p: list[str] = []
    placeholder = lambda v: (not v) or v.startswith("your-") or v in ("your-web-api-key", "your-app-id")  # noqa: E731
    if be.get("AUTH_MODE") != "firebase": p.append("backend/.env: AUTH_MODE must be 'firebase'")
    if be.get("FIREBASE_ENABLED", "").lower() != "true": p.append("backend/.env: FIREBASE_ENABLED must be 'true'")
    if placeholder(be.get("FIREBASE_PROJECT_ID", "")): p.append("backend/.env: FIREBASE_PROJECT_ID is empty or still the placeholder")
    cred = be.get("FIREBASE_CREDENTIALS_PATH", "")
    if not cred: p.append("backend/.env: FIREBASE_CREDENTIALS_PATH is empty (service-account JSON needed for roles/mirror)")
    elif not (Path(cred) if Path(cred).is_absolute() else base / "backend" / cred).exists(): p.append(f"backend/.env: credentials file not found: {cred}")
    if fe.get("VITE_AUTH_MODE") != "firebase": p.append("frontend/.env: VITE_AUTH_MODE must be 'firebase'")
    for k in ("VITE_FIREBASE_API_KEY", "VITE_FIREBASE_AUTH_DOMAIN", "VITE_FIREBASE_PROJECT_ID", "VITE_FIREBASE_APP_ID"):
        if placeholder(fe.get(k, "")): p.append(f"frontend/.env: {k} is empty or still the placeholder")
    if be.get("FIREBASE_PROJECT_ID") and fe.get("VITE_FIREBASE_PROJECT_ID") and be["FIREBASE_PROJECT_ID"] != fe["VITE_FIREBASE_PROJECT_ID"]:
        p.append("project id differs between backend/.env and frontend/.env (tokens would be rejected)")
    if fe.get("VITE_FIREBASE_AUTH_DOMAIN") and fe.get("VITE_FIREBASE_PROJECT_ID") and not fe["VITE_FIREBASE_AUTH_DOMAIN"].startswith(fe["VITE_FIREBASE_PROJECT_ID"]):
        p.append("VITE_FIREBASE_AUTH_DOMAIN does not start with the project id (usually <project-id>.firebaseapp.com)")
    if be.get("SECRET_KEY", "").startswith("change-me") or not be.get("SECRET_KEY"): p.append("backend/.env: SECRET_KEY is still the default")
    if cred and (ROOT / ".gitignore").exists() and "serviceAccount" not in (ROOT / ".gitignore").read_text() and "*.json" not in (ROOT / ".gitignore").read_text():
        p.append("warning: make sure the service-account key is git-ignored")
    return p


def live_checks(be: dict[str, str]) -> list[str]:
    errs: list[str] = []
    try:
        import firebase_admin
        from firebase_admin import auth, credentials, firestore
    except ImportError:
        return ["firebase-admin is not installed (pip install -r backend/requirements.txt)"]
    cred = be["FIREBASE_CREDENTIALS_PATH"]
    path = Path(cred) if Path(cred).is_absolute() else ROOT / "backend" / cred
    try:
        app = firebase_admin.initialize_app(credentials.Certificate(str(path)), {"projectId": be["FIREBASE_PROJECT_ID"]}, name="check")
        print("  ok  Admin SDK initialised")
    except Exception as e:
        return [f"Admin SDK init failed: {e}"]
    try:
        n = len(list(auth.list_users(max_results=1, app=app).users)); print(f"  ok  Firebase Authentication reachable ({n} user(s) sampled)")
    except Exception as e:
        errs.append(f"Authentication not reachable (is Authentication enabled in the console, and the key for this project?): {e}")
    try:
        db = firestore.client(app); ref = db.collection("_healthcheck").document(uuid.uuid4().hex)
        ref.set({"ok": True}); assert ref.get().to_dict() == {"ok": True}; ref.delete()
        print("  ok  Firestore write/read/delete works")
    except Exception as e:
        errs.append(f"Firestore not reachable (create the database in the console, Native mode): {e}")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); a = ap.parse_args()
    be, fe = read_env(ROOT / "backend" / ".env"), read_env(ROOT / "frontend" / ".env")
    probs = config_problems(be, fe)
    hard = [x for x in probs if not x.startswith("warning")]
    for x in probs: print(("  !!  " if not x.startswith("warning") else "  ~   ") + x)
    if not hard: print("  ok  configuration is consistent (backend/.env + frontend/.env)")
    if not a.offline and not hard:
        probs += live_checks(be)
        hard = [x for x in probs if not x.startswith("warning")]
    print("RESULT:", "OK - Firebase is linked" if not hard and not a.offline else ("configuration OK (offline only)" if not hard else f"{len(hard)} problem(s)"))
    return 0 if not hard else 1


if __name__ == "__main__":
    sys.exit(main())
