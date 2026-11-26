"""Run diagnostics through the AI provider, persist, and serialize."""
import statistics
from collections import defaultdict
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import dtc as dtc_dict
from app.ai.registry import get_ai_provider
from app.core.auth import AuthUser, can_access
from app.core.errors import AppError
from app.models import Diagnostic, Vehicle
from app.schemas.ai import SENSOR_PARAMS, AIRequest, AIResult, SensorSample, SensorStat, VehicleContext
from app.schemas.diagnostic import (
    DiagnosticCreate,
    DiagnosticListItem,
    DiagnosticOut,
    DtcInfo,
    MonthlyCount,
    ReportBrief,
    StatsOut,
)
from app.services.registry import scoped, to_vehicle_out


def aggregate(samples: list[SensorSample]) -> dict[str, SensorStat]:
    out: dict[str, SensorStat] = {}
    for key, meta in SENSOR_PARAMS.items():
        vals = [getattr(s, key) for s in samples if getattr(s, key) is not None]
        if not vals:
            continue
        out[key] = SensorStat(
            mean=round(statistics.fmean(vals), 3), min=min(vals), max=max(vals),
            std=round(statistics.pstdev(vals), 3) if len(vals) > 1 else 0.0, count=len(vals), unit=meta["unit"])
    return out


def run_diagnostic(db: Session, data: DiagnosticCreate, created_at: datetime | None = None, is_demo: bool = False,
                   user: AuthUser | None = None, trusted_source: bool = False) -> Diagnostic:
    # Only the server itself may label data as coming from a Wokwi ECU / OBD emulator (device ingestion path):
    # a client posting samples directly cannot claim provenance it cannot prove.
    if data.data_source != "simulated" and not (trusted_source and data.data_source in ("wokwi", "obd_emulator")):
        raise AppError(501, "source_not_available",
                       f"Data source '{data.data_source}' cannot be submitted directly: no datasets are integrated, and device data "
                       "(Wokwi, OBD emulator) must come through /api/diagnostics/from-device. Use 'simulated' here.")
    vehicle = db.get(Vehicle, data.vehicle_id)
    if not vehicle or (user is not None and not can_access(user, vehicle.owner_uid)):
        raise AppError(404, "vehicle_not_found", f"Vehicle {data.vehicle_id} does not exist.")

    spec = vehicle.spec
    agg = aggregate(data.samples)
    request = AIRequest(
        vehicle=VehicleContext(brand=spec.brand, model=spec.model, year=vehicle.manufacturing_year, fuel_type=spec.fuel_type,
                               engine_type=spec.engine_type, displacement_cc=spec.displacement_cc, cylinders=spec.cylinders),
        samples=data.samples, aggregates=agg, dtc_codes=data.dtc_codes, data_source=data.data_source)
    result = get_ai_provider().analyze(request)

    flagged = [f for f in result.faults if f.severity in ("warning", "critical")]
    d = Diagnostic(
        vehicle_id=vehicle.id, status="completed", data_source=data.data_source, scenario=data.scenario,
        severity=result.overall_severity, fault_count=len(flagged),
        samples=[s.model_dump() for s in data.samples], sensor_summary={k: v.model_dump() for k, v in agg.items()},
        dtc_codes=data.dtc_codes, ai_result=result.model_dump(mode="json"), is_demo=is_demo,
        # The diagnostic belongs to whoever owns the vehicle (so a technician keeps seeing diagnostics an admin ran on
        # their vehicle); owner_name records who actually performed it.
        owner_uid=vehicle.owner_uid or (user.owner_id if user else None), owner_name=user.display[:120] if user else None)
    if created_at:
        d.created_at = created_at
    db.add(d)
    db.commit()
    db.refresh(d)
    return d


def to_diagnostic_out(d: Diagnostic) -> DiagnosticOut:
    dtcs = []
    for code in d.dtc_codes:
        info = dtc_dict.lookup(code)
        dtcs.append(DtcInfo(code=code, known=info is not None, description=info["description"] if info else None))
    return DiagnosticOut(
        id=d.id, vehicle=to_vehicle_out(d.vehicle), status=d.status, data_source=d.data_source, scenario=d.scenario,
        severity=d.severity, fault_count=d.fault_count, sample_count=len(d.samples),
        samples=[SensorSample(**s) for s in d.samples], sensor_summary={k: SensorStat(**v) for k, v in d.sensor_summary.items()},
        dtc_codes=dtcs, ai_result=AIResult(**d.ai_result),
        report=ReportBrief(id=d.report.id, reference=d.report.reference, created_at=d.report.created_at) if d.report else None,
        is_demo=d.is_demo, created_at=d.created_at)


def to_list_item(d: Diagnostic) -> DiagnosticListItem:
    v = d.vehicle
    return DiagnosticListItem(
        id=d.id, created_at=d.created_at, vehicle_id=v.id, brand=v.spec.brand, model=v.spec.model, year=v.manufacturing_year,
        matricule=v.matricule, status=d.status, severity=d.severity, fault_count=d.fault_count, data_source=d.data_source,
        is_demo=d.is_demo, report_id=d.report.id if d.report else None, report_reference=d.report.reference if d.report else None)


def list_diagnostics(db: Session, vehicle_id: int | None, severity: str | None, limit: int, offset: int, user: AuthUser | None = None):
    stmt = scoped(select(Diagnostic), Diagnostic.owner_uid, user)
    if vehicle_id:
        stmt = stmt.where(Diagnostic.vehicle_id == vehicle_id)
    if severity:
        stmt = stmt.where(Diagnostic.severity == severity)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Diagnostic.created_at.desc(), Diagnostic.id.desc()).limit(limit).offset(offset)).unique().all()
    return rows, total


def compute_stats(db: Session, user: AuthUser | None = None) -> StatsOut:
    from app.models import Customer

    total_vehicles = db.scalar(scoped(select(func.count(Vehicle.id)), Vehicle.owner_uid, user)) or 0
    total_sessions = db.scalar(scoped(select(func.count(Diagnostic.id)), Diagnostic.owner_uid, user)) or 0
    faults = db.scalar(scoped(select(func.coalesce(func.sum(Diagnostic.fault_count), 0)), Diagnostic.owner_uid, user)) or 0
    critical = db.scalar(scoped(select(func.count(Diagnostic.id)), Diagnostic.owner_uid, user).where(Diagnostic.severity == "critical")) or 0
    breakdown = {"none": 0, "info": 0, "warning": 0, "critical": 0}
    for sev, n in db.execute(scoped(select(Diagnostic.severity, func.count()), Diagnostic.owner_uid, user).group_by(Diagnostic.severity)):
        breakdown[sev] = n

    # last 6 calendar months, computed in Python for DB portability
    now = datetime.now(timezone.utc)
    months: list[str] = []
    y, m = now.year, now.month
    for _ in range(6):
        months.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    months.reverse()
    sessions: dict[str, int] = defaultdict(int)
    flt: dict[str, int] = defaultdict(int)
    for created, fc in db.execute(scoped(select(Diagnostic.created_at, Diagnostic.fault_count), Diagnostic.owner_uid, user)):
        key = f"{created.year:04d}-{created.month:02d}"
        sessions[key] += 1
        flt[key] += fc
    monthly = [MonthlyCount(month=k, sessions=sessions[k], faults=flt[k]) for k in months]

    recent_rows, _ = list_diagnostics(db, None, None, 6, 0, user)
    latest = to_diagnostic_out(recent_rows[0]) if recent_rows else None
    has_demo = bool(
        db.scalar(scoped(select(func.count(Diagnostic.id)), Diagnostic.owner_uid, user).where(Diagnostic.is_demo.is_(True)))
        or db.scalar(scoped(select(func.count(Customer.id)), Customer.owner_uid, user).where(Customer.is_demo.is_(True))))
    return StatsOut(
        total_vehicles=total_vehicles, total_sessions=total_sessions, detected_faults=int(faults), critical_alerts=critical,
        severity_breakdown=breakdown, monthly=monthly, recent=[to_list_item(d) for d in recent_rows], latest=latest,
        has_demo_data=has_demo, ai_mode="DEMO" if get_ai_provider().name.startswith("mock") else "MODEL")
