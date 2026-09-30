# API Reference

Base URL: `http://localhost:8000`. All routes are under the FastAPI app in
`backend/app/api/`. Response contracts are stable; new fields are additive only
(the frontend consumes the documented keys).

## System

### `GET /health`

Current capability flags.

```json
{
  "status": "ok",
  "db": "connected",
  "chain_configured": false,
  "pinata_configured": true,
  "groq_configured": true
}
```

### `GET /`

```json
{ "status": "ok", "message": "ESG Eval Backend Running" }
```

## KPI registry

### `GET /kpis`

```json
{
  "count": 39,
  "pillar_weights": { "E": 0.40, "S": 0.30, "G": 0.30 },
  "kpis": [ { "key": "ghg_emissions_total", "label": "GHG Emissions (Total)",
              "unit": "tCO₂e", "pillar": "E", "value_type": "abs" } ]
}
```

## Reports

### `POST /report` — PDF upload

`multipart/form-data` with `company_id` (text) and `file` (PDF).

Pipeline: Pinata pin → PyMuPDF text → KPI extraction (single-pass or RAG based
on document size, see [extraction-pipeline.md](extraction-pipeline.md)) →
deterministic scoring → `esg_reports` row with `status=AWAITING_AUDIT`.

```json
{
  "message": "Report processed successfully",
  "cid": "Qm...",
  "provisional_score": 67,
  "metrics": { "ghg_emissions_total": 348000.0, "...": 0.0 },
  "score_breakdown": {
    "final_score": 67, "implied_final": 63, "industry_index": 76,
    "pillar_scores": { "E": 62, "S": 71, "G": 68 },
    "benchmark_used": true,
    "blend": { "implied_weight": 0.7, "industry_weight": 0.3 },
    "kpis": { "ghg_emissions_total": { "value": 348000.0, "implied_score": 45, "..." : "..." } }
  },
  "report_id": 9,
  "extraction_mode": "rag"
}
```

`extraction_mode` is `single_pass` | `rag` | `rag+fallback` — extraction
provenance for the audit trail.

### `GET /reports?status=AWAITING_AUDIT`

List reports in a given status. Each item: `id, company_id, cid, source,
status, provisional_score, metrics, score_breakdown, auditor_address, tx_hash,
contract_address, timestamp`.

### `GET /report/{report_id}`

Single report (404 if unknown) with the same shape as the listing items.

## Form submissions

### `POST /submit_form`

Structured KPI entry (SME path, no PDF). Body is the registry-shaped
`FormSubmission` (company_id, reporting_period, metrics). Partial payloads are
accepted (missing KPIs → 0.0); invalid values → 422. JSON is pinned to IPFS,
scored by the same engine, and queued identically to PDF uploads.

Response mirrors the PDF upload (including `source: "form"`, `cid`,
`provisional_score`, `metrics`, `score_breakdown`, `report_id`, `submitted_at`).

## Audit

### `POST /audit/approve`

Body: `{ "report_id": int, "auditor_address": "0x...", "signature": "0x..." }`.

Verifies the EIP-191 signature recovers to the claimed auditor address (401 on
mismatch; 404 unknown report; 400 if not `AWAITING_AUDIT`), commits the verdict
to `ESGRegistry.sol`, and marks the report `VERIFIED` with `tx_hash` +
`contract_address`.

```json
{
  "message": "Report verified successfully",
  "report_id": 9,
  "status": "VERIFIED",
  "auditor": "0x...",
  "tx_hash": "0x...",
  "contract_address": "0x...",
  "onchain": true
}
```

## History

### `GET /history/{company_id}`

Verified records for a company — reads the blockchain via Alchemy first, falls
back to the database when the chain is not configured. Returns
`{ company_id, source: "blockchain" | "database", records: [...] }`.