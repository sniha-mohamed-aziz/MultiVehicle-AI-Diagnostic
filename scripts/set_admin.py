"""Create the FIRST administrator (or list accounts) using the Firebase Admin SDK.

Why a script: roles live in Firebase custom claims that only trusted server code can write, so the very first
admin cannot be created from the web UI. Run it once from the backend environment, on your own machine:

    cd backend && python ../scripts/set_admin.py --email you@example.com
    cd backend && python ../scripts/set_admin.py --list

Prerequisites: backend/.env with FIREBASE_ENABLED=true, FIREBASE_PROJECT_ID and FIREBASE_CREDENTIALS_PATH
(see docs/FIREBASE_SETUP.md). The account must already exist (register it in the app first).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))


def promote(idp, email: str) -> dict:
    rec = idp.find_by_email(email)
    if rec is None:
        raise SystemExit(f"No Firebase account with e-mail {email!r}. Register it in the app first, then re-run.")
    idp.set_claims(rec["uid"], "admin", "active")
    idp.set_disabled(rec["uid"], False)
    idp.revoke(rec["uid"])  # the user's next token carries the new claims
    return idp.find_by_email(email) or rec


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--email", help="e-mail of an existing account to make administrator")
    g.add_argument("--list", action="store_true", help="list accounts with role and status")
    args = ap.parse_args()

    from app.services.firebase import FirebaseIdentityProvider, FirebaseNotConfigured

    try:
        idp = FirebaseIdentityProvider()
    except FirebaseNotConfigured as e:
        raise SystemExit(f"Firebase is not configured: {e}\nSee docs/FIREBASE_SETUP.md") from None

    if args.list:
        for u in idp.list_users():
            print(f"{u['uid']:30} {u['email'] or '-':35} {u['role']:11} {u['status']}")
        return
    rec = promote(idp, args.email)
    print(f"OK: {rec['email']} is now an active administrator. They must sign out and back in (or press 'Check again').")


if __name__ == "__main__":
    main()
