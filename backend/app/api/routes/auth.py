"""Session bootstrap and self-service profile.

Accounts are created client-side with Firebase Authentication; this API never sees passwords.
A new account is provisioned as technician/pending and stays unusable until an administrator approves it.
"""
from fastapi import APIRouter, Depends

from app.api.dependencies import DB, MirrorDep
from app.core.auth import AnyUser, token_cache
from app.core.errors import AppError
from app.schemas.auth import MeOut, ProfileUpdate, SessionIn
from app.services import audit
from app.services.firebase import IdentityProvider, ProviderUnavailable, get_identity_provider

router = APIRouter(prefix="/auth", tags=["auth"])


def _out(user, name: str | None = None, role: str | None = None, status: str | None = None) -> MeOut:
    return MeOut(uid=user.uid, email=user.email, display_name=user.name if name is None else name, role=role or user.role,
                 status=status or user.status, auth_mode=user.mode)


@router.post("/session", response_model=MeOut, summary="Bootstrap the signed-in account (idempotent)")
def session(user: AnyUser, db: DB, mirror: MirrorDep, body: SessionIn | None = None, idp: IdentityProvider = Depends(get_identity_provider)):
    """Role and status are NEVER read from the request: an account without claims is provisioned as technician/pending
    (claims can only be written by this backend), and everything else is returned as stored."""
    if user.mode != "firebase":
        return _out(user)
    role, status, name = user.role, user.status, user.name
    try:
        if not user.provisioned:
            role, status = "technician", "pending"
            idp.set_claims(user.uid, role, status)
            token_cache.clear()
            audit.record(db, mirror, user, "user.register", "user", user.uid)
        if body and body.display_name and not name:
            idp.set_display_name(user.uid, body.display_name)
            name = body.display_name
    except ProviderUnavailable:
        raise AppError(503, "auth_unavailable", "Authentication service is temporarily unavailable.") from None
    mirror.user(user.uid, {"email": user.email, "display_name": name, "role": role, "status": status})
    return _out(user, name, role, status)


@router.get("/me", response_model=MeOut, summary="Current account (works while pending, to show the waiting screen)")
def me(user: AnyUser):
    return _out(user)


@router.patch("/me", response_model=MeOut, summary="Update own display name")
def update_me(body: ProfileUpdate, user: AnyUser, db: DB, mirror: MirrorDep, idp: IdentityProvider = Depends(get_identity_provider)):
    if user.mode != "firebase":
        raise AppError(400, "not_supported", "Profiles are only available with Firebase authentication.")
    if user.status == "disabled":
        raise AppError(403, "account_disabled", "Your account is disabled.")
    try:
        idp.set_display_name(user.uid, body.display_name)
    except ProviderUnavailable:
        raise AppError(503, "auth_unavailable", "Authentication service is temporarily unavailable.") from None
    token_cache.clear()
    audit.record(db, mirror, user, "profile.update", "user", user.uid)
    mirror.user(user.uid, {"email": user.email, "display_name": body.display_name, "role": user.role, "status": user.status})
    return _out(user, body.display_name)
