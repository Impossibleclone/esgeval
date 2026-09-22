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