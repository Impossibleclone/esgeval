"""Deterministic scoring engine tests (pure — no DB or network required)."""

from app.services.scoring import calculate_score, implied_score

# Path used in the container; on a dev machine the workbook may be absent and
# the engine gracefully falls back to implied-score-only scoring.
WORKBOOK = "/app/esg_benchmarks.xlsx"


def _score(metrics: dict) -> dict:
    return calculate_score(metrics, benchmark_xlsx=WORKBOOK)


def test_same_inputs_produce_same_score():
    metrics = {
        "carbon_emissions": 30_000,
        "energy_consumption": 80_000,
        "water_usage": 60_000,
        "board_diversity_percentage": 35,
    }
    assert _score(metrics) == _score(metrics)


def test_lower_emissions_scores_better():
    clean = _score({
        "carbon_emissions": 2_000,
        "energy_consumption": 8_000,
        "water_usage": 8_000,
        "board_diversity_percentage": 45,
    })
    dirty = _score({
        "carbon_emissions": 900_000,
        "energy_consumption": 900_000,
        "water_usage": 900_000,
        "board_diversity_percentage": 5,
    })
    assert clean["final_score"] > dirty["final_score"]


def test_score_bounds():
    extremes = [
        {"carbon_emissions": 0, "energy_consumption": 0, "water_usage": 0, "board_diversity_percentage": 100},
        {"carbon_emissions": 1_000_000, "energy_consumption": 1_000_000, "water_usage": 1_000_000, "board_diversity_percentage": 0},
    ]
    for metrics in extremes:
        result = _score(metrics)
        assert 0 <= result["final_score"] <= 100


def test_result_shape():
    result = _score({
        "carbon_emissions": 50_000,
        "energy_consumption": 90_000,
        "water_usage": 70_000,
        "board_diversity_percentage": 30,
    })
    for key in ("final_score", "implied_final", "industry_index", "kpis", "benchmark_used"):
        assert key in result
    assert set(result["kpis"]) == {
        "carbon_emissions",
        "energy_consumption",
        "water_usage",
        "board_diversity_percentage",
    }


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