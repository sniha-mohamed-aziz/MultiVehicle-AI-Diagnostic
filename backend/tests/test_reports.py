import pytest
import io
import re

from tests.conftest import OP, VIEW, make_vehicle, samples_for


def _diag(client, cin="12345678"):
    v = make_vehicle(client, "BMW", "3 Series", "Diesel", 2021, cin=cin)
    r = client.post("/api/diagnostics/", headers=OP, json={"vehicle_id": v["id"], "data_source": "simulated", "scenario": "overheating",
                                                           "samples": samples_for("overheating", "Diesel"), "dtc_codes": ["P0217"]})
    assert r.status_code == 201, r.text
    return r.json()


def _pdf_text(data: bytes) -> str:
    import zlib

    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        raw = m.group(1)
        try:
            raw = zlib.decompress(raw)
        except Exception:
            try:
                import base64

                raw = zlib.decompress(base64.a85decode(raw.strip(), adobe=True))
            except Exception:
                continue
        out.append(raw.decode("latin-1", "replace"))
    return "\n".join(out)


def test_generate_is_idempotent_and_download_works(client):
    d = _diag(client)
    r1 = client.post(f"/api/reports/generate/{d['id']}", headers=OP)
    assert r1.status_code == 201
    rep = r1.json()
    assert re.fullmatch(r"RPT-\d{4}-\d{6}", rep["reference"]) and len(rep["verification_code"]) == 16
    assert rep["verification_url"].endswith(f"/verify/{rep['verification_code']}")

    r2 = client.post(f"/api/reports/generate/{d['id']}", headers=OP)
    assert r2.status_code == 200 and r2.json()["id"] == rep["id"]

    assert client.get(f"/api/reports/{rep['id']}", headers=VIEW).json()["reference"] == rep["reference"]
    pdf = client.get(f"/api/reports/{rep['id']}/pdf", headers=VIEW)
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
    assert client.get(f"/api/diagnostics/{d['id']}", headers=VIEW).json()["report"]["reference"] == rep["reference"]


def test_pdf_is_french_masked_and_labelled_demo(client):
    d = _diag(client, cin="99887766")
    rep = client.post(f"/api/reports/generate/{d['id']}", headers=OP).json()
    raw = client.get(f"/api/reports/{rep['id']}/pdf", headers=VIEW).content
    assert b"99887766" not in raw
    from pypdf import PdfReader  # type: ignore

    text = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(raw)).pages)
    assert "Rapport de diagnostic moteur" in text and "ANALYSE" in text and "SIMUL" in text
    assert "****7766" in text and "99887766" not in text
    assert "123 TUN 4567" in text and "CG-2021-789456" in text
    assert "P0217" in text and rep["reference"] in text and "Confiance du mod" in text


def test_qr_png(client):
    d = _diag(client)
    rep = client.post(f"/api/reports/generate/{d['id']}", headers=OP).json()
    r = client.get(f"/api/reports/{rep['id']}/qr", headers=VIEW)
    assert r.status_code == 200 and r.content.startswith(b"\x89PNG")


def test_public_verification_exposes_no_personal_data(client):
    d = _diag(client, cin="55443322")
    rep = client.post(f"/api/reports/generate/{d['id']}", headers=OP).json()
    code = rep["verification_code"]
    grouped = "-".join(code[i:i + 4] for i in range(0, 16, 4)).lower()
    for variant in (code, grouped):
        r = client.get(f"/api/reports/verify/{variant}")  # no API key: public
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["valid"] is True and body["integrity"] == "match" and body["analysis_mode"] == "DEMO"
        assert body["vehicle_brand"] == "BMW" and body["reference"] == rep["reference"]
        blob = r.text
        for secret in ("55443322", "5544", "Test Owner", "123 TUN 4567", "CG-2021-789456"):
            assert secret not in blob
        assert set(body) == {"valid", "reference", "issued_at", "vehicle_brand", "vehicle_model", "vehicle_year", "severity",
                             "analysis_mode", "data_source", "integrity"}


def test_verification_detects_tampering_and_unknown_codes(client):
    d = _diag(client)
    rep = client.post(f"/api/reports/generate/{d['id']}", headers=OP).json()
    assert client.get("/api/reports/verify/AAAAAAAAAAAAAAAA").status_code == 404

    from app.database import session as db_session
    from app.models import Report

    with db_session.SessionLocal() as db:
        path = db.get(Report, rep["id"]).pdf_path
    with open(path, "ab") as fh:
        fh.write(b"tampered")
    r = client.get(f"/api/reports/verify/{rep['verification_code']}").json()
    assert r["valid"] is False and r["integrity"] == "mismatch"


def test_report_requires_operator_and_existing_diagnostic(client):
    assert client.post("/api/reports/generate/1").status_code == 401
    assert client.post("/api/reports/generate/1", headers=VIEW).status_code == 403
    assert client.post("/api/reports/generate/999", headers=OP).status_code == 404


def test_log_redaction_filter_masks_cin_like_numbers():
    import logging

    from app.core.logging import RedactSensitiveFilter

    rec = logging.LogRecord("t", logging.INFO, "", 0, "customer cin=12345678 ok", (), None)
    RedactSensitiveFilter().filter(rec)
    assert "12345678" not in rec.getMessage() and "[REDACTED]" in rec.getMessage()


def test_pdf_states_simulation_trained_model_when_ml_provider_is_active(client, monkeypatch):
    pytest.importorskip("sklearn")
    from app.ai import registry
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "ai_provider", "ml")
    registry._ml.cache_clear()
    try:
        d = _diag(client)
        assert d["ai_result"]["mode"] == "MODEL"
        rep = client.post(f"/api/reports/generate/{d['id']}", headers=OP).json()
        raw = client.get(f"/api/reports/{rep['id']}/pdf", headers=VIEW).content
        try:
            from pypdf import PdfReader  # type: ignore
            import io
            text = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(raw)).pages)
        except Exception:
            text = _pdf_text(raw)
        assert "ENTRA" in text and "SIMULATION" in text.upper()
        assert "aucun modèle entraîné" not in text and "ANALYSE DÉMO" not in text
    finally:
        registry._ml.cache_clear()
