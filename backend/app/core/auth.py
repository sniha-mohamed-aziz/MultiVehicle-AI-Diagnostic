"""Authentication and authorisation.

Two modes (settings.auth_mode):
  * ``apikey``   - legacy static X-API-Key (operator/viewer). Development and demo only.
  * ``firebase`` - Firebase Authentication ID token in ``Authorization: Bearer <token>``.

Roles (Firebase mode): ``admin`` sees and manages everything, ``technician`` only sees records
they own. Role and account status live in Firebase *custom claims*, which only this backend can
set (Admin SDK) - a client can never promote itself. New accounts start ``pending`` until an
administrator approves them.
"""
from __future__ import annotations

import hashlib
import hmac
import threading
import time
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.errors import AppError
from app.services.firebase import IdentityProvider, ProviderUnavailable, TokenInvalid, get_identity_provider

_bearer = HTTPBearer(auto_error=False, description="Firebase ID token")


@dataclass(frozen=True)
class AuthUser:
    uid: str
    role: str  # admin | technician | operator | viewer
    status: str = "active"  # active | pending | disabled
    email: str | None = None
    name: str = ""
    mode: str = "firebase"
    provisioned: bool = True  # False => token has no role/status claims yet (brand-new account)

    @property
    def is_admin(self) -> bool:
        return self.mode == "firebase" and self.role == "admin"

    @property
    def can_write(self) -> bool:
        return self.role in ("admin", "technician", "operator")

    @property
    def sees_all(self) -> bool:
        """apikey roles keep their historical global view; in Firebase mode only admins do."""
        return self.mode == "apikey" or self.role == "admin"

    @property
    def owner_id(self) -> str | None:
        """Value stored in ``owner_uid`` for records this user creates (None in apikey mode)."""
        return self.uid if self.mode == "firebase" else None

    @property
    def display(self) -> str:
        return self.name or self.email or self.uid


def can_access(user: AuthUser, owner_uid: str | None) -> bool:
    """Admins (and apikey roles) see everything; technicians only their own records.
    Legacy rows without an owner are therefore visible to admins only."""
    return user.sees_all or (owner_uid is not None and owner_uid == user.uid)


# --------------------------------------------------------------------------- token cache

class _TokenCache:
    """Short TTL cache so check_revoked (a network round-trip) does not run on every request."""

    def __init__(self) -> None:
        self._d: dict[str, tuple[float, dict[str, Any]]] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _k(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def get(self, token: str) -> dict[str, Any] | None:
        with self._lock:
            hit = self._d.get(self._k(token))
            if hit and hit[0] > time.monotonic():
                return hit[1]
            return None

    def put(self, token: str, claims: dict[str, Any], ttl: float) -> None:
        if ttl <= 0:
            return
        with self._lock:
            if len(self._d) > 2000:
                now = time.monotonic()
                self._d = {k: v for k, v in self._d.items() if v[0] > now}
            self._d[self._k(token)] = (time.monotonic() + ttl, claims)

    def clear(self) -> None:
        with self._lock:
            self._d.clear()


token_cache = _TokenCache()


def _unauthorized(message: str = "Authentication required.") -> AppError:
    return AppError(401, "unauthorized", message)


# --------------------------------------------------------------------------- authentication

def _apikey_user(x_api_key: str | None) -> AuthUser:
    if not x_api_key:
        raise _unauthorized("Missing API key (X-API-Key header).")
    for key, role in get_settings().api_key_map.items():
        if hmac.compare_digest(key, x_api_key):
            return AuthUser(uid=f"apikey:{role}", role=role, mode="apikey", name=role)
    raise _unauthorized("Invalid API key.")


def _firebase_user(creds: HTTPAuthorizationCredentials | None, idp: IdentityProvider) -> AuthUser:
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        raise _unauthorized("Missing bearer token (Authorization: Bearer <Firebase ID token>).")
    s = get_settings()
    claims = token_cache.get(creds.credentials)
    if claims is None:
        try:
            claims = idp.verify_token(creds.credentials, check_revoked=s.firebase_check_revoked)
        except TokenInvalid:
            # Never reveal why (expired / revoked / disabled / forged).
            raise _unauthorized("Invalid or expired session. Please sign in again.") from None
        except ProviderUnavailable:
            raise AppError(503, "auth_unavailable", "Authentication service is temporarily unavailable.") from None
        token_cache.put(creds.credentials, claims, s.firebase_token_cache_seconds)
    return AuthUser(uid=claims["uid"], role=claims["role"], status=claims["status"], email=claims.get("email"),
                    name=claims.get("name", ""), mode="firebase", provisioned=bool(claims.get("provisioned", True)))


def authenticate(
    x_api_key: Annotated[str | None, Header()] = None,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    idp: IdentityProvider = Depends(get_identity_provider),
) -> AuthUser:
    """Resolve the caller, whatever its account status (used by /auth/* so pending users can bootstrap)."""
    if get_settings().firebase_auth:
        return _firebase_user(creds, idp)
    return _apikey_user(x_api_key)


def require_user(user: AuthUser = Depends(authenticate)) -> AuthUser:
    if user.status == "pending":
        raise AppError(403, "account_pending", "Your account is awaiting administrator approval.")
    if user.status != "active":
        raise AppError(403, "account_disabled", "Your account is disabled.")
    return user


def require_writer(user: AuthUser = Depends(require_user)) -> AuthUser:
    if not user.can_write:
        raise AppError(403, "forbidden", "This action requires the operator role.")
    return user


def require_admin(user: AuthUser = Depends(require_user)) -> AuthUser:
    if not user.is_admin:
        raise AppError(403, "forbidden", "This action requires the administrator role.")
    return user


CurrentUser = Annotated[AuthUser, Depends(require_user)]
Writer = Annotated[AuthUser, Depends(require_writer)]
AdminUser = Annotated[AuthUser, Depends(require_admin)]
AnyUser = Annotated[AuthUser, Depends(authenticate)]
