"""Report generation, storage and public verification."""
import hashlib
import logging
import secrets
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthUser, can_access
from app.core.config import get_settings
from app.core.errors import AppError
from app.models import Diagnostic, Report
from app.reports.pdf import build_report_pdf
from app.schemas.report import ReportOut, VerifyOut
from app.services.diagnostics import to_diagnostic_out

log = logging.getLogger("app.reports")
_ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ23456789"


def _new_code() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(16))


def normalize_code(raw: str) -> str:
    return "".join(ch for ch in raw.upper() if ch.isalnum())


def verification_url(code: str) -> str:
    return f"{get_settings().public_base_url.rstrip('/')}/verify/{code}"


def to_report_out(r: Report) -> ReportOut:
    return ReportOut(id=r.id, reference=r.reference, diagnostic_id=r.diagnostic_id, verification_code=r.verification_code,
                     verification_url=verification_url(r.verification_code), pdf_sha256=r.pdf_sha256, created_at=r.created_at)


def generate_report(db: Session, diagnostic_id: int, user: AuthUser | None = None) -> tuple[Report, bool]:
    diag = db.get(Diagnostic, diagnostic_id)
    if not diag or (user is not None and not can_access(user, diag.owner_uid)):
        raise AppError(404, "diagnostic_not_found", f"Diagnostic {diagnostic_id} does not exist.")
    if diag.report:
        return diag.report, False

    code = _new_code()
    report = Report(diagnostic_id=diag.id, reference="PENDING", verification_code=code, pdf_path="", pdf_sha256="",
                    issued_by_uid=user.owner_id if user else None, issued_by_name=user.display[:120] if user else None)
    db.add(report)
    db.flush()
    report.reference = f"RPT-{report.created_at.year if report.created_at else 2026}-{report.id:06d}"
    db.flush()
    db.refresh(diag)

    settings = get_settings()
    pdf = build_report_pdf(to_diagnostic_out(diag), report.reference, code, verification_url(code), settings.app_name, report.created_at, report.issued_by_name)
    out_dir = Path(settings.reports_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{report.reference}.pdf"
    path.write_bytes(pdf)
    report.pdf_path = str(path)
    report.pdf_sha256 = hashlib.sha256(pdf).hexdigest()
    db.commit()
    db.refresh(report)
    log.info("Report %s generated for diagnostic %s", report.reference, diag.id)
    return report, True


def get_report(db: Session, report_id: int, user: AuthUser | None = None) -> Report:
    r = db.get(Report, report_id)
    if not r or (user is not None and not can_access(user, r.diagnostic.owner_uid)):
        raise AppError(404, "report_not_found", f"Report {report_id} does not exist.")
    return r


def read_pdf(report: Report) -> bytes:
    p = Path(report.pdf_path)
    if not p.is_file():
        raise AppError(410, "pdf_missing", "The PDF file for this report is no longer available.")
    return p.read_bytes()


def verify(db: Session, raw_code: str) -> VerifyOut:
    code = normalize_code(raw_code)
    r = db.scalar(select(Report).where(Report.verification_code == code))
    if not r:
        raise AppError(404, "report_not_found", "No report matches this verification code.")
    d = r.diagnostic
    p = Path(r.pdf_path)
    if not p.is_file():
        integrity = "file_missing"
    else:
        integrity = "match" if hashlib.sha256(p.read_bytes()).hexdigest() == r.pdf_sha256 else "mismatch"
    return VerifyOut(
        valid=integrity == "match", reference=r.reference, issued_at=r.created_at, vehicle_brand=d.vehicle.spec.brand,
        vehicle_model=d.vehicle.spec.model, vehicle_year=d.vehicle.manufacturing_year, severity=d.severity,
        analysis_mode=d.ai_result.get("mode", "DEMO"), data_source=d.data_source, integrity=integrity)  # type: ignore[arg-type]
