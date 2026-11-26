"""Administrator-only user management and audit trail."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api.dependencies import DB, AdminUser, MirrorDep
from app.core.auth import token_cache
from app.core.errors import AppError
from app.models import ActivityLog
from app.schemas.auth import ActivityOut, UserOut, UserPatch
from app.services import audit
from app.services.firebase import IdentityProvider, ProviderUnavailable, get_identity_provider

router = APIRouter(prefix="/admin", tags=["admin"])


def _unavailable() -> AppError:
    return AppError(503, "auth_unavailable", "Authentication service is temporarily unavailable.")


@router.get("/users", response_model=list[UserOut], summary="All accounts (admin)")
def list_users(_: AdminUser, idp: IdentityProvider = Depends(get_identity_provider)):
    try:
        users = idp.list_users()
    except ProviderUnavailable:
        raise _unavailable() from None
    order = {"pending": 0, "active": 1, "disabled": 2}
    return sorted((UserOut(**{k: u.get(k) for k in UserOut.model_fields if k in u}) for u in users),
                  key=lambda u: (order.get(u.status, 3), (u.email or "").lower()))


@router.patch("/users/{uid}", response_model=UserOut, summary="Approve, disable, or change the role of an account (admin)")
def patch_user(uid: str, body: UserPatch, admin: AdminUser, db: DB, mirror: MirrorDep, idp: IdentityProvider = Depends(get_identity_provider)):
    if body.role is None and body.status is None:
        raise AppError(422, "validation_error", "Provide a role and/or a status.")
    if uid == admin.uid:
        # Prevents an admin locking themselves out / the system ending up without an administrator.
        raise AppError(409, "self_change_forbidden", "You cannot change your own role or status.")
    try:
        rec = idp.get_user(uid)
        if rec is None:
            raise AppError(404, "user_not_found", "No such account.")
        role, status = body.role or rec["role"], body.status or rec["status"]
        idp.set_claims(uid, role, status)
        idp.set_disabled(uid, status == "disabled")
        if status != rec["status"] or role != rec["role"]:
            idp.revoke(uid)  # forces a fresh token carrying the new claims
        token_cache.clear()
        rec = idp.get_user(uid) or rec
    except ProviderUnavailable:
        raise _unavailable() from None
    audit.record(db, mirror, admin, f"user.update:{role}/{status}", "user", uid)
    mirror.user(uid, rec)
    return UserOut(**{k: rec.get(k) for k in UserOut.model_fields if k in rec})


@router.get("/activity", response_model=list[ActivityOut], summary="Recent activity (admin)")
def activity(_: AdminUser, db: DB, limit: int = Query(default=50, ge=1, le=200)):
    return list(db.scalars(select(ActivityLog).order_by(ActivityLog.id.desc()).limit(limit)))
