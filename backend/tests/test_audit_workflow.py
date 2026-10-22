"""Auditor workflow: corrections, rejection, and the verdict manifest.

The whitepaper's "auditor validates AI results" is more than a yes/no button.
These tests lock in the correction contract (original values preserved, every
change attributed, score recomputed, prepared manifest invalidated) and the
manifest shape that the auditor's signature commits to.
"""

import datetime

import pytest

from app.services import audit_workflow as workflow


class FakeReport:
    id = 7
    company_id = "ACME"
    reporting_period = "FY2024"
    source = "pdf"
    submitted_by = "0xabc"
    timestamp = datetime.datetime(2026, 1, 2, 3, 4, 5)
    cid = "QmDocument"
    extraction_mode = "rag"
    verdict_cid = "QmOldManifest"
    audit_note = None
    corrections = None
    original_metrics = None
    provisional_score = 82
    score_breakdown = {"final_score": 82, "kpis": {}, "pillar_scores": {}}
    metrics = {
        "ghg_emissions_total": 100.0,
        "renewable_energy_pct_consumed": 20.0,
    }


def test_session_wallet_match_is_case_insensitive():
    from app.api.audit import _session_wallet_matches

    assert _session_wallet_matches({"sub": "0xAbCdEf"}, "0xabcdef")
    assert _session_wallet_matches({"sub": "0xabcdef"}, "0xAbCdEf")
    assert not _session_wallet_matches({"sub": "0xabcdef"}, "0x123456")


def test_manifest_captures_the_whole_verdict():
    manifest = workflow.build_verdict_manifest(FakeReport())

    assert manifest["schema_version"] == workflow.MANIFEST_SCHEMA_VERSION
    assert manifest["kind"] == "esg_verdict"
    assert manifest["document"]["cid"] == "QmDocument"
    assert manifest["report"]["company_id"] == "ACME"
    assert manifest["report"]["reporting_period"] == "FY2024"
    assert manifest["score"] == 82
    assert manifest["metrics"]["ghg_emissions_total"] == 100.0
    assert manifest["extraction"]["mode"] == "rag"
    assert manifest["audit_note"] is None


def test_manifest_is_stable_so_repinning_keeps_the_same_cid():
    report = FakeReport()
    assert workflow.build_verdict_manifest(report) == workflow.build_verdict_manifest(report)


def test_manifest_schema_v2_embeds_page_quote_evidence():
    report = FakeReport()
    report.evidence = {
        "schema_version": 1,
        "captured": True,
        "method": "deterministic_page_scan",
        "kpis": {
            "ghg_emissions_total": {
                "page": 42,
                "quote": "Total GHG emissions were 55 tCO2e.",
                "match": "exact",
            }
        },
    }

    manifest = workflow.build_verdict_manifest(report)

    assert manifest["schema_version"] == 2
    assert manifest["evidence"]["captured"] is True
    assert manifest["evidence"]["kpis"]["ghg_emissions_total"]["page"] == 42


def test_manifest_marks_pre_evidence_reports_instead_of_inventing_quotes():
    report = FakeReport()
    report.evidence = None

    manifest = workflow.build_verdict_manifest(report)

    assert manifest["evidence"]["captured"] is False
    assert "not enabled" in manifest["evidence"]["reason"]


def test_correction_preserves_the_original_extraction_and_rescores():
    report = FakeReport()

    breakdown = workflow.apply_corrections(
        report,
        {"ghg_emissions_total": 55.0, "training_hours_total": 1200.0},
        note="Report says 55 tCO2e on p.42; training hours were missed.",
        actor="0xauditor",
    )

    assert report.metrics["ghg_emissions_total"] == 55.0
    assert report.metrics["training_hours_total"] == 1200.0
    # The AI's original output is preserved for comparison.
    assert report.original_metrics == FakeReport.metrics
    # Every change is attributable and explains itself.
    assert len(report.corrections) == 2
    assert report.corrections[0]["key"] == "ghg_emissions_total"
    assert report.corrections[0]["from"] == 100.0
    assert report.corrections[0]["to"] == 55.0
    assert report.corrections[0]["by"] == "0xauditor"
    assert report.corrections[0]["note"].startswith("Report says")
    # Rescored, and the prepared manifest no longer matches the values.
    assert report.provisional_score == breakdown["final_score"]
    assert isinstance(report.provisional_score, int)
    assert report.score_breakdown == breakdown
    assert report.verdict_cid is None
    assert report.reviewed_at is not None


def test_correction_validates_unknown_keys():
    with pytest.raises(workflow.CorrectionError, match="not a KPI"):
        workflow.validate_corrections({"made_up_metric": 1})


def test_correction_rejects_negative_and_non_finite_values():
    with pytest.raises(workflow.CorrectionError, match="non-negative"):
        workflow.validate_corrections({"ghg_emissions_total": -1})
    with pytest.raises(workflow.CorrectionError, match="non-negative"):
        workflow.validate_corrections({"ghg_emissions_total": float("nan")})


def test_correction_rejects_percentages_above_100():
    with pytest.raises(workflow.CorrectionError, match="cannot exceed 100"):
        workflow.validate_corrections({"renewable_energy_pct_consumed": 101})


def test_correction_requires_at_least_one_value():
    with pytest.raises(workflow.CorrectionError, match="At least one"):
        workflow.validate_corrections({})


def test_correction_rejects_non_numeric_values():
    with pytest.raises(workflow.CorrectionError, match="must be a number"):
        workflow.validate_corrections({"ghg_emissions_total": "lots"})
