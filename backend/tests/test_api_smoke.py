"""API smoke tests (no database or external network required).

The app tolerates a missing database at import time by design, so these
tests can run on any machine via ``pip install -r requirements-dev.txt``.
Full end-to-end coverage of DB routes happens in the running Docker stack.
"""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["db"] == "connected"
    assert set(body) == {
        "status", "db", "chain_configured", "pinata_configured", "groq_configured",
    }


def test_root():
    res = client.get("/")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "message": "ESG Eval Backend Running"}


def test_kpis_registry():
    res = client.get("/kpis")
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 39
    assert body["pillar_weights"] == {"E": 0.40, "S": 0.30, "G": 0.30}
    keys = {k["key"] for k in body["kpis"]}
    assert {"E", "S", "G"} == {k["pillar"] for k in body["kpis"]}
    assert "ghg_emissions_total" in keys
    assert "training_hours_total" in keys
    assert "whistleblower_policy_pct" in keys