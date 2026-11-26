"""Audit trail (SQL system of record + Firestore mirror). Stores ids and action names only - never personal data."""
from sqlalchemy.orm import Session

from app.core.auth import AuthUser
from app.models import ActivityLog
from app.services.mirror import Mirror


def record(db: Session, mirror: Mirror | None, user: AuthUser, action: str, entity_type: str = "", entity_id: object = "") -> ActivityLog:
    row = ActivityLog(uid=user.uid, actor_name=user.display[:120], action=action, entity_type=entity_type, entity_id=str(entity_id))
    db.add(row)
    db.commit()
    if mirror:
        mirror.activity(row)
    return row
