"""Phase 3 regulator tools: stable receipt + independent verification checks.

The verifier must distinguish disagreement (fail) from an unavailable gateway
or RPC (warn), and an old report without evidence must stay honestly marked.
"""

import asyncio
import datetime
from types import SimpleNamespace

import pytest
from eth_account import Account
from eth_account.messages import encode_defunct
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api import regulator as regulator_api
from app.database import Base
from app.models import ESGReport
from app.services import regulator
from app.services.evidence import build_evidence


def _signed_report(score=70):
    account = Account.create()
    report = SimpleNamespace(
        id=31,
        company_id="ACME",
        reporting_period="FY2024",
        source="pdf",
        status="VERIFIED",
        provisional_score=score,
        cid="QmDocument",
        submitted_by="0xabc",
        timestamp=datetime.datetime(2026, 1, 2, 3, 4, 5),
        reviewed_at=datetime.datetime(2026, 1, 3, 3, 4, 5),
        extraction_mode="single_pass",
        verdict_cid="QmVerdict",
        auditor_address=account.address,
        auditor_signature=None,
        tx_hash="0xdeadbeef",
        contract_address="0xcontract",
        audit_note=None,
        corrections=None,
        original_metrics=None,
        metrics={"ghg_emissions_total": 1234.0},
        score_breakdown={"final_score": score, "kpis": {}, "pillar_scores": {}},
        evidence=build_evidence(
            [{"page": 2, "text": "Total GHG emissions were 1,234 tCO2e.", "start": 0, "end": 40}],
            {"ghg_emissions_total": 1234.0},
        ),
    )
    message = (
        "ESG Audit Approval\n"
        f"Report ID: {report.id}\n"
        f"Company: {report.company_id}\n"
        f"Score: {report.provisional_score}\n"
        f"CID: {report.cid}\n"
        f"Verdict: {report.verdict_cid}"
    )
    report.auditor_signature = account.sign_message(encode_defunct(text=message)).signature.to_0x_hex()
    return report, account


def _manifest(report, score=None):
    return {
        "schema_version": 2,
        "kind": "esg_verdict",
        "report": {
            "id": report.id,
            "company_id": report.company_id,
            "reporting_period": report.reporting_period,
        },
        "document": {"cid": report.cid},
        "metrics": report.metrics,
        "evidence": report.evidence,
        "score": report.provisional_score if score is None else score,
    }


def _chain_record(report):
    return {
        "available": True,
        "found": True,
        "reason": None,
        "record": {
            "company_id": report.company_id,
            "provisional_score": report.provisional_score,
            "cid": report.cid,
            "auditor_address": report.auditor_address,
            "signature": report.auditor_signature,
        },
    }


def test_receipt_is_stable_and_contains_the_evidence_and_signed_message():
    report, _ = _signed_report()
    first = regulator.build_receipt(report)
    second = regulator.build_receipt(report)

    assert first == second
    assert first["kind"] == "esg_regulator_receipt"
    assert first["verdict"]["manifest_schema_version"] == 2
    assert first["evidence"]["captured"] is True
    assert first["evidence"]["kpis"]["ghg_emissions_total"]["page"] == 2
    assert first["signed_message"].endswith("Verdict: QmVerdict")
    assert first["receipt_digest"]["algorithm"] == "sha256"
    assert len(first["receipt_digest"]["value"]) == 64
    assert "testnet" in " ".join(first["limitations"]).lower()


def test_old_report_without_evidence_is_marked_not_captured():
    report, _ = _signed_report()
    report.evidence = None

    receipt = regulator.build_receipt(report)

    assert receipt["evidence"]["captured"] is False
    assert "not captured" in receipt["evidence"]["reason"].lower()
    assert any("predates" in note for note in receipt["limitations"])


def test_form_report_is_schema_v2_and_not_labelled_as_predating_evidence():
    report, _ = _signed_report()
    report.source = "form"
    report.evidence = build_evidence([], report.metrics, source="form")

    receipt = regulator.build_receipt(report)

    assert receipt["verdict"]["manifest_schema_version"] == 2
    assert receipt["evidence"]["captured"] is False
    assert not any("predates" in note for note in receipt["limitations"])
    assert any("form submission" in note for note in receipt["limitations"])


def test_scanned_pdf_limitation_uses_the_capture_reason_not_a_predates_claim():
    report, _ = _signed_report()
    report.evidence = {
        "schema_version": 1,
        "captured": False,
        "reason": "The PDF yielded no extractable text (scanned/image-only document).",
    }

    receipt = regulator.build_receipt(report)

    assert not any("predates" in note for note in receipt["limitations"])
    assert any("no extractable text" in note for note in receipt["limitations"])


def test_verifier_passes_when_database_manifest_and_chain_agree(monkeypatch):
    report, _ = _signed_report()
    manifest = _manifest(report)
    monkeypatch.setattr(regulator, "fetch_json_from_gateway", lambda cid: manifest)
    monkeypatch.setattr(regulator, "read_onchain_verdict", lambda company, cid: _chain_record(report))

    result = regulator.verify_report(report)

    assert result["state"] == "verified"
    assert all(check["status"] == "pass" for check in result["checks"])
    assert result["manifest"]["evidence_captured"] is True


def test_verifier_fails_when_manifest_disagrees(monkeypatch):
    report, _ = _signed_report()
    monkeypatch.setattr(regulator, "fetch_json_from_gateway", lambda cid: _manifest(report, score=99))
    monkeypatch.setattr(regulator, "read_onchain_verdict", lambda company, cid: _chain_record(report))

    result = regulator.verify_report(report)

    assert result["state"] == "failed"
    statuses = {check["id"]: check["status"] for check in result["checks"]}
    assert statuses["manifest_content"] == "fail"
    assert statuses["signature"] == "fail"  # the rebuilt manifest message no longer recovers


def test_verifier_warns_when_the_manifest_is_unavailable(monkeypatch):
    report, _ = _signed_report()
    monkeypatch.setattr(regulator, "fetch_json_from_gateway", lambda cid: None)
    monkeypatch.setattr(regulator, "read_onchain_verdict", lambda company, cid: _chain_record(report))

    result = regulator.verify_report(report)

    assert result["state"] == "verified_with_warnings"
    statuses = {check["id"]: check["status"] for check in result["checks"]}
    assert statuses["manifest_available"] == "warn"
    assert statuses["signature"] == "pass"  # database row still verifies


def test_verifier_warns_when_chain_has_no_record(monkeypatch):
    report, _ = _signed_report()
    monkeypatch.setattr(regulator, "fetch_json_from_gateway", lambda cid: _manifest(report))
    monkeypatch.setattr(
        regulator,
        "read_onchain_verdict",
        lambda company, cid: {"available": True, "found": False, "record": None, "reason": "not found"},
    )

    result = regulator.verify_report(report)

    assert result["state"] == "failed"
    assert {c["id"]: c["status"] for c in result["checks"]}["onchain_record"] == "fail"


def test_verifier_warns_when_the_chain_record_has_no_signature(monkeypatch):
    report, _ = _signed_report()
    chain = _chain_record(report)
    chain["record"].pop("signature")
    monkeypatch.setattr(regulator, "fetch_json_from_gateway", lambda cid: _manifest(report))
    monkeypatch.setattr(regulator, "read_onchain_verdict", lambda company, cid: chain)

    result = regulator.verify_report(report)

    assert result["state"] == "verified_with_warnings"
    assert {c["id"]: c["status"] for c in result["checks"]}["onchain_signature"] == "warn"


# --- endpoint behaviour -----------------------------------------------------

@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def _row(db, status="VERIFIED"):
    row = ESGReport(
        company_id="ACME",
        status=status,
        cid="QmDocument",
        provisional_score=70,
        metrics={"ghg_emissions_total": 10.0},
        score_breakdown={"final_score": 70},
        evidence=build_evidence(
            [{"page": 1, "text": "GHG emissions were 10 tCO2e.", "start": 0, "end": 30}],
            {"ghg_emissions_total": 10.0},
        ),
        timestamp=datetime.datetime.utcnow(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_receipt_endpoint_hides_unverified_reports(db):
    row = _row(db, status="AWAITING_AUDIT")
    with pytest.raises(Exception) as exc:
        asyncio.run(regulator_api.get_receipt(row.id, False, db))
    assert getattr(exc.value, "status_code", None) == 404


def test_receipt_download_sets_a_filename(db):
    row = _row(db)
    response = asyncio.run(regulator_api.get_receipt(row.id, True, db))
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    assert f"esg_receipt_{row.id}_ACME.json" in response.headers["content-disposition"]
