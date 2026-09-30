"""Tests for runtime admin management (env bootstrap + DB table) and the
extended /reports filters. Offline: sqlite in-memory + real EIP-191 signing.
"""

import pytest
from eth_account import Account as EthAccount
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import Admin, Auditor, ESGReport
from app.services import auth

TEST_KEY = "0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d"
TEST_ADDR = EthAccount.from_key(TEST_KEY).address.lower()
OTHER = EthAccount.create().address.lower()


@pytest.fixture()
def db():
    # StaticPool + check_same_thread=False: TestClient runs each request in a
    # threadpool thread, so the in-memory DB must be one shared connection.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def _sign(message: str, key=TEST_KEY) -> str:
    from eth_account.messages import encode_defunct

    return EthAccount.sign_message(encode_defunct(text=message), private_key=key).signature.hex()


def _login(db, address=TEST_ADDR, key=TEST_KEY, env_admins=()):
    """Nonce → sign → verify; returns (token, wallet, role)."""
    _, message = auth.create_nonce(db, address)
    sig = _sign(message, key)
    token, wallet, role = auth.verify_challenge(db, address, sig)
    return token, wallet, role


# --- resolve_role with the runtime admins table ---


def test_resolve_role_admin_from_table(db, monkeypatch):
    monkeypatch.setattr(auth.settings, "admin_addresses", [])
    db.add(Admin(address=OTHER))
    db.commit()
    assert auth.resolve_role(db, OTHER) == "admin"
    assert auth.resolve_role(db, TEST_ADDR) == "participant"


def test_resolve_role_admin_env_or_table(db, monkeypatch):
    monkeypatch.setattr(auth.settings, "admin_addresses", [OTHER])
    db.add(Admin(address=TEST_ADDR))
    db.commit()
    assert auth.resolve_role(db, OTHER) == "admin"  # bootstrapped
    assert auth.resolve_role(db, TEST_ADDR) == "admin"  # runtime


def test_login_mints_admin_role_from_table(db, monkeypatch):
    monkeypatch.setattr(auth.settings, "admin_addresses", [])
    db.add(Admin(address=TEST_ADDR))
    db.commit()
    token, _, role = _login(db)
    assert role == "admin"
    assert auth.decode_token(token)["role"] == "admin"


def test_removing_runtime_admin_reverts_role(db, monkeypatch):
    monkeypatch.setattr(auth.settings, "admin_addresses", [])
    db.add(Admin(address=TEST_ADDR))
    db.commit()
    row = db.query(Admin).filter(Admin.address == TEST_ADDR).first()
    db.delete(row)
    db.commit()
    assert auth.resolve_role(db, TEST_ADDR) == "participant"


# --- API-level checks (TestClient over sqlite) ---


@pytest.fixture()
def client(db, monkeypatch):
    from fastapi.testclient import TestClient

    from app.api.deps import get_db
    from app.main import app

    app.dependency_overrides[get_db] = lambda: db
    monkeypatch.setattr(auth.settings, "admin_addresses", [TEST_ADDR])  # admin bootstrap
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_admins_list_shows_bootstrap_and_runtime(client, db):
    db.add(Admin(address=OTHER, added_by=TEST_ADDR))
    db.commit()
    token, _, _ = _login(db)
    res = client.get("/admins", headers=_bearer(token))
    assert res.status_code == 200
    body = res.json()
    addrs = {a["address"]: a["source"] for a in body["admins"]}
    assert addrs[TEST_ADDR] == "bootstrap"
    assert addrs[OTHER] == "runtime"
    assert body["count"] == 2


def test_admins_add_grant_and_duplicate(client, db, monkeypatch):
    token, _, _ = _login(db)
    res = client.post("/admins", json={"address": OTHER}, headers=_bearer(token))
    assert res.status_code == 200
    assert auth.resolve_role(db, OTHER) == "admin"
    # duplicate → 409
    res = client.post("/admins", json={"address": OTHER}, headers=_bearer(token))
    assert res.status_code == 409
    # bootstrap address → 409 (not removable/re-addable)
    res = client.post("/admins", json={"address": TEST_ADDR}, headers=_bearer(token))
    assert res.status_code == 409


def test_admins_remove_runtime_only(client, db, monkeypatch):
    db.add(Admin(address=OTHER, added_by=TEST_ADDR))
    db.commit()
    token, _, _ = _login(db)
    res = client.delete(f"/admins/{OTHER}", headers=_bearer(token))
    assert res.status_code == 200
    assert auth.resolve_role(db, OTHER) == "participant"
    # bootstrap admins cannot be removed
    res = client.delete(f"/admins/{TEST_ADDR}", headers=_bearer(token))
    assert res.status_code == 409


def test_admins_last_admin_guard(client, db, monkeypatch):
    monkeypatch.setattr(auth.settings, "admin_addresses", [])
    db.add(Admin(address=TEST_ADDR))
    db.commit()
    token, _, _ = _login(db)  # TEST_ADDR is admin via the table
    res = client.delete(f"/admins/{TEST_ADDR}", headers=_bearer(token))
    assert res.status_code == 409
    assert "last admin" in res.json()["detail"].lower()


def test_admins_role_gating(client, db):
    # auditor can view, cannot write
    auditor = EthAccount.create()
    aud_addr = auditor.address.lower()
    db.add(Auditor(address=aud_addr, label="Test Auditor"))
    db.commit()
    token, _, role = _login(db, address=aud_addr, key=auditor.key.hex())
    assert role == "auditor"
    assert client.get("/admins", headers=_bearer(token)).status_code == 200
    assert client.post("/admins", json={"address": OTHER}, headers=_bearer(token)).status_code == 403
    assert client.delete(f"/admins/{OTHER}", headers=_bearer(token)).status_code == 403
    # participant cannot even view
    part = EthAccount.create()
    part_addr = part.address.lower()
    token2, _, role2 = _login(db, address=part_addr, key=part.key.hex())
    assert role2 == "participant"
    assert client.get("/admins", headers=_bearer(token2)).status_code == 403


# --- /reports extended filters ---


def _seed_report(db, company="NOVA", status="AWAITING_AUDIT", submitted_by=None):
    row = ESGReport(company_id=company, status=status, submitted_by=submitted_by, source="form")
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_reports_status_all_and_order(client, db):
    a = _seed_report(db, company="AAA", status="AWAITING_AUDIT")
    b = _seed_report(db, company="BBB", status="VERIFIED")
    token, _, _ = _login(db)
    res = client.get("/reports", params={"status": "ALL"}, headers=_bearer(token))
    assert res.status_code == 200
    ids = [r["id"] for r in res.json()]
    assert ids == [b.id, a.id]  # newest first
    assert {r["status"] for r in res.json()} == {"AWAITING_AUDIT", "VERIFIED"}


def test_reports_mine_requires_auth(client, db):
    res = client.get("/reports", params={"mine": "true"})
    assert res.status_code == 401


def test_reports_mine_filters_by_wallet(client, db):
    a = _seed_report(db, company="MINE", submitted_by=TEST_ADDR)
    _seed_report(db, company="THEIRS", submitted_by=OTHER)
    token, _, _ = _login(db)
    res = client.get("/reports", params={"mine": "true"}, headers=_bearer(token))
    assert res.status_code == 200
    rows = res.json()
    assert len(rows) == 1 and rows[0]["id"] == a.id
    assert rows[0]["submitted_by"] == TEST_ADDR