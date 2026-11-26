from fastapi import APIRouter, Response

from app.api.dependencies import DB, CurrentUser, MirrorDep, Writer
from app.reports.qr import qr_png
from app.schemas.report import ReportOut, VerifyOut
from app.services import audit
from app.services import reports as svc

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post("/generate/{diagnostic_id}", response_model=ReportOut,
             summary="Generate the French PDF report (idempotent: returns the existing one)")
def generate(diagnostic_id: int, db: DB, response: Response, user: Writer, mirror: MirrorDep):
    report, created = svc.generate_report(db, diagnostic_id, user)
    if created:
        audit.record(db, mirror, user, "report.generate", "report", report.id)
        mirror.report(report, report.diagnostic.owner_uid)
        mirror.diagnostic(report.diagnostic)
    response.status_code = 201 if created else 200
    return svc.to_report_out(report)


# Public endpoint: declared before /{report_id} so "verify" is never parsed as an id. Returns NO personal data.
@router.get("/verify/{verification_code}", response_model=VerifyOut, summary="Public verification (no personal data, no auth)")
def verify(verification_code: str, db: DB):
    return svc.verify(db, verification_code)


@router.get("/{report_id}", response_model=ReportOut, summary="Report metadata (owner or admin)")
def get_report(report_id: int, db: DB, user: CurrentUser):
    return svc.to_report_out(svc.get_report(db, report_id, user))


@router.get("/{report_id}/pdf", summary="Download the PDF (owner or admin)", response_class=Response,
            responses={200: {"content": {"application/pdf": {}}}})
def get_pdf(report_id: int, db: DB, user: CurrentUser, mirror: MirrorDep):
    r = svc.get_report(db, report_id, user)
    audit.record(db, mirror, user, "report.download", "report", r.id)
    return Response(svc.read_pdf(r), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{r.reference}.pdf"', "Cache-Control": "private, no-store"})


@router.get("/{report_id}/qr", summary="QR code PNG for the verification URL (owner or admin)", response_class=Response,
            responses={200: {"content": {"image/png": {}}}})
def get_qr(report_id: int, db: DB, user: CurrentUser):
    r = svc.get_report(db, report_id, user)
    return Response(qr_png(svc.verification_url(r.verification_code)), media_type="image/png", headers={"Cache-Control": "private, no-store"})
