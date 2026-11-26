from fastapi import APIRouter
from sqlalchemy import text

from app.ai.registry import get_ai_provider
from app.api.dependencies import DB
from app.core.config import get_settings
from app.services.firebase import DisabledIdentityProvider, get_document_store, get_identity_provider

router = APIRouter(tags=["health"])


@router.get("/health", summary="Service health (public)")
def health(db: DB):
    s = get_settings()
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    provider = get_ai_provider()
    return {
        "status": "ok" if db_ok else "degraded",
        "app": s.app_name,
        "environment": s.environment,
        "database": "ok" if db_ok else "unreachable",
        "ai_provider": provider.name,
        "ai_mode": "DEMO" if provider.name.startswith("mock") else "MODEL",
        "auth_mode": s.auth_mode,
        "firebase": _firebase_state(s),
        "data_sources": {"simulated": True, "dataset": False, "wokwi": bool(s.device_token_map), "obd_emulator": bool(s.device_token_map)},
    }


def _firebase_state(s) -> str:
    """Honest status: 'configured' means credentials were loaded, NOT that a round-trip to Firebase succeeded."""
    if not s.firebase_enabled:
        return "not configured"
    if s.firebase_auth and isinstance(get_identity_provider(), DisabledIdentityProvider):
        return "misconfigured (see server log)"
    return "configured" if get_document_store().enabled or s.firebase_auth else "misconfigured (see server log)"
