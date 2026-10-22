"""Phase 2 comparison: period ordering, trends and peer cohorts.

The comparison is built from persisted reporting periods and verified records
only. These tests use lightweight report objects so the rules are pinned down
without a database or network.
"""

import datetime
from types import SimpleNamespace

from app.services.comparison import (
    build_comparison,
    company_index,
    latest_per_period,
    parse_period,
)


def _report(
    report_id,
    company="ACME",
    period="FY2024",
    score=60,
    metrics=None,
    pillar_scores=None,
    timestamp=None,
    tx="0xabc",
    evidence=None,
    source="pdf",
):
    metrics = metrics or {}
    return SimpleNamespace(
        id=report_id,
        company_id=company,
        reporting_period=period,
        source=source,
        status="VERIFIED",
        provisional_score=score,
        metrics=metrics,
        score_breakdown={
            "final_score": score,
            "implied_final": score - 2,
            "industry_index": score + 3,
            "pillar_scores": pillar_scores or {"E": score, "S": score, "G": score},
            "benchmark_used": True,
            "kpis": {
                key: {
                    "value": value,
                    "implied_score": 50,
                    "pillar": "E",
                    "pillar_percentile": 55,
                    "benchmark": {"n": 100},
                }
                for key, value in metrics.items()
            },
        },
        auditor_address="0xAuditor",
        tx_hash=tx,
        verdict_cid="QmVerdict",
        reviewed_at=timestamp,
        timestamp=timestamp or datetime.datetime(2025, 1, 1),
        evidence=evidence,
    )


def test_parse_period_orders_years_quarters_and_fy_labels():
    assert parse_period("FY2024")[:2] == (2024, 4)
    assert parse_period("Q1 2025")[:2] == (2025, 1)
    assert parse_period("2023")[:2] == (2023, 0)
    assert parse_period("annual report", datetime.datetime(2022, 7, 1))[:2] == (2022, 3)
    assert parse_period("annual report", datetime.datetime(2022, 7, 1))[2] is False
    assert parse_period("annual report")[:3] == (0, 0, False)


def test_latest_per_period_deduplicates_without_losing_the_newest():
    older = _report(1, period="FY2023", score=50, timestamp=datetime.datetime(2024, 1, 1))
    newer_same = _report(2, period="FY2023", score=55, timestamp=datetime.datetime(2024, 6, 1))
    latest = _report(3, period="FY2024", score=70, timestamp=datetime.datetime(2025, 1, 1))

    ordered, excluded = latest_per_period([latest, older, newer_same])

    assert [r.id for r in ordered] == [2, 3]
    assert excluded == 1


def test_build_comparison_reports_score_and_kpi_direction():
    metrics_2023 = {
        "ghg_emissions_total": 100.0,
        "renewable_energy_pct_consumed": 10.0,
    }
    metrics_2024 = {
        "ghg_emissions_total": 50.0,
        "renewable_energy_pct_consumed": 25.0,
    }
    reports = [
        _report(1, period="FY2023", score=55, metrics=metrics_2023, timestamp=datetime.datetime(2024, 1, 1)),
        _report(2, period="FY2024", score=70, metrics=metrics_2024, timestamp=datetime.datetime(2025, 1, 1)),
    ]

    result = build_comparison("ACME", "acme", reports)

    assert result["summary"]["periods_tracked"] == 2
    assert result["summary"]["latest_score"] == 70
    assert result["summary"]["score_change"] == 15
    assert result["summary"]["direction"] == "improved"
    assert [r["reporting_period"] for r in result["periods"]] == ["FY2023", "FY2024"]

    trends = {trend["key"]: trend for trend in result["kpi_trends"]}
    assert trends["ghg_emissions_total"]["direction"] == "improved"  # lower is better
    assert trends["ghg_emissions_total"]["change"] == -50
    assert trends["renewable_energy_pct_consumed"]["direction"] == "improved"
    assert trends["renewable_energy_pct_consumed"]["change"] == 15


def test_peer_cohort_uses_the_same_reporting_period_only():
    own = _report(
        1,
        company="ACME",
        period="FY2024",
        score=70,
        timestamp=datetime.datetime(2025, 1, 1),
    )
    peer_same = _report(
        2,
        company="BETA",
        period="FY2024",
        score=80,
        timestamp=datetime.datetime(2025, 2, 1),
    )
    peer_other_period = _report(
        3,
        company="GAMMA",
        period="FY2023",
        score=99,
        timestamp=datetime.datetime(2024, 2, 1),
    )

    result = build_comparison("ACME", "ACME", [own], [own, peer_same, peer_other_period])

    assert result["peer"]["available"] is True
    assert result["peer"]["cohort_period"] == "FY2024"
    assert result["peer"]["cohort_size"] == 2
    assert result["peer"]["rank"] == 2
    assert [p["company_id"] for p in result["peer"]["peers"]] == ["BETA"]


def test_no_peer_period_is_reported_as_unavailable_not_fabricated():
    own = _report(1, company="ACME", period=None, score=70)
    result = build_comparison("ACME", "ACME", [own], [own])

    assert result["peer"]["available"] is False
    assert "no reporting period" in result["peer"]["reason"]


def test_single_period_is_marked_as_baseline_and_limited():
    own = _report(1, period="FY2024", score=70, timestamp=datetime.datetime(2025, 1, 1))
    result = build_comparison("ACME", "ACME", [own], [own])

    assert result["summary"]["direction"] == "baseline"
    assert any("at least two" in note for note in result["limitations"])
    assert result["periods"][0]["period_known"] is True


def test_form_without_evidence_is_not_described_as_predating_capture():
    own = _report(1, period="FY2024", score=70, source="form")
    result = build_comparison("ACME", "ACME", [own], [own])

    assert any("form submission" in note for note in result["limitations"])
    assert not any("predates" in note for note in result["limitations"])


def test_scanned_pdf_uses_the_capture_reason_instead_of_predating_capture():
    own = _report(
        1,
        period="FY2024",
        score=70,
        evidence={
            "schema_version": 1,
            "captured": False,
            "reason": "The PDF yielded no extractable text (scanned/image-only document).",
        },
    )
    result = build_comparison("ACME", "ACME", [own], [own])

    assert any("no extractable text" in note for note in result["limitations"])
    assert not any("predates" in note for note in result["limitations"])


def test_company_index_lists_one_row_per_company_with_latest_values():
    reports = [
        _report(1, company="ACME", period="FY2023", score=50, timestamp=datetime.datetime(2024, 1, 1)),
        _report(2, company="ACME", period="FY2024", score=70, timestamp=datetime.datetime(2025, 1, 1)),
        _report(3, company="BETA", period="FY2024", score=80, timestamp=datetime.datetime(2025, 2, 1)),
    ]

    rows = company_index(reports)

    assert [row["company_id"] for row in rows] == ["BETA", "ACME"]
    acme = next(row for row in rows if row["company_id"] == "ACME")
    assert acme["verified_reports"] == 2
    assert acme["periods"] == 2
    assert acme["latest_score"] == 70
