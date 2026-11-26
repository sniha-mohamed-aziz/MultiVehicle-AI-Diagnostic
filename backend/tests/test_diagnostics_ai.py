import pytest

from app.ai.mock_provider import MockRuleProvider
from app.schemas.ai import AIRequest, SensorSample, VehicleContext
from app.services.diagnostics import aggregate
from tests.conftest import OP, VIEW, make_vehicle, samples_for


def _run(client, vehicle_id, scenario, fuel, dtc=None):
    return client.post("/api/diagnostics/", headers=OP, json={
        "vehicle_id": vehicle_id, "data_source": "simulated", "scenario": scenario,
        "samples": samples_for(scenario, fuel), "dtc_codes": dtc or []})


def _provider_result(samples, fuel="Petrol", dtc=None):
    ss = [SensorSample(**s) for s in samples]
    req = AIRequest(vehicle=VehicleContext(brand="X", model="Y", year=2020, fuel_type=fuel, engine_type="Inline-4", displacement_cc=1500, cylinders=4),
                    samples=ss, aggregates=aggregate(ss), dtc_codes=dtc or [], data_source="simulated")
    return MockRuleProvider().analyze(req)


def test_mock_provider_never_claims_a_model_or_confidence():
    r = _provider_result(samples_for("normal", "Petrol"))
    assert r.mode == "DEMO" and r.is_trained_model is False and r.confidence is None
    assert all(f.confidence is None for f in r.faults)


def test_normal_scenario_flags_nothing_and_does_not_claim_healthy():
    r = _provider_result(samples_for("normal", "Petrol"))
    assert r.faults == [] and r.overall_severity == "none"
    assert "does not confirm" in r.summary.en
    assert {c.id: c.status for c in r.components}["cooling"] == "ok"


def test_overheating_is_critical_with_evidence():
    r = _provider_result(samples_for("overheating", "Petrol"))
    f = next(f for f in r.faults if f.id == "coolant_overtemp")
    assert f.severity == "critical" and f.evidence[0].observed >= 115
    status = {c.id: c.status for c in r.components}
    assert status["cooling"] == "critical" and status["engine"] == "critical"


def test_lean_mixture_only_for_petrol():
    petrol = _provider_result(samples_for("lean_mixture", "Petrol"), "Petrol")
    assert any(f.id == "lean_mixture" for f in petrol.faults)
    diesel = _provider_result(samples_for("lean_mixture", "Diesel"), "Diesel")
    assert not any(f.id == "lean_mixture" for f in diesel.faults)
    assert {c.id: c.status for c in diesel.components}["exhaust"] == "not_evaluated"


def test_rough_idle_detected_only_when_idling():
    assert any(f.id == "rough_idle" for f in _provider_result(samples_for("rough_idle", "Petrol")).faults)
    assert not any(f.id == "rough_idle" for f in _provider_result(samples_for("normal", "Petrol")).faults)


def test_dtc_merges_with_corroborating_rule_and_escalates():
    r = _provider_result(samples_for("overheating", "Petrol"), dtc=["P0217"])
    assert len([f for f in r.faults if "coolant" in f.id or f.id == "dtc_P0217"]) == 1
    assert "P0217" in next(f for f in r.faults if f.id == "coolant_overtemp").related_dtc


def test_standalone_and_unknown_dtc():
    r = _provider_result(samples_for("normal", "Petrol"), dtc=["P0420", "P1234"])
    ids = {f.id: f for f in r.faults}
    assert ids["dtc_P0420"].severity == "warning" and "exhaust" in ids["dtc_P0420"].component_ids
    assert ids["dtc_P1234"].severity == "info" and ids["dtc_P1234"].component_ids == []


def test_post_diagnostic_end_to_end(client):
    v = make_vehicle(client, "Volkswagen", "Golf", "Petrol", 2019)
    r = _run(client, v["id"], "overheating", "Petrol", ["P0217"])
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["severity"] == "critical" and d["fault_count"] == 1 and d["sample_count"] == 12
    assert d["ai_result"]["mode"] == "DEMO" and d["ai_result"]["confidence"] is None
    assert d["dtc_codes"][0]["description"]["en"].startswith("Engine coolant")
    assert client.get(f"/api/diagnostics/{d['id']}", headers=VIEW).json()["severity"] == "critical"


def test_diagnostic_input_validation(client):
    v = make_vehicle(client)
    base = {"vehicle_id": v["id"], "data_source": "simulated", "samples": samples_for("normal", "Diesel")}
    assert client.post("/api/diagnostics/", headers=OP, json={**base, "dtc_codes": ["XYZ"]}).status_code == 422
    assert client.post("/api/diagnostics/", headers=OP, json={**base, "samples": []}).status_code == 422
    assert client.post("/api/diagnostics/", headers=OP, json={**base, "samples": [{"rpm": 99999}]}).status_code == 422
    assert client.post("/api/diagnostics/", headers=OP, json={**base, "vehicle_id": 4242}).status_code == 404


@pytest.mark.parametrize("source", ["dataset", "real"])
def test_unavailable_sources_are_refused_not_faked(client, source):
    v = make_vehicle(client)
    r = client.post("/api/diagnostics/", headers=OP, json={"vehicle_id": v["id"], "data_source": source, "samples": samples_for("normal", "Diesel")})
    assert r.status_code == 501 and r.json()["error"]["code"] == "source_not_available"


def test_history_filters_and_stats(client):
    v = make_vehicle(client, "BMW", "3 Series", "Petrol", 2021)
    _run(client, v["id"], "normal", "Petrol")
    _run(client, v["id"], "overheating", "Petrol")
    lst = client.get("/api/diagnostics/", headers=VIEW).json()
    assert lst["total"] == 2 and lst["items"][0]["brand"] == "BMW"
    crit = client.get("/api/diagnostics/", params={"severity": "critical"}, headers=VIEW).json()
    assert crit["total"] == 1
    s = client.get("/api/diagnostics/stats", headers=VIEW).json()
    assert (s["total_vehicles"], s["total_sessions"], s["critical_alerts"], s["detected_faults"]) == (1, 2, 1, 1)
    assert len(s["monthly"]) == 6 and sum(m["sessions"] for m in s["monthly"]) == 2
    assert s["latest"]["id"] == lst["items"][0]["id"] and s["ai_mode"] == "DEMO" and s["has_demo_data"] is False


def test_empty_stats_are_zeros_not_invented(client):
    s = client.get("/api/diagnostics/stats", headers=VIEW).json()
    assert s["total_sessions"] == 0 and s["latest"] is None and s["recent"] == []
