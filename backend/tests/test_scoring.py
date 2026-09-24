"""Deterministic scoring engine tests (pure — no DB or network required)."""

import pytest

from app.services.kpi_registry import KPIS, PILLAR_WEIGHTS
from app.services.scoring import calculate_score, implied_score

# Path used in the container; on a dev machine the workbook may be absent and
# the engine gracefully falls back to implied-score-only scoring.
WORKBOOK = "/app/esg_benchmarks.xlsx"


def _empty_metrics() -> dict:
    """Metrics for every KPI in the registry, all zero."""
    return {k["key"]: 0.0 for k in KPIS}


def _score(overrides: dict) -> dict:
    metrics = _empty_metrics()
    metrics.update(overrides)
    return calculate_score(metrics, benchmark_xlsx=WORKBOOK)


def test_same_inputs_produce_same_score():
    metrics = {
        "ghg_emissions_total": 30_000,
        "energy_consumption_total": 80_000,
        "water_consumption": 60_000,
        "independent_board_pct": 60,
        "employee_satisfaction_rate": 75,
    }
    assert _score(metrics) == _score(metrics)


def test_lower_emissions_scores_better():
    clean = _score({"ghg_emissions_total": 2_000, "employee_turnover_rate": 4})
    dirty = _score({"ghg_emissions_total": 900_000, "employee_turnover_rate": 60})
    assert clean["final_score"] > dirty["final_score"]


def test_missing_keys_default_to_zero():
    """A metrics dict missing KPIs degrades gracefully: missing -> 0 (never crashes)."""
    result = calculate_score({"ghg_emissions_total": 50_000}, benchmark_xlsx=WORKBOOK)
    assert 0 <= result["final_score"] <= 100
    assert result["kpis"]["ghg_emissions_total"]["value"] == 50_000
    assert result["kpis"]["data_breaches"]["value"] == 0


def test_score_bounds():
    extremes = [
        # Best-case profile: low impacts, high disclosure/positives.
        {
            "ghg_emissions_total": 1_000, "energy_consumption_total": 5_000,
            "water_consumption": 5_000, "waste_produced": 500,
            "renewable_energy_pct_consumed": 80, "waste_recycled_pct": 90,
            "carbon_footprint_reduction_pct": 45,
            "employee_satisfaction_rate": 95, "women_in_leadership_pct": 45,
            "health_insurance_coverage_pct": 95, "employee_turnover_rate": 2,
            "health_safety_incidents": 0, "discrimination_complaints": 0,
            "training_hours_total": 100_000,
            "independent_board_pct": 90, "compliance_audited_pct": 100,
            "whistleblower_policy_pct": 100, "data_breaches": 0,
            "ethical_violations": 0, "governance_policies_implemented": 30,
        },
        # Worst-case profile: everything bad or missing.
        {
            "ghg_emissions_total": 9_000_000, "energy_consumption_total": 9_000_000,
            "water_consumption": 9_000_000, "waste_produced": 9_000_000,
            "employee_turnover_rate": 90, "health_safety_incidents": 200,
            "independent_board_pct": 0, "data_breaches": 50,
            "ethical_violations": 50,
        },
    ]
    for metrics in extremes:
        result = _score(metrics)
        assert 0 <= result["final_score"] <= 100


def test_result_shape():
    result = _score({"ghg_emissions_total": 50_000})
    for key in ("final_score", "implied_final", "industry_index", "kpis",
                "pillar_scores", "benchmark_used", "blend"):
        assert key in result
    assert len(result["kpis"]) == len(KPIS)
    assert set(result["pillar_scores"]) == {"E", "S", "G"}


def test_pillar_weights_sum_to_one():
    """Equal weights within a pillar; pillar totals match E .40 / S .30 / G .30."""
    from app.services.kpi_registry import kpi_weight

    totals = {"E": 0.0, "S": 0.0, "G": 0.0}
    for cfg in KPIS:
        totals[cfg["pillar"]] += kpi_weight(cfg)
    assert totals == pytest.approx(PILLAR_WEIGHTS, abs=1e-3)


def test_implied_score_lower_is_better_curve():
    bins = [(5000, 95), (10000, 85), (float("inf"), 25)]
    assert implied_score(1000, bins, lower_is_better=True) == 95
    assert implied_score(5000, bins, lower_is_better=True) == 95  # boundary inclusive
    assert implied_score(7500, bins, lower_is_better=True) == 85
    assert implied_score(50_000, bins, lower_is_better=True) == 25


def test_implied_score_higher_is_better_curve():
    bins = [(40, 95), (0, 20)]
    assert implied_score(80, bins, lower_is_better=False) == 95
    assert implied_score(10, bins, lower_is_better=False) == 20