"""Firebase-mode behaviour: authentication, roles, ownership, report access, mirror privacy.

Everything runs against in-memory fakes of the identity provider and Firestore (no network, no credentials).
"""
import json

import pytest
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.database import session as db_session
from app.models import Report
from tests.conftest import OP, fb_make_vehicle, samples_for


def run_diag(client, headers, vehicle_id, scenario="overheating"):
    return client.post("/api/diagnostics/", headers=headers, json={
        "vehicle_id": vehicle_id, "data_source": "simulated", "scenario": scenario, "samples": samples_for(scenario), "dtc_codes": ["P0217"]})


@pytest.fixture()
def world(fb):
    admin = fb.user("admin1", "admin", name="Admin One")
    t1 = fb.user("tech1", name="Tech One")
    t2 = fb.user("tech2", name="Tech Two")
    return fb, admin, t1, t2


# ---------------------------------------------------------------- authentication

def test_protected_endpoints_require_a_token(fb):
    for method, url in [("get", "/api/vehicles/"), ("get", "/api/diagnostics/"), ("get", "/api/diagnostics/stats"), ("get", "/api/auth/me"),
                        ("get", "/api/reports/1/pdf"), ("get", "/api/simulation/scenarios"), ("get", "/api/admin/users"), ("post", "/api/auth/session")]:
        r = getattr(fb.client, method)(url)
        assert r.status_code == 401, (url, r.status_code)
        assert r.json()["error"]["code"] == "unauthorized"


def test_garbage_and_wrong_scheme_tokens_are_rejected_without_detail(fb):
    r = fb.client.get("/api/vehicles/", headers={"Authorization": "Bearer not-a-real-token"})
    assert r.status_code == 401
    assert "not-a-real-token" not in r.text
    assert fb.client.get("/api/vehicles/", headers={"Authorization": "Basic abc"}).status_code == 401


def test_api_keys_do_not_work_in_firebase_mode(fb):
    assert fb.client.get("/api/vehicles/", headers=OP).status_code == 401


def test_public_endpoints_stay_open(fb):
    c = fb.client
    assert c.get("/api/health").json()["auth_mode"] == "firebase"
    assert c.get("/api/vehicles/brands").status_code == 200
    assert c.get("/api/vehicles/catalog", params={"brand": "BMW"}).status_code == 200
    assert c.get("/api/reports/verify/NOPE").status_code == 404  # reachable without auth (404 = not found, not 401)


def test_identity_provider_outage_is_503_not_a_leak(world):
    fb, _, t1, _ = world
    fb.idp.unavailable = True
    r = fb.client.get("/api/vehicles/", headers=t1)
    assert r.status_code == 503 and r.json()["error"]["code"] == "auth_unavailable"


# ---------------------------------------------------------------- registration / pending / approval

def test_new_account_is_pending_and_cannot_self_promote(fb):
    h = fb.user("newbie")  # active technician fixture helper; replace with an account that has NO claims
    fb.idp.users["newbie"].update(claims={}, display_name="")
    r = fb.client.post("/api/auth/session", headers=h, json={"display_name": "New Person", "role": "admin", "status": "active"})
    assert r.status_code == 200, r.text
    assert (r.json()["role"], r.json()["status"]) == ("technician", "pending")
    assert fb.idp.users["newbie"]["claims"] == {"role": "technician", "status": "pending"}
    assert fb.idp.users["newbie"]["display_name"] == "New Person"
    # still locked out of business endpoints, but /auth/me works so the UI can show the waiting screen
    blocked = fb.client.get("/api/vehicles/", headers=h)
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "account_pending"
    assert fb.client.get("/api/auth/me", headers=h).json()["status"] == "pending"
    assert fb.client.post("/api/customers/", headers=h, json={"full_name": "X Y", "cin": "12345678"}).status_code == 403


def test_session_is_idempotent_and_keeps_approved_status(world):
    fb, _, t1, _ = world
    first = fb.client.post("/api/auth/session", headers=t1).json()
    second = fb.client.post("/api/auth/session", headers=t1).json()
    assert first == second and first["status"] == "active"


def test_admin_approval_flow(world):
    fb, admin, _, _ = world
    h = fb.user("newbie")
    fb.idp.users["newbie"]["claims"] = {}
    fb.client.post("/api/auth/session", headers=h)
    users = fb.client.get("/api/admin/users", headers=admin).json()
    assert users[0]["uid"] == "newbie" and users[0]["status"] == "pending"  # pending listed first
    r = fb.client.patch("/api/admin/users/newbie", headers=admin, json={"status": "active"})
    assert r.status_code == 200 and r.json()["status"] == "active"
    assert fb.client.get("/api/vehicles/", headers=h).status_code == 401          # old token revoked on change
    assert fb.client.get("/api/vehicles/", headers=fb.fresh("newbie")).status_code == 200


def test_admin_can_disable_and_reenable(world):
    fb, admin, t1, _ = world
    assert fb.client.patch("/api/admin/users/tech1", headers=admin, json={"status": "disabled"}).status_code == 200
    assert fb.client.get("/api/vehicles/", headers=t1).status_code == 401
    assert fb.idp.users["tech1"]["disabled"] is True
    fb.client.patch("/api/admin/users/tech1", headers=admin, json={"status": "active"})
    assert fb.client.get("/api/vehicles/", headers=fb.fresh("tech1")).status_code == 200


def test_disabled_account_cannot_sign_in(fb):
    h = fb.user("gone", status="disabled", disabled=True)
    assert fb.client.get("/api/auth/me", headers=h).status_code == 401


def test_revoked_session_is_rejected_after_logout_everywhere(world):
    fb, _, t1, _ = world
    assert fb.client.get("/api/vehicles/", headers=t1).status_code == 200
    fb.idp.revoke("tech1")
    assert fb.client.get("/api/vehicles/", headers=t1).status_code == 401


# ---------------------------------------------------------------- roles

def test_only_admins_reach_admin_endpoints(world):
    fb, admin, t1, _ = world
    assert fb.client.get("/api/admin/users", headers=t1).status_code == 403
    assert fb.client.get("/api/admin/activity", headers=t1).status_code == 403
    assert fb.client.patch("/api/admin/users/tech2", headers=t1, json={"role": "admin"}).status_code == 403
    assert fb.client.get("/api/admin/users", headers=admin).status_code == 200


def test_admin_cannot_change_own_role_or_status(world):
    fb, admin, _, _ = world
    r = fb.client.patch("/api/admin/users/admin1", headers=admin, json={"role": "technician"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "self_change_forbidden"


def test_admin_patch_validation(world):
    fb, admin, _, _ = world
    assert fb.client.patch("/api/admin/users/tech1", headers=admin, json={"role": "superuser"}).status_code == 422
    assert fb.client.patch("/api/admin/users/tech1", headers=admin, json={}).status_code == 422
    assert fb.client.patch("/api/admin/users/ghost", headers=admin, json={"status": "active"}).status_code == 404


def test_role_promotion_takes_effect(world):
    fb, admin, t1, _ = world
    fb.client.patch("/api/admin/users/tech1", headers=admin, json={"role": "admin"})
    assert fb.client.get("/api/admin/users", headers=fb.fresh("tech1")).status_code == 200


# ---------------------------------------------------------------- profile

def test_profile_update(world):
    fb, _, t1, _ = world
    r = fb.client.patch("/api/auth/me", headers=t1, json={"display_name": "  Tech   Renamed "})
    assert r.status_code == 200 and r.json()["display_name"] == "Tech Renamed"
    assert fb.idp.users["tech1"]["display_name"] == "Tech Renamed"
    assert fb.client.patch("/api/auth/me", headers=t1, json={"display_name": "x"}).status_code == 422
    assert fb.client.patch("/api/auth/me", headers=t1, json={"display_name": "A" * 200}).status_code == 422


def test_profile_update_cannot_change_role(world):
    fb, _, t1, _ = world
    fb.client.patch("/api/auth/me", headers=t1, json={"display_name": "Valid Name", "role": "admin"})
    assert fb.client.get("/api/auth/me", headers=fb.fresh("tech1")).json()["role"] == "technician"


# ---------------------------------------------------------------- ownership

def test_technician_data_is_isolated(world):
    fb, admin, t1, t2 = world
    c = fb.client
    cust, veh = fb_make_vehicle(c, t1)
    diag = run_diag(c, t1, veh["id"])
    assert diag.status_code == 201, diag.text
    did = diag.json()["id"]
    rep = c.post(f"/api/reports/generate/{did}", headers=t1)
    assert rep.status_code == 201, rep.text
    rid = rep.json()["id"]

    # owner sees everything of theirs
    assert c.get(f"/api/vehicles/{veh['id']}", headers=t1).status_code == 200
    assert c.get(f"/api/diagnostics/{did}", headers=t1).status_code == 200
    assert c.get(f"/api/reports/{rid}/pdf", headers=t1).headers["content-type"] == "application/pdf"
    assert c.get(f"/api/reports/{rid}/qr", headers=t1).status_code == 200

    # another technician gets 404 everywhere (no existence leak) and empty lists
    for url in (f"/api/vehicles/{veh['id']}", f"/api/diagnostics/{did}", f"/api/reports/{rid}", f"/api/reports/{rid}/pdf", f"/api/reports/{rid}/qr"):
        assert c.get(url, headers=t2).status_code == 404, url
    assert c.post(f"/api/reports/generate/{did}", headers=t2).status_code == 404
    assert c.get("/api/vehicles/", headers=t2).json()["total"] == 0
    assert c.get("/api/diagnostics/", headers=t2).json()["total"] == 0
    stats = c.get("/api/diagnostics/stats", headers=t2).json()
    assert (stats["total_vehicles"], stats["total_sessions"], stats["detected_faults"], stats["recent"], stats["latest"]) == (0, 0, 0, [], None)
    # cannot attach vehicles / diagnostics to someone else's records
    spec_id = veh["spec"]["id"]
    assert c.post("/api/vehicles/", headers=t2, json={"customer_id": cust["id"], "spec_id": spec_id, "manufacturing_year": 2021,
                                                      "matricule": "111 TUN 111", "registration_card_number": "CG-OTHER-1"}).status_code == 404
    assert run_diag(c, t2, veh["id"]).status_code == 404

    # admin sees all, including the PDF
    assert c.get("/api/vehicles/", headers=admin).json()["total"] == 1
    assert c.get("/api/diagnostics/", headers=admin).json()["total"] == 1
    assert c.get(f"/api/reports/{rid}/pdf", headers=admin).status_code == 200
    assert c.get("/api/diagnostics/stats", headers=admin).json()["total_sessions"] == 1
    assert c.get("/api/diagnostics/stats", headers=t1).json()["total_sessions"] == 1


def test_each_technician_sees_only_their_own_counts(world):
    fb, admin, t1, t2 = world
    _, v1 = fb_make_vehicle(fb.client, t1)
    _, v2 = fb_make_vehicle(fb.client, t2, cin="87654321")
    run_diag(fb.client, t1, v1["id"]); run_diag(fb.client, t1, v1["id"]); run_diag(fb.client, t2, v2["id"])
    assert fb.client.get("/api/diagnostics/stats", headers=t1).json()["total_sessions"] == 2
    assert fb.client.get("/api/diagnostics/stats", headers=t2).json()["total_sessions"] == 1
    assert fb.client.get("/api/diagnostics/stats", headers=admin).json()["total_sessions"] == 3


def test_legacy_records_without_owner_are_admin_only(world):
    from app.schemas.customer import CustomerCreate
    from app.schemas.vehicle import VehicleCreate
    from app.services import registry

    fb, admin, t1, _ = world
    with db_session.SessionLocal() as db:
        cust = registry.create_customer(db, CustomerCreate(full_name="Legacy Owner", cin="11112222"))
        spec = fb.client.get("/api/vehicles/catalog", params={"brand": "BMW", "model": "3 Series", "year": 2021, "fuel_type": "Diesel"}).json()[0]
        v = registry.create_vehicle(db, VehicleCreate(customer_id=cust.id, spec_id=spec["id"], manufacturing_year=2021, matricule="999 TUN 999", registration_card_number="CG-LEGACY-1"))
    assert fb.client.get(f"/api/vehicles/{v.id}", headers=t1).status_code == 404
    assert fb.client.get(f"/api/vehicles/{v.id}", headers=admin).status_code == 200


def test_admin_run_on_technician_vehicle_stays_visible_to_technician(world):
    fb, admin, t1, _ = world
    _, v = fb_make_vehicle(fb.client, t1)
    d = run_diag(fb.client, admin, v["id"])
    assert d.status_code == 201
    assert fb.client.get(f"/api/diagnostics/{d.json()['id']}", headers=t1).status_code == 200


# ---------------------------------------------------------------- reports: issuer, public verification

def test_report_records_issuer_and_public_verify_has_no_private_data(world):
    fb, admin, t1, _ = world
    c = fb.client
    _, v = fb_make_vehicle(c, t1, cin="12345678")
    did = run_diag(c, t1, v["id"]).json()["id"]
    rep = c.post(f"/api/reports/generate/{did}", headers=t1).json()
    with db_session.SessionLocal() as db:
        r = db.scalar(select(Report).where(Report.id == rep["id"]))
        assert (r.issued_by_uid, r.issued_by_name) == ("tech1", "Tech One")
    public = c.get(f"/api/reports/verify/{rep['verification_code']}")  # no Authorization header at all
    assert public.status_code == 200 and public.json()["valid"] is True
    blob = public.text
    for secret in ("12345678", "Test Owner", "123 TUN 4567", "CG-2021-789456", "WBA12345678901234", "Tech One", "tech1"):
        assert secret not in blob
    # idempotent generation keeps the original issuer
    again = c.post(f"/api/reports/generate/{did}", headers=admin)
    assert again.status_code == 200 and again.json()["id"] == rep["id"]


def test_pdf_is_never_cached_and_downloads_are_audited(world):
    fb, admin, t1, _ = world
    _, v = fb_make_vehicle(fb.client, t1)
    did = run_diag(fb.client, t1, v["id"]).json()["id"]
    rid = fb.client.post(f"/api/reports/generate/{did}", headers=t1).json()["id"]
    r = fb.client.get(f"/api/reports/{rid}/pdf", headers=t1)
    assert "no-store" in r.headers["cache-control"]
    actions = [a["action"] for a in fb.client.get("/api/admin/activity", headers=admin).json()]
    assert {"customer.create", "vehicle.create", "diagnostic.create", "report.generate", "report.download"} <= set(actions)


# ---------------------------------------------------------------- Firestore mirror privacy

def test_firestore_mirror_has_owner_and_no_sensitive_fields(world):
    fb, _, t1, _ = world
    cust, veh = fb_make_vehicle(fb.client, t1, cin="12345678")
    did = run_diag(fb.client, t1, veh["id"]).json()["id"]
    fb.client.post(f"/api/reports/generate/{did}", headers=t1)
    data = fb.store.data
    assert data["customers"][str(cust["id"])]["owner_uid"] == "tech1"
    assert data["customers"][str(cust["id"])]["cin_masked"] == "****5678"
    assert data["vehicles"][str(veh["id"])]["owner_uid"] == "tech1"
    d = data["diagnostics"][str(did)]
    assert d["owner_uid"] == "tech1" and d["dtc_codes"] == ["P0217"] and d["report_reference"]
    assert "samples" not in d  # raw time series are not mirrored
    assert data["reports"]  # report reference stored
    assert data["activity_logs"]
    blob = json.dumps(data, default=str)
    for secret in ("12345678", "CG-2021-789456", "WBA12345678901234", "123 TUN 4567"):
        assert secret not in blob, secret


def test_firestore_outage_does_not_break_requests(world):
    fb, _, t1, _ = world
    fb.store.fail = True
    r = fb.client.post("/api/customers/", headers=t1, json={"full_name": "Still Works", "cin": "12345678"})
    assert r.status_code == 201


def test_users_collection_is_mirrored_on_registration(fb):
    h = fb.user("newbie")
    fb.idp.users["newbie"]["claims"] = {}
    fb.client.post("/api/auth/session", headers=h)
    doc = fb.store.data["users"]["newbie"]
    assert doc["status"] == "pending" and doc["role"] == "technician"
    assert "password" not in json.dumps(doc, default=str).lower()


# ---------------------------------------------------------------- input validation / errors

def test_validation_errors_do_not_echo_cin(world):
    fb, _, t1, _ = world
    r = fb.client.post("/api/customers/", headers=t1, json={"full_name": "A B", "cin": "99998888X"})
    assert r.status_code == 422 and "99998888" not in r.text


# ---------------------------------------------------------------- configuration safety

def test_production_requires_firebase_auth():
    s = Settings(environment="production", secret_key="x" * 40, auth_mode="apikey", api_keys="operator:abc,viewer:def")
    with pytest.raises(RuntimeError, match="AUTH_MODE"):
        s.assert_safe_for_production()
    with pytest.raises(RuntimeError, match="FIREBASE_PROJECT_ID"):
        Settings(environment="production", secret_key="x" * 40, auth_mode="firebase", firebase_enabled=False).assert_safe_for_production()
    Settings(environment="production", secret_key="x" * 40, auth_mode="firebase", firebase_enabled=True, firebase_project_id="p").assert_safe_for_production()


def test_get_settings_default_is_apikey():
    assert get_settings().auth_mode == "apikey"


def test_set_admin_script_promotes_an_existing_account(fb):
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("set_admin", Path(__file__).resolve().parents[2] / "scripts" / "set_admin.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    old = fb.user("future-admin", status="pending")
    rec = mod.promote(fb.idp, "FUTURE-ADMIN@example.test")
    assert (rec["role"], rec["status"]) == ("admin", "active")
    assert fb.client.get("/api/admin/users", headers=old).status_code == 401           # old token revoked
    assert fb.client.get("/api/admin/users", headers=fb.fresh("future-admin")).status_code == 200
    with pytest.raises(SystemExit):
        mod.promote(fb.idp, "nobody@example.test")
