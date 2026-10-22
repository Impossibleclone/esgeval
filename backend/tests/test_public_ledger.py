"""The public ledger: browsable index, case-insensitive lookup, IPFS redirect."""

import asyncio
import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api import history as history_api
from app.api import ipfs as ipfs_api
from app.database import Base
from app.models import ESGReport


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def _report(db, company, score=80, verified=True, tx=None, cid="QmTest", age_days=0):
    row = ESGReport(
        company_id=company,
        status="VERIFIED" if verified else "AWAITING_AUDIT",
        provisional_score=score,
        cid=cid,
        tx_hash=tx,
        source="pdf",
        timestamp=datetime.datetime.utcnow() - datetime.timedelta(days=age_days),
    )
    db.add(row)
    db.commit()
    return row


# --- the public index -------------------------------------------------------

def test_index_lists_verified_records_newest_first(db, monkeypatch):
    monkeypatch.setattr(history_api, "read_onchain_history", lambda _c: None)
    _report(db, "OLDER", score=60, age_days=5)
    _report(db, "NEWER", score=90, age_days=0, tx="0xabc")

    res = asyncio.run(history_api.list_history(limit=10, db=db))
    assert res["count"] == 2
    assert [r["company_id"] for r in res["records"]] == ["NEWER", "OLDER"]
    assert res["records"][0]["onchain"] is True
    assert res["records"][0]["tx_hash"] == "0xabc"


def test_index_excludes_unverified_reports(db, monkeypatch):
    monkeypatch.setattr(history_api, "read_onchain_history", lambda _c: None)
    _report(db, "PENDING", verified=False)
    res = asyncio.run(history_api.list_history(limit=10, db=db))
    assert res["count"] == 0


def test_index_respects_the_limit(db, monkeypatch):
    monkeypatch.setattr(history_api, "read_onchain_history", lambda _c: None)
    for i in range(5):
        _report(db, f"C{i}", age_days=i)
    res = asyncio.run(history_api.list_history(limit=3, db=db))
    assert res["count"] == 3
    assert res["limit"] == 3


# --- the lookup -------------------------------------------------------------

def test_lookup_is_case_insensitive(db, monkeypatch):
    monkeypatch.setattr(history_api, "read_onchain_history", lambda _c: None)
    _report(db, "Acme Ltd", score=77)

    res = asyncio.run(history_api.get_history("acme ltd", db=db))
    # the canonical spelling is returned (the chain is keyed by exact string)
    assert res["company_id"] == "Acme Ltd"
    assert res["queried_as"] == "acme ltd"
    assert len(res["records"]) == 1
    assert res["records"][0]["provisional_score"] == 77


def test_lookup_prefers_the_chain_when_reachable(db, monkeypatch):
    monkeypatch.setattr(
        history_api,
        "read_onchain_history",
        lambda c: [{"company_id": c, "provisional_score": 42, "onchain": True}],
    )
    res = asyncio.run(history_api.get_history("SAMPLE-COMPANY", db=db))
    assert res["source"] == "blockchain"
    assert res["records"][0]["provisional_score"] == 42


def test_lookup_of_an_unknown_company_is_empty_not_an_error(db, monkeypatch):
    monkeypatch.setattr(history_api, "read_onchain_history", lambda _c: None)
    res = asyncio.run(history_api.get_history("NOBODY", db=db))
    assert res["records"] == []
    assert res["source"] == "database"


def test_lookup_of_a_blank_company_is_empty(db, monkeypatch):
    monkeypatch.setattr(history_api, "read_onchain_history", lambda _c: None)
    res = asyncio.run(history_api.get_history("   ", db=db))
    assert res["records"] == []


# --- the IPFS redirect ------------------------------------------------------

def test_ipfs_redirect_points_at_the_configured_gateway(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "pinata_gateway_url", "https://example.test/ipfs")
    response = asyncio.run(ipfs_api.get_ipfs_file("QmSomething"))
    assert response.status_code == 307
    assert response.headers["location"] == "https://example.test/ipfs/QmSomething"


def test_ipfs_redirect_encodes_the_cid(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "pinata_gateway_url", "https://example.test/ipfs")
    response = asyncio.run(ipfs_api.get_ipfs_file("a b/c"))
    assert response.headers["location"] == "https://example.test/ipfs/a%20b%2Fc"
