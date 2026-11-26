from tests.conftest import OP, VIEW, make_vehicle


def test_health_is_public_and_honest(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["ai_mode"] == "DEMO"
    # no DEVICE_TOKENS configured => device sources are reported as unavailable
    assert body["data_sources"] == {"simulated": True, "dataset": False, "wokwi": False, "obd_emulator": False}


def test_openapi_documents_required_endpoints(client):
    paths = client.get("/openapi.json").json()["paths"]
    required = [
        ("/api/health", "get"), ("/api/vehicles/brands", "get"), ("/api/vehicles/models", "get"), ("/api/vehicles/", "get"),
        ("/api/vehicles/{vehicle_id}", "get"), ("/api/vehicles/", "post"), ("/api/customers/", "post"), ("/api/diagnostics/", "post"),
        ("/api/diagnostics/{diagnostic_id}", "get"), ("/api/diagnostics/", "get"), ("/api/reports/generate/{diagnostic_id}", "post"),
        ("/api/reports/{report_id}", "get"), ("/api/reports/verify/{verification_code}", "get")]
    for p, m in required:
        assert p in paths and m in paths[p], f"missing {m.upper()} {p}"


def test_catalog_brands_models_and_filtering(client):
    brands = client.get("/api/vehicles/brands").json()
    names = [b["name"] for b in brands]
    assert "BMW" in names and "Peugeot" in names
    models = client.get("/api/vehicles/models", params={"brand": "bmw"}).json()
    assert {m["model"] for m in models} == {"3 Series", "5 Series"}
    assert client.get("/api/vehicles/models", params={"brand": "Nope"}).status_code == 404

    specs = client.get("/api/vehicles/catalog", params={"brand": "Peugeot", "model": "308", "year": 2016, "fuel_type": "Diesel"}).json()
    assert specs and all(s["fuel_type"] == "Diesel" and s["year_from"] <= 2016 <= s["year_to"] for s in specs)


def test_spec_never_claims_exact_model_or_dataset_coverage(client):
    spec = client.get("/api/vehicles/catalog", params={"brand": "BMW"}).json()[0]
    assert spec["visual"]["mode"] == "generic"
    assert spec["visual"]["url"] is None
    assert "NOT" in spec["visual"]["note"]
    assert spec["dataset_coverage"]["status"] == "none"
    assert spec["limitations"]


def test_diesel_spec_excludes_oxygen_sensors(client):
    diesel = client.get("/api/vehicles/catalog", params={"brand": "BMW", "fuel_type": "Diesel"}).json()[0]
    petrol = client.get("/api/vehicles/catalog", params={"brand": "BMW", "fuel_type": "Petrol"}).json()[0]
    assert "o2_b1s1_v" not in diesel["supported_parameters"]["recorded"]
    assert "o2_b1s1_v" in petrol["supported_parameters"]["recorded"]


def test_authentication_and_roles(client):
    assert client.get("/api/vehicles/").status_code == 401
    assert client.get("/api/vehicles/", headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.get("/api/vehicles/", headers=VIEW).status_code == 200
    r = client.post("/api/customers/", json={"full_name": "Jane Doe", "cin": "12345678"}, headers=VIEW)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden"


def test_customer_cin_is_masked_and_never_returned(client):
    r = client.post("/api/customers/", json={"full_name": "Ahmed Ben Ali", "cin": "87654321"}, headers=OP)
    assert r.status_code == 201
    assert r.json()["cin_masked"] == "****4321"
    assert "87654321" not in r.text
    v = make_vehicle(client, cin="11223344")
    assert "11223344" not in str(client.get(f"/api/vehicles/{v['id']}", headers=VIEW).json())


def test_cin_is_encrypted_at_rest(client):
    from app.database import session as db_session
    from app.models import Customer

    client.post("/api/customers/", json={"full_name": "Ahmed Ben Ali", "cin": "87654321"}, headers=OP)
    with db_session.SessionLocal() as db:
        c = db.query(Customer).one()
        assert "87654321" not in c.cin_encrypted
        assert c.cin_last4 == "4321"


def test_validation_errors_do_not_echo_sensitive_input(client):
    r = client.post("/api/customers/", json={"full_name": "Ahmed", "cin": "12AB"}, headers=OP)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
    assert "12AB" not in r.text


def test_vehicle_validation(client):
    c = client.post("/api/customers/", json={"full_name": "Test Owner", "cin": "12345678"}, headers=OP).json()
    spec = client.get("/api/vehicles/catalog", params={"brand": "Renault", "model": "Clio", "fuel_type": "Petrol", "year": 2020}).json()[0]
    base = {"customer_id": c["id"], "spec_id": spec["id"], "manufacturing_year": 2020, "matricule": "123 TUN 1", "registration_card_number": "CG-1"}
    assert client.post("/api/vehicles/", json={**base, "vin": "BADVIN"}, headers=OP).status_code == 422
    r = client.post("/api/vehicles/", json={**base, "manufacturing_year": 1999}, headers=OP)
    assert r.status_code == 422 and r.json()["error"]["code"] == "year_out_of_range"
    assert client.post("/api/vehicles/", json={**base, "spec_id": 99999}, headers=OP).status_code == 404
    ok = client.post("/api/vehicles/", json={**base, "vin": "wba8e9103gk123456"}, headers=OP)
    assert ok.status_code == 201 and ok.json()["vin"] == "WBA8E9103GK123456"


def test_unknown_resources_return_error_envelope(client):
    r = client.get("/api/vehicles/9999", headers=VIEW)
    assert r.status_code == 404 and r.json()["error"]["code"] == "vehicle_not_found"
    assert client.get("/api/diagnostics/9999", headers=VIEW).status_code == 404
    assert client.get("/api/reports/9999", headers=VIEW).status_code == 404


def test_simulation_endpoint_is_labelled_and_deterministic(client):
    a = client.get("/api/simulation/readings", params={"scenario": "overheating", "seq": 5}, headers=VIEW).json()
    b = client.get("/api/simulation/readings", params={"scenario": "overheating", "seq": 5}, headers=VIEW).json()
    assert a == b and a["source"] == "simulated"
    diesel = client.get("/api/simulation/readings", params={"scenario": "normal", "fuel_type": "Diesel"}, headers=VIEW).json()
    assert diesel["readings"]["o2_b1s1_v"] is None
    assert client.get("/api/simulation/readings", params={"scenario": "zzz"}, headers=VIEW).status_code == 404
