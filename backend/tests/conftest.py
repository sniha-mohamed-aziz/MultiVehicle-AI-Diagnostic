import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SEED_DEMO_DATA"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.database import session as db_session  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.catalog import seed_catalog  # noqa: E402

OP = {"X-API-Key": "dev-operator-key"}
VIEW = {"X-API-Key": "dev-viewer-key"}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    engine = db_session.make_engine("sqlite://")
    db_session.Base.metadata.drop_all(engine)
    db_session.init_db(engine)
    monkeypatch.setattr(db_session, "engine", engine)
    monkeypatch.setattr(db_session, "SessionLocal", db_session.sessionmaker(bind=engine, autoflush=False, expire_on_commit=False))
    monkeypatch.setattr(get_settings(), "reports_dir", str(tmp_path / "reports"))
    with db_session.SessionLocal() as db:
        seed_catalog(db)

    app = create_app()

    def _db():
        s = db_session.SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[db_session.get_db] = _db
    # TestClient without context manager: lifespan (and its own seeding) is skipped on purpose.
    return TestClient(app)


def make_vehicle(client, brand="BMW", model="3 Series", fuel="Diesel", year=2021, cin="12345678"):
    c = client.post("/api/customers/", json={"full_name": "Test Owner", "cin": cin}, headers=OP)
    assert c.status_code == 201, c.text
    specs = client.get("/api/vehicles/catalog", params={"brand": brand, "model": model, "year": year, "fuel_type": fuel}).json()
    assert specs, "catalog lookup returned nothing"
    v = client.post("/api/vehicles/", headers=OP, json={
        "customer_id": c.json()["id"], "spec_id": specs[0]["id"], "manufacturing_year": year,
        "matricule": "123 TUN 4567", "registration_card_number": "CG-2021-789456"})
    assert v.status_code == 201, v.text
    return v.json()


def samples_for(scenario, fuel="Diesel", n=12):
    from app.services.simulation import generate_sample

    return [generate_sample(scenario, i, fuel) for i in range(n)]


# --------------------------------------------------------------------------- Firebase-mode fixtures

class FB:
    """Firebase-mode test harness: in-memory identity provider + Firestore mirror (no network, no credentials)."""

    def __init__(self, client, idp, store):
        self.client, self.idp, self.store = client, idp, store

    def user(self, uid, role="technician", status="active", name=None, **kw):
        tok = self.idp.add_user(uid, f"{uid}@example.test", name or uid.title(), role, status, **kw)
        return {"Authorization": f"Bearer {tok}"}

    def fresh(self, uid):
        return {"Authorization": f"Bearer {self.idp.token(uid)}"}


@pytest.fixture()
def fb(client, monkeypatch):
    from app.core.auth import token_cache
    from app.services.firebase import InMemoryDocumentStore, InMemoryIdentityProvider, get_document_store, get_identity_provider

    s = get_settings()
    monkeypatch.setattr(s, "auth_mode", "firebase")
    monkeypatch.setattr(s, "firebase_token_cache_seconds", 0)
    token_cache.clear()
    idp, store = InMemoryIdentityProvider(), InMemoryDocumentStore()
    client.app.dependency_overrides[get_identity_provider] = lambda: idp
    client.app.dependency_overrides[get_document_store] = lambda: store
    return FB(client, idp, store)


def fb_make_vehicle(client, headers, cin="12345678", brand="BMW", model="3 Series", fuel="Diesel", year=2021):
    c = client.post("/api/customers/", json={"full_name": "Test Owner", "cin": cin}, headers=headers)
    assert c.status_code == 201, c.text
    spec = client.get("/api/vehicles/catalog", params={"brand": brand, "model": model, "year": year, "fuel_type": fuel}).json()[0]
    v = client.post("/api/vehicles/", headers=headers, json={
        "customer_id": c.json()["id"], "spec_id": spec["id"], "manufacturing_year": year,
        "matricule": "123 TUN 4567", "registration_card_number": "CG-2021-789456", "vin": "WBA12345678901234"})
    assert v.status_code == 201, v.text
    return c.json(), v.json()
