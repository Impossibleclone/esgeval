"""
Deterministic Scoring Engine
============================

Compares AI-extracted ESG KPIs against industry benchmarks loaded from
`esg_benchmarks.xlsx` (Refinitiv / LSEG S&P 500 ESG dataset).

Pipeline:
  1. For each AI-extracted KPI, map the physical value to an *implied* 0-100
     quality score using a deterministic, documented piecewise curve.
  2. `implied_final` = weighted average of the implied scores (weights in
     KPI_CONFIG, summing to 1.0).
  3. `industry_index` = percentile rank of `implied_final / 100` against the
     industry cohort's overall ESG SCORE distribution from the workbook.
  4. final score = round(0.7 * implied_final + 0.3 * industry_index).

The 70/30 blend keeps the score anchored in the deterministic KPI curves while
still expressing the report's performance relative to the real industry
distribution. Every step is pure and deterministic: identical inputs always
produce identical scores, which is what makes the result auditable.
"""

import os

import pandas as pd

# Blend weights: deterministic implied quality vs industry-relative index.
IMPLIED_WEIGHT = 0.7
INDUSTRY_WEIGHT = 0.3

# Each KPI maps to a Refinitiv pillar column in the benchmark workbook.
# "bins" define the deterministic piecewise implied-score curve (0-100) for the
# physical values the AI extracts.
KPI_CONFIG = [
    {
        "key": "carbon_emissions",
        "weight": 0.35,
        "benchmark_col": "Emissions Score",
        "lower_is_better": True,
        "bins": [(5000, 95), (10000, 85), (20000, 75), (50000, 60), (100000, 45), (float("inf"), 25)],
    },
    {
        "key": "energy_consumption",
        "weight": 0.25,
        "benchmark_col": "Resource Use Score",
        "lower_is_better": True,
        "bins": [(10000, 95), (25000, 85), (50000, 75), (100000, 60), (200000, 45), (float("inf"), 25)],
    },
    {
        "key": "water_usage",
        "weight": 0.20,
        "benchmark_col": "Resource Use Score",
        "lower_is_better": True,
        "bins": [(10000, 95), (25000, 85), (50000, 70), (100000, 55), (250000, 40), (float("inf"), 20)],
    },
    {
        "key": "board_diversity_percentage",
        "weight": 0.20,
        "benchmark_col": "Workforce /Diversity and Opportunity (Inactive)",
        "lower_is_better": False,
        "bins": [(40, 95), (30, 85), (20, 70), (15, 55), (10, 40), (0, 20)],
    },
]

# Column used for the overall industry-relative index.
OVERALL_SCORE_COL = "ESG SCORE"

_benchmark_stats_cache = None
_benchmark_path_cache = None


def load_benchmarks(benchmark_xlsx: str):
    """Load the industry benchmark workbook once and precompute column stats.

    Returns a dict mapping Refinitiv column name -> stats, or {} if the
    workbook is missing/unreadable (the engine then falls back to the
    implied-score curves only).
    """
    global _benchmark_stats_cache, _benchmark_path_cache
    if _benchmark_stats_cache is not None and _benchmark_path_cache == benchmark_xlsx:
        return _benchmark_stats_cache

    stats = {}
    if not os.path.exists(benchmark_xlsx):
        print(f"Warning: benchmark workbook not found at {benchmark_xlsx}. "
              "Falling back to implied-score-only scoring.")
    else:
        try:
            df = pd.read_excel(benchmark_xlsx)
            for cfg in KPI_CONFIG:
                col = cfg["benchmark_col"]
                if col in df.columns:
                    series = pd.to_numeric(df[col], errors="coerce").dropna()
                    if len(series):
                        stats[col] = {
                            "n": int(len(series)),
                            "mean": round(float(series.mean()), 4),
                            "p25": round(float(series.quantile(0.25)), 4),
                            "p50": round(float(series.median()), 4),
                            "p75": round(float(series.quantile(0.75)), 4),
                            "p90": round(float(series.quantile(0.90)), 4),
                            "_series": series,
                        }
            if OVERALL_SCORE_COL in df.columns:
                series = pd.to_numeric(df[OVERALL_SCORE_COL], errors="coerce").dropna()
                if len(series):
                    stats[OVERALL_SCORE_COL] = {
                        "n": int(len(series)),
                        "mean": round(float(series.mean()), 4),
                        "p25": round(float(series.quantile(0.25)), 4),
                        "p50": round(float(series.median()), 4),
                        "p75": round(float(series.quantile(0.75)), 4),
                        "p90": round(float(series.quantile(0.90)), 4),
                        "_series": series,
                    }
        except Exception as exc:  # defensive - never break the upload
            print(f"Warning: failed to load benchmark workbook: {exc}")

    _benchmark_stats_cache = stats
    _benchmark_path_cache = benchmark_xlsx
    return stats


def implied_score(value: float, bins, lower_is_better: bool = True) -> float:
    """Deterministic piecewise mapping of a physical KPI to a 0-100 quality score.

    `bins` are (threshold, score) pairs sorted in the direction they are tested:
    ascending thresholds for lower-is-better KPIs, descending for higher-is-better.
    """
    value = max(0.0, float(value or 0))
    if lower_is_better:
        for threshold, score in bins:
            if value <= threshold:
                return float(score)
    else:
        for threshold, score in bins:
            if value >= threshold:
                return float(score)
    return float(bins[-1][1])


def percentile_rank(value: float, series) -> float:
    """Fraction (x100) of industry benchmark records strictly below `value`."""
    if series is None or len(series) == 0:
        return float(value)  # no benchmark: keep the implied score as-is
    return float((series < value).mean() * 100.0)


def _bench_line(ref: dict | None) -> dict | None:
    if ref is None:
        return None
    return {
        "n": ref["n"],
        "mean": ref["mean"],
        "p25": ref["p25"],
        "p50": ref["p50"],
        "p75": ref["p75"],
        "p90": ref["p90"],
    }


def calculate_score(metrics: dict, benchmark_xlsx: str = "/app/esg_benchmarks.xlsx") -> dict:
    """
    Deterministic scoring engine entry point.

    Returns {"final_score": int, "implied_final": int, "industry_index": int,
             "kpis": {...}, "benchmark_used": bool}
    """
    bench_stats = load_benchmarks(benchmark_xlsx)
    benchmark_used = bool(bench_stats)

    # 1. Per-KPI implied quality scores + pillar percentile context.
    kpi_scores = {}
    implied_total = 0.0
    used_weight = 0.0

    for cfg in KPI_CONFIG:
        key = cfg["key"]
        weight = cfg["weight"]
        value = float(metrics.get(key, 0) or 0)

        impl = implied_score(value, cfg["bins"], lower_is_better=cfg["lower_is_better"])
        ref = bench_stats.get(cfg["benchmark_col"])
        if ref is not None:
            pillar_percentile = round(percentile_rank(impl / 100.0, ref["_series"]))
        else:
            pillar_percentile = None

        kpi_scores[key] = {
            "value": value,
            "implied_score": round(impl),
            "weight": weight,
            "benchmark_column": cfg["benchmark_col"],
            "pillar_percentile": pillar_percentile,
            "benchmark": _bench_line(ref),
        }
        implied_total += weight * impl
        used_weight += weight

    implied_final = 0 if used_weight == 0 else round(implied_total / used_weight)

    # 3. Industry-relative index (percentile against the cohort's ESG SCORE).
    overall = bench_stats.get(OVERALL_SCORE_COL)
    if overall is not None:
        industry_index = round(percentile_rank(implied_final / 100.0, overall["_series"]))
    else:
        industry_index = implied_final

    # 4. Final blend (deterministic).
    final = round(IMPLIED_WEIGHT * implied_final + INDUSTRY_WEIGHT * industry_index)
    final = max(0, min(100, final))

    return {
        "final_score": final,
        "implied_final": implied_final,
        "industry_index": industry_index,
        "kpis": kpi_scores,
        "benchmark_used": benchmark_used,
        "blend": {"implied_weight": IMPLIED_WEIGHT, "industry_weight": INDUSTRY_WEIGHT},
    }