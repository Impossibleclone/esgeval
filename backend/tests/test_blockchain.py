"""Chain-service tests (offline — no RPC calls).

Covers the Polygon PoA quirk: Polygon seals blocks with a checkpoint inside
``extraData``, so the raw field is 104 bytes and web3.py's validation
middleware rejects it unless the POA formatter is injected. Without that,
every read and every commit against Amoy fails.
"""

import pytest
from fastapi import HTTPException

from app.services import blockchain


def test_web3_client_injects_the_poa_middleware(monkeypatch):
    from web3 import Web3
    from web3.middleware.proof_of_authority import ExtraDataToPOAMiddleware

    monkeypatch.setattr(blockchain.settings, "alchemy_rpc_url", "http://localhost:8545")
    w3 = blockchain._web3_client()

    items = list(w3.middleware_onion)
    assert any(
        item is ExtraDataToPOAMiddleware
        or getattr(item, "func", None) is ExtraDataToPOAMiddleware
        for item in items
    ), "the Polygon PoA formatter is not in the middleware stack"
    # one more middleware than the stock stack
    assert len(items) == len(list(Web3(Web3.HTTPProvider("http://localhost:8545")).middleware_onion)) + 1


def test_web3_client_builds_without_a_network(monkeypatch):
    # Construction must not touch the network — this runs offline.
    monkeypatch.setattr(blockchain.settings, "alchemy_rpc_url", "http://localhost:8545")
    w3 = blockchain._web3_client()
    assert w3.provider is not None


def test_commit_is_skipped_when_the_chain_is_not_configured(monkeypatch):
    monkeypatch.setattr(blockchain.settings, "alchemy_rpc_url", "")
    monkeypatch.setattr(blockchain.settings, "contract_address", "")
    monkeypatch.setattr(blockchain.settings, "chain_private_key", "")
    assert blockchain.commit_report_to_chain("C", 50, "cid", "0x" + "11" * 20, "sig") is None


def test_history_is_skipped_when_the_chain_is_not_configured(monkeypatch):
    monkeypatch.setattr(blockchain.settings, "alchemy_rpc_url", "")
    monkeypatch.setattr(blockchain.settings, "contract_address", "")
    assert blockchain.read_onchain_history("C") is None


def test_duplicate_cid_check_is_skipped_when_chain_is_not_configured(monkeypatch):
    # The precheck must never block an audit just because the RPC is absent.
    monkeypatch.setattr(blockchain.settings, "alchemy_rpc_url", "")
    monkeypatch.setattr(blockchain.settings, "contract_address", "")
    assert blockchain.is_cid_logged_onchain("QmTest") is None


def test_gas_plan_uses_the_suggested_tip_when_the_wallet_can_afford_it():
    gas, max_fee, tip = blockchain._plan_gas(
        400_000, 10**18, 64, 33_000_000_000, "0xabc"
    )
    assert tip == 33_000_000_000
    assert gas >= 400_000
    assert gas * max_fee <= 10**18


def test_gas_plan_falls_back_to_the_amoy_floor_when_the_tip_overdraws():
    # The real balance at the time of the failed live commit: the RPC's
    # 33 gwei tip with a 1.3x buffer could not fit, but the chain floor can.
    balance = 12_978_765_253_849_897
    gas, max_fee, tip = blockchain._plan_gas(
        405_259, balance, 64, 33_000_000_007, "0xabc"
    )
    assert tip == blockchain.AMOY_MIN_TIP_WEI
    assert gas >= 405_259
    assert gas * max_fee <= balance


def test_gas_plan_reports_an_underfunded_wallet_with_a_clean_message():
    with pytest.raises(HTTPException) as excinfo:
        blockchain._plan_gas(400_000, 1, 64, 33_000_000_000, "0xabc")
    assert excinfo.value.status_code == 502
    assert "underfunded" in excinfo.value.detail
    assert "0xabc" in excinfo.value.detail


def test_audit_message_matches_the_contract_payload(monkeypatch):
    class FakeReport:
        id = 7
        company_id = "ACME"
        provisional_score = 82
        cid = "QmTest"

    message = blockchain.build_audit_message(FakeReport())
    assert message == (
        "ESG Audit Approval\n"
        "Report ID: 7\n"
        "Company: ACME\n"
        "Score: 82\n"
        "CID: QmTest"
    )


def test_audit_message_commits_to_the_verdict_manifest():
    class FakeReport:
        id = 7
        company_id = "ACME"
        provisional_score = 82
        cid = "QmTest"

    message = blockchain.build_audit_message(FakeReport(), "QmVerdictManifest")
    assert message.endswith("\nVerdict: QmVerdictManifest")
    # The signature still covers the score and the document.
    assert "Score: 82" in message
    assert "CID: QmTest" in message
