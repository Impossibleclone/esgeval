"""Unverified submissions must not be readable without a session.

Only *verified* history is public (``/history``); a company's report that is
still in review is confidential to the submitter, the auditors and the
admins. These tests exercise the gate before any database query runs.
"""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_report_list_requires_authentication():
    assert client.get("/reports").status_code == 401


def test_report_detail_requires_authentication():
    assert client.get("/report/1").status_code == 401


def test_verdict_prepare_requires_authentication():
    assert client.post("/audit/prepare/1").status_code == 401


def test_rejection_requires_authentication():
    res = client.post(
        "/audit/reject",
        json={"report_id": 1, "reason": "The file is unreadable."},
    )
    assert res.status_code == 401


def test_correction_requires_authentication():
    res = client.post(
        "/audit/correct",
        json={
            "report_id": 1,
            "corrections": {"ghg_emissions_total": 5},
            "note": "Typo in the extraction.",
        },
    )
    assert res.status_code == 401


def test_approval_requires_a_manifest_cid_even_before_auth_checks():
    # A signature without the manifest is not a valid approval payload. The
    # gate may fire as auth (401) or body validation (422) depending on the
    # dependency order; either way it must never reach the handler.
    res = client.post(
        "/audit/approve",
        json={"report_id": 1, "auditor_address": "0xabc", "signature": "0x123"},
    )
    assert res.status_code in (401, 422)
