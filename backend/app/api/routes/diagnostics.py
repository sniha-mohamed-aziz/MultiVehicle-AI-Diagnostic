from fastapi import APIRouter, status

from app.api.dependencies import DB, CurrentUser, Limit, Offset, MirrorDep, Writer
from app.models import Diagnostic
from app.schemas.common import Page
from app.schemas.diagnostic import DiagnosticCreate, DiagnosticListItem, DiagnosticOut, StatsOut
from app.services import audit, registry
from app.services import diagnostics as svc

router = APIRouter(prefix="/diagnostics", tags=["diagnostics"])


@router.post("/", response_model=DiagnosticOut, status_code=status.HTTP_201_CREATED,
             summary="Run a diagnostic on submitted samples (DEMO rule-based provider)")
def create_diagnostic(payload: DiagnosticCreate, db: DB, user: Writer, mirror: MirrorDep):
    d = svc.run_diagnostic(db, payload, user=user)
    audit.record(db, mirror, user, "diagnostic.create", "diagnostic", d.id)
    mirror.diagnostic(d)
    return svc.to_diagnostic_out(d)


@router.get("/stats", response_model=StatsOut, summary="Dashboard aggregates (own records; admins see all)")
def stats(db: DB, user: CurrentUser):
    return svc.compute_stats(db, user)


@router.get("/", response_model=Page[DiagnosticListItem], summary="Diagnostic history (own records; admins see all)")
def list_diagnostics(db: DB, user: CurrentUser, vehicle_id: int | None = None, severity: str | None = None, limit: Limit = 20, offset: Offset = 0):
    rows, total = svc.list_diagnostics(db, vehicle_id, severity, limit, offset, user)
    return Page(items=[svc.to_list_item(d) for d in rows], total=total, limit=limit, offset=offset)


@router.get("/{diagnostic_id}", response_model=DiagnosticOut, summary="One diagnostic with full AI result")
def get_diagnostic(diagnostic_id: int, db: DB, user: CurrentUser):
    return svc.to_diagnostic_out(registry.get_accessible(db, Diagnostic, diagnostic_id, user, "diagnostic_not_found", "Diagnostic"))
