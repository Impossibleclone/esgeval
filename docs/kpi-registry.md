# KPI Registry & Scoring

`backend/app/services/kpi_registry.py` is the **single source of truth** for the
39 ESG KPIs the system extracts, scores and displays.

## What it drives

| Consumer | How |
|---|---|
| LLM extraction schema | `backend/app/schemas.py` builds `ESGMetrics` from the registry — structured output is constrained to exactly these keys |
| Scoring engine | `backend/app/services/scoring.py` reads each KPI's `bins` and `lower_is_better` |
| `GET /kpis` API | serializes the registry (count, weights, per-KPI metadata) |
| RAG query bank | `rag.kpi_queries()` builds one retrieval query per KPI from label + unit + description |
| Frontend | a static snapshot (`frontend/src/data/kpis.js`) drives the upload/form/audit entry UX; the **KPI Registry page** (`/kpis` route) renders the live `GET /kpis` response so the app always reflects the registry |

Add or edit a KPI in the registry and every layer follows — no hand-written
schema drift.

## KPI entry shape

```python
{
    "key": "ghg_emissions_total",   # machine id, also the JSON key in DB metrics
    "label": "GHG Emissions (Total)",  # human-readable
    "unit": "tCO₂e",                  # display unit ("%" for percentages)
    "pillar": "E",                    # "E" | "S" | "G"
    "description": "Total greenhouse gas emissions in CO2 equivalent over the period",
    "value_type": "abs",              # abs | pct (0-100) | cnt
    "lower_is_better": True,          # smaller physical value → higher implied score
    "benchmark_col": "Emissions Score",   # optional LSEG workbook column
    "bins": [(5000, 95), (10000, 85), ...],  # deterministic (threshold, implied_score)
}
```

## Pillars & weights

- **E — Environmental (40%)**
- **S — Social (30%)**
- **G — Governance (30%)**

## Deterministic scoring

`calculate_score(metrics, benchmark_xlsx)` in `backend/app/services/scoring.py`:

1. Each KPI value maps to an **implied score 0–100** via its piecewise `bins`.
   Bins have a fixed order per `lower_is_better` (ascending thresholds for
   L-I-B KPIs, descending otherwise), so scoring is a pure function of the value.
   Missing/zero values score 0.
2. **Pillar scores** are weighted averages of the implied scores within each
   pillar (E/S/G); missing pillars are `None`.
3. **Industry index**: the implied total is percentile-ranked against the
   benchmark cohort's overall ESG-score distribution
   (percentile * 100, from `esg_benchmarks.xlsx`).
4. **Final score** = `max(0, min(100, round(0.7 * implied_final + 0.3 * industry_index)))`.

Because scoring never calls an LLM, **the same values always produce the same
score** — this is what makes the audit trail trustworthy. If the workbook is
missing, the engine degrades to the implied-score curves only
(`benchmark_used: false`).

`calculate_score` returns:

```json
{
  "final_score": 67,
  "implied_final": 63,
  "industry_index": 76,
  "pillar_scores": { "E": 62, "S": 71, "G": 68 },
  "benchmark_used": true,
  "blend": { "implied_weight": 0.7, "industry_weight": 0.3 },
  "kpis": {
    "ghg_emissions_total": {
      "value": 348000.0, "implied_score": 45, "weight": 1.0, "pillar": "E",
      "benchmark_column": "Emissions Score", "pillar_percentile": 82,
      "benchmark": { "n": 469, "mean": 52.3, "p25": 38.0, "p50": 52.0, "p75": 67.0, "p90": 78.0 }
    },
    "...": "..."
  }
}
```

## API shape

`GET /kpis` returns:

```json
{
  "count": 39,
  "pillar_weights": { "E": 0.40, "S": 0.30, "G": 0.30 },
  "kpis": [ { "key", "label", "unit", "pillar", "value_type" }, ... ]
}
```

## Tests

- `backend/tests/test_scoring.py` — deterministic score/implied-score behaviour.
- `backend/tests/test_api_smoke.py` — `/kpis` returns 39 KPIs across E/S/G.
- `backend/tests/test_rag.py` — `kpi_queries()` covers all 39 KPIs.