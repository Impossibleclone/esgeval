"""
Deterministic Scoring Engine
============================

Compares AI-extracted ESG KPIs (the full 39-KPI E/S/G registry) against
industry benchmarks loaded from `esg_benchmarks.xlsx` (Refinitiv / LSEG
S&P 500 ESG dataset).

Pipeline:
  1. For each extracted KPI, map the physical value to an *implied* 0-100
     quality score using a deterministic, documented piecewise curve.
  2. `implied_final` = weighted average of the implied scores. Pillars carry
     fixed weights (E 40% / S 30% / G 30%) and KPIs are weighted equally
     within their pillar (see kpi_registry.kpi_weight).
  3. `pct_rank` = percentile rank of `implied_final / 100` against the
     industry cohort's overall ESG SCORE distribution from the workbook.
  4. final score = round(0.7 * implied_final + 0.3 * pct_rank).

The 70/30 blend keeps the score anchored in the deterministic KPI curves while
still expressing the report's performance relative to the real industry
distribution. Every step is pure and deterministic: identical inputs always
produce identical scores, which is what makes the result auditable.
"""

import os

import pandas as pd

from app.services.kpi_registry import KPIS, kpi_weight

# Blend weights: deterministic implied quality vs industry-relative index.
IMPLIED_WEIGHT = 0.7
INDUSTRY_WEIGHT = 0.3

# KPI configuration derived from the registry (single source of truth).
KPI_CONFIG = [
    {
        "key": k["key"],
        "weight": kpi_weight(k),
        "pillar": k["pillar"],
        "benchmark_col": k["benchmark_col"],
        "lower_is_better": k["lower_is_better"],
        "bins": k["bins"],
    }
    for k in KPIS
]

# Public/ADR overview column used for the industry-relative index.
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
                if col and col in df.columns:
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

    Returns {"final_score": int, "implied_final": int, "pct_rank": int,
             "kpis": {...}, "pillar_scores": {...}, "benchmark_used": bool}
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
        ref = bench_stats.get(cfg["benchmark_col"]) if cfg["benchmark_col"] else None
        if ref is not None:
            pillar_percentile = round(percentile_rank(impl / 100.0, ref["_series"]))
        else:
            pillar_percentile = None

        kpi_scores[key] = {
            "value": value,
            "implied_score": round(impl),
            "weight": weight,
            "pillar": cfg["pillar"],
            "benchmark_column": cfg["benchmark_col"],
            "pillar_percentile": pillar_percentile,
            "benchmark": _bench_line(ref),
        }
        implied_total += weight * impl
        used_weight += weight

    implied_final = 0 if used_weight == 0 else round(implied_total / used_weight)

    # 2. Per-pillar weighted averages (same implied scale, for the dashboard).
    pillar_scores = {}
    for pillar in ("E", "S", "G"):
        pillar_kpis = [v for k, v in kpi_scores.items() if v["pillar"] == pillar]
        if pillar_kpis:
            total_w = sum(v["weight"] for v in pillar_kpis)
            pillar_scores[pillar] = round(
                sum(v["weight"] * v["implied_score"] for v in pillar_kpis) / total_w
            )
        else:
            pillar_scores[pillar] = None

    # 3. Industry-relative percentile (against the cohort's ESG SCORE).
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
        "pillar_scores": pillar_scores,
        "benchmark_used": benchmark_used,
        "blend": {"implied_weight": IMPLIED_WEIGHT, "industry_weight": INDUSTRY_WEIGHT},
    }