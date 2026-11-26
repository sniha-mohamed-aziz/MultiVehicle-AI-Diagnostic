"""Adapter-level tests that need no credentials: SDK error mapping and the startup column migration."""
import pytest
from firebase_admin import auth, exceptions
from sqlalchemy import create_engine, inspect, text

from app.database import session as db_session
from app.services.firebase import FirebaseIdentityProvider, ProviderUnavailable, TokenInvalid


def _provider():
    p = object.__new__(FirebaseIdentityProvider)  # bypass app initialisation: no credentials needed
    p.app = None
    return p


@pytest.mark.parametrize("exc", [
    auth.ExpiredIdTokenError("x", cause=None), auth.RevokedIdTokenError("x"), auth.InvalidIdTokenError("x"), auth.UserDisabledError("x"), ValueError("bad")])
def test_invalid_tokens_map_to_token_invalid(monkeypatch, exc):
    monkeypatch.setattr(auth, "verify_id_token", lambda *a, **k: (_ for _ in ()).throw(exc))
    with pytest.raises(TokenInvalid):
        _provider().verify_token("t")


def test_network_problems_map_to_unavailable(monkeypatch):
    monkeypatch.setattr(auth, "verify_id_token", lambda *a, **k: (_ for _ in ()).throw(auth.CertificateFetchError("x", cause=None)))
    with pytest.raises(ProviderUnavailable):
        _provider().verify_token("t")
    monkeypatch.setattr(auth, "verify_id_token", lambda *a, **k: (_ for _ in ()).throw(exceptions.UnavailableError("x")))
    with pytest.raises(ProviderUnavailable):
        _provider().verify_token("t")


def test_claims_are_normalised(monkeypatch):
    monkeypatch.setattr(auth, "verify_id_token", lambda *a, **k: {"uid": "u", "email": "a@b.c", "role": "root", "status": "active"})
    c = _provider().verify_token("t")
    assert c["role"] == "technician" and c["provisioned"] is False  # unknown role never grants anything
    monkeypatch.setattr(auth, "verify_id_token", lambda *a, **k: {"uid": "u", "role": "admin", "status": "active"})
    assert _provider().verify_token("t")["provisioned"] is True


def test_missing_credentials_file_fails_closed(monkeypatch, tmp_path):
    from app.core.config import get_settings
    from app.services import firebase as fbm

    s = get_settings()
    monkeypatch.setattr(s, "firebase_enabled", True)
    monkeypatch.setattr(s, "firebase_project_id", "demo-project")
    monkeypatch.setattr(s, "firebase_credentials_path", str(tmp_path / "missing.json"))
    monkeypatch.setattr(s, "auth_mode", "firebase")
    fbm.get_firebase_app.cache_clear(); fbm.get_identity_provider.cache_clear(); fbm.get_document_store.cache_clear()
    try:
        assert isinstance(fbm.get_identity_provider(), fbm.DisabledIdentityProvider)
        assert isinstance(fbm.get_document_store(), fbm.NullDocumentStore)
        with pytest.raises(ProviderUnavailable):
            fbm.get_identity_provider().verify_token("t")
    finally:
        fbm.get_firebase_app.cache_clear(); fbm.get_identity_provider.cache_clear(); fbm.get_document_store.cache_clear()


def test_startup_adds_owner_columns_to_an_old_database(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with eng.begin() as c:  # schema of the release before Firebase
        c.execute(text("CREATE TABLE customers (id INTEGER PRIMARY KEY, full_name VARCHAR(120), cin_encrypted VARCHAR(300), cin_last4 VARCHAR(4), is_demo BOOLEAN, created_at DATETIME)"))
        c.execute(text("INSERT INTO customers (full_name, cin_encrypted, cin_last4, is_demo) VALUES ('Old', 'enc', '1234', 0)"))
    db_session.init_db(eng)
    db_session.init_db(eng)  # idempotent
    cols = {c["name"] for c in inspect(eng).get_columns("customers")}
    assert "owner_uid" in cols
    with eng.connect() as c:
        assert c.execute(text("SELECT owner_uid FROM customers")).scalar() is None  # legacy row preserved, unowned
