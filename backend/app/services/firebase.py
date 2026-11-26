"""Firebase integration: Admin SDK initialisation, identity provider and document store.

Nothing here contains credentials. The real implementations are only constructed when
FIREBASE_ENABLED=true and a service account (or Application Default Credentials) is available.
In every other situation the *Disabled/Null* implementations are returned, so the application
never pretends to be connected to Firebase.

Three interchangeable layers (selected by dependency, overridable in tests):
  * IdentityProvider  - verify ID tokens, read/update users and custom claims (Firebase Auth)
  * DocumentStore     - write-only Firestore mirror used by the backend (Admin SDK bypasses rules)
  * the *InMemory* variants - used by the test-suite; never wired in production.
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from app.core.config import get_settings

log = logging.getLogger("app.firebase")

ROLES = ("admin", "technician")
STATUSES = ("active", "pending", "disabled")


class FirebaseNotConfigured(RuntimeError):
    pass


class TokenInvalid(Exception):
    """The ID token is malformed, expired, revoked, or belongs to a disabled user."""


class ProviderUnavailable(Exception):
    """Firebase could not be reached (certificates, network)."""


class IdentityProvider(Protocol):
    def verify_token(self, token: str, check_revoked: bool = True) -> dict[str, Any]: ...
    def get_user(self, uid: str) -> dict[str, Any] | None: ...
    def find_by_email(self, email: str) -> dict[str, Any] | None: ...
    def list_users(self, limit: int = 500) -> list[dict[str, Any]]: ...
    def set_claims(self, uid: str, role: str, status: str) -> None: ...
    def set_disabled(self, uid: str, disabled: bool) -> None: ...
    def revoke(self, uid: str) -> None: ...
    def set_display_name(self, uid: str, name: str) -> None: ...


class DocumentStore(Protocol):
    enabled: bool

    def put(self, collection: str, doc_id: str, data: dict[str, Any]) -> None: ...
    def get(self, collection: str, doc_id: str) -> dict[str, Any] | None: ...


# --------------------------------------------------------------------------- Admin SDK app

_init_lock = threading.Lock()


@lru_cache
def get_firebase_app():
    """Initialise firebase-admin once. Raises FirebaseNotConfigured with an actionable message."""
    s = get_settings()
    if not s.firebase_enabled:
        raise FirebaseNotConfigured("Firebase is disabled (FIREBASE_ENABLED=false).")
    if not s.firebase_project_id:
        raise FirebaseNotConfigured("FIREBASE_PROJECT_ID is not set.")
    import firebase_admin
    from firebase_admin import credentials

    with _init_lock:
        try:
            return firebase_admin.get_app()
        except ValueError:
            pass
        if s.firebase_credentials_path:
            path = Path(s.firebase_credentials_path).expanduser()
            if not path.is_file():
                raise FirebaseNotConfigured(f"FIREBASE_CREDENTIALS_PATH does not point to a file: {path}")
            cred = credentials.Certificate(str(path))
        else:
            cred = credentials.ApplicationDefault()
        return firebase_admin.initialize_app(cred, {"projectId": s.firebase_project_id})


def _iso(ms: int | None) -> str | None:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat() if ms else None


def _record(u) -> dict[str, Any]:
    claims = u.custom_claims or {}
    meta = u.user_metadata
    return {
        "uid": u.uid, "email": u.email, "display_name": u.display_name or "", "email_verified": bool(u.email_verified),
        "disabled": bool(u.disabled), "role": claims.get("role") if claims.get("role") in ROLES else "technician",
        "status": claims.get("status") if claims.get("status") in STATUSES else "pending",
        "created_at": _iso(getattr(meta, "creation_timestamp", None)), "last_sign_in": _iso(getattr(meta, "last_sign_in_timestamp", None)),
    }


class FirebaseIdentityProvider:
    def __init__(self) -> None:
        self.app = get_firebase_app()

    def verify_token(self, token: str, check_revoked: bool = True) -> dict[str, Any]:
        from firebase_admin import auth, exceptions

        try:
            d = auth.verify_id_token(token, app=self.app, check_revoked=check_revoked)
        except auth.CertificateFetchError as e:
            raise ProviderUnavailable("certificate fetch failed") from e
        except (ValueError, auth.InvalidIdTokenError, auth.ExpiredIdTokenError, auth.RevokedIdTokenError, auth.UserDisabledError) as e:
            raise TokenInvalid(type(e).__name__) from e
        except exceptions.FirebaseError as e:
            raise ProviderUnavailable(type(e).__name__) from e
        role, status = d.get("role"), d.get("status")
        return {
            "uid": d["uid"], "email": d.get("email"), "name": d.get("name") or "", "email_verified": bool(d.get("email_verified")),
            "role": role if role in ROLES else "technician", "status": status if status in STATUSES else "pending",
            "provisioned": role in ROLES and status in STATUSES,
        }

    def get_user(self, uid: str) -> dict[str, Any] | None:
        from firebase_admin import auth

        try:
            return _record(auth.get_user(uid, app=self.app))
        except auth.UserNotFoundError:
            return None

    def find_by_email(self, email: str) -> dict[str, Any] | None:
        from firebase_admin import auth

        try:
            return _record(auth.get_user_by_email(email, app=self.app))
        except auth.UserNotFoundError:
            return None

    def list_users(self, limit: int = 500) -> list[dict[str, Any]]:
        from firebase_admin import auth

        out: list[dict[str, Any]] = []
        page = auth.list_users(app=self.app)
        while page is not None and len(out) < limit:
            out.extend(_record(u) for u in page.users)
            page = page.get_next_page()
        return out[:limit]

    def set_claims(self, uid: str, role: str, status: str) -> None:
        from firebase_admin import auth

        auth.set_custom_user_claims(uid, {"role": role, "status": status}, app=self.app)

    def set_disabled(self, uid: str, disabled: bool) -> None:
        from firebase_admin import auth

        auth.update_user(uid, disabled=disabled, app=self.app)

    def revoke(self, uid: str) -> None:
        from firebase_admin import auth

        auth.revoke_refresh_tokens(uid, app=self.app)

    def set_display_name(self, uid: str, name: str) -> None:
        from firebase_admin import auth

        auth.update_user(uid, display_name=name, app=self.app)


class DisabledIdentityProvider:
    """Used when AUTH_MODE=firebase but the Admin SDK is not configured: every call fails closed."""

    def __init__(self, reason: str) -> None:
        self.reason = reason

    def _fail(self, *a, **k):
        raise ProviderUnavailable(self.reason)

    verify_token = get_user = find_by_email = list_users = set_claims = set_disabled = revoke = set_display_name = _fail  # type: ignore[assignment]


class InMemoryIdentityProvider:
    """Deterministic stand-in for tests. Tokens look like 'tok:<uid>:<version>'."""

    def __init__(self) -> None:
        self.users: dict[str, dict[str, Any]] = {}
        self._ver: dict[str, int] = {}
        self.unavailable = False

    def add_user(self, uid: str, email: str, name: str = "", role: str | None = None, status: str | None = None, disabled: bool = False) -> str:
        self.users[uid] = {"uid": uid, "email": email, "display_name": name, "email_verified": False, "disabled": disabled,
                           "claims": {"role": role, "status": status} if role and status else {}, "created_at": datetime.now(timezone.utc).isoformat(),
                           "last_sign_in": None}
        self._ver.setdefault(uid, 0)
        return self.token(uid)

    def token(self, uid: str) -> str:
        return f"tok:{uid}:{self._ver[uid]}"

    def verify_token(self, token: str, check_revoked: bool = True) -> dict[str, Any]:
        if self.unavailable:
            raise ProviderUnavailable("down")
        parts = token.split(":")
        if len(parts) != 3 or parts[0] != "tok" or parts[1] not in self.users:
            raise TokenInvalid("malformed")
        u = self.users[parts[1]]
        if u["disabled"] or parts[2] != str(self._ver[parts[1]]):
            raise TokenInvalid("revoked")
        c = u["claims"]
        return {"uid": u["uid"], "email": u["email"], "name": u["display_name"], "email_verified": False,
                "role": c.get("role", "technician"), "status": c.get("status", "pending"), "provisioned": bool(c)}

    def _rec(self, u: dict[str, Any]) -> dict[str, Any]:
        c = u["claims"]
        return {"uid": u["uid"], "email": u["email"], "display_name": u["display_name"], "email_verified": False, "disabled": u["disabled"],
                "role": c.get("role", "technician"), "status": c.get("status", "pending"), "created_at": u["created_at"], "last_sign_in": None}

    def get_user(self, uid: str) -> dict[str, Any] | None:
        return self._rec(self.users[uid]) if uid in self.users else None

    def find_by_email(self, email: str) -> dict[str, Any] | None:
        return next((self._rec(u) for u in self.users.values() if (u["email"] or "").lower() == email.lower()), None)

    def list_users(self, limit: int = 500) -> list[dict[str, Any]]:
        return [self._rec(u) for u in list(self.users.values())[:limit]]

    def set_claims(self, uid: str, role: str, status: str) -> None:
        self.users[uid]["claims"] = {"role": role, "status": status}

    def set_disabled(self, uid: str, disabled: bool) -> None:
        self.users[uid]["disabled"] = disabled

    def revoke(self, uid: str) -> None:
        self._ver[uid] += 1

    def set_display_name(self, uid: str, name: str) -> None:
        self.users[uid]["display_name"] = name


# --------------------------------------------------------------------------- document store

class NullDocumentStore:
    enabled = False

    def put(self, collection: str, doc_id: str, data: dict[str, Any]) -> None:  # pragma: no cover - trivial
        return None

    def get(self, collection: str, doc_id: str) -> dict[str, Any] | None:  # pragma: no cover - trivial
        return None


class FirestoreDocumentStore:
    enabled = True

    def __init__(self) -> None:
        from firebase_admin import firestore

        self.db = firestore.client(app=get_firebase_app())

    def put(self, collection: str, doc_id: str, data: dict[str, Any]) -> None:
        self.db.collection(collection).document(str(doc_id)).set(data, merge=True)

    def get(self, collection: str, doc_id: str) -> dict[str, Any] | None:
        snap = self.db.collection(collection).document(str(doc_id)).get()
        return snap.to_dict() if snap.exists else None


class InMemoryDocumentStore:
    enabled = True

    def __init__(self) -> None:
        self.data: dict[str, dict[str, dict[str, Any]]] = {}
        self.fail = False

    def put(self, collection: str, doc_id: str, data: dict[str, Any]) -> None:
        if self.fail:
            raise RuntimeError("simulated Firestore outage")
        self.data.setdefault(collection, {}).setdefault(str(doc_id), {}).update(data)

    def get(self, collection: str, doc_id: str) -> dict[str, Any] | None:
        return self.data.get(collection, {}).get(str(doc_id))


# --------------------------------------------------------------------------- factories

@lru_cache
def get_identity_provider() -> IdentityProvider:
    s = get_settings()
    if not s.firebase_auth:
        return DisabledIdentityProvider("AUTH_MODE is not 'firebase'.")
    try:
        return FirebaseIdentityProvider()
    except Exception as e:  # fail closed, but keep the process alive so /api/health explains why
        log.error("Firebase Authentication unavailable: %s", e)
        return DisabledIdentityProvider(str(e))


@lru_cache
def get_document_store() -> DocumentStore:
    s = get_settings()
    if not s.firebase_enabled:
        return NullDocumentStore()
    try:
        return FirestoreDocumentStore()
    except Exception as e:
        log.error("Firestore mirror disabled: %s", e)
        return NullDocumentStore()
