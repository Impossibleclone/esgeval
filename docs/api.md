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

## Authentication & RBAC (Phase 6)

See [auth.md](auth.md) for the full model. Public GET endpoints stay
anonymous; mutating endpoints require a Bearer JWT minted by `/auth/verify`.

### `POST /auth/nonce`

Body: `{ "address": "0x…" }` → issues a one-time challenge.

```json
{
  "nonce": "4a4762c7f4138f9d",
  "message": "ESG Eval — Authentication\nNonce: 4a4762c7f4138f9d",
  "expires_at": "2026-09-30T14:05:00",
  "address": "0x…"
}
```

The message is signed verbatim by MetaMask (`signMessage`).

### `POST /auth/verify`

Body: `{ "address": "0x…", "signature": "0x…" }`. Recovered signer must match
the address and an active nonce (401 otherwise). Returns the session token
and the resolved role.

```json
{
  "token": "eyJ…",
  "wallet": "0x…",
  "role": "auditor",
  "is_auditor": true,
  "is_admin": false,
  "expires_at": "2026-10-01T02:04:00"
}
```

### `GET /auth/me`

Requires auth. Returns the token's `{ wallet, role, is_auditor, is_admin }`.

### `GET /auditors` · `POST /auditors` · `DELETE /auditors/{address}`

- `GET` — allowlisted oracles (auditor/admin). Returns
  `{ count, auditors: [{ id, address, label, added_by, created_at }] }`.
- `POST` — admin adds `{ "address": "0x…", "label": "…" }`; 409 if already
  allowlisted.
- `DELETE` — admin removes; 404 if not present.

## Reports

### `POST /report` — PDF upload

`multipart/form-data` with `company_id` (text) and `file` (PDF).
**Requires auth** (Bearer session token); the submitter is recorded as
`submitted_by`.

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
  "extraction_mode": "rag",
  "submitted_by": "0x…"
}
```

`extraction_mode` is `single_pass` | `rag` | `rag+fallback` — extraction
provenance for the audit trail.

### `GET /reports?status=AWAITING_AUDIT`

List reports in a given status. Each item: `id, company_id, cid, source,
status, provisional_score, metrics, score_breakdown, auditor_address, tx_hash,
contract_address, submitted_by, extraction_mode, timestamp`.

### `GET /report/{report_id}`

Single report (404 if unknown) with the same shape as the listing items.

## Form submissions

### `POST /submit_form`

Structured KPI entry (SME path, no PDF). Body is the registry-shaped
`FormSubmission` (company_id, reporting_period, metrics). Partial payloads are
accepted (missing KPIs → 0.0); invalid values → 422. JSON is pinned to IPFS,
scored by the same engine, and queued identically to PDF uploads.
**Requires auth**; the payload and DB row record `submitted_by`.

Response mirrors the PDF upload (including `source: "form"`, `cid`,
`provisional_score`, `metrics`, `score_breakdown`, `report_id`,
`extraction_mode: "single_pass"`, `submitted_by`, `submitted_at`).

## Audit

### `POST /audit/approve`

Body: `{ "report_id": int, "auditor_address": "0x...", "signature": "0x..." }`.
**Requires the `auditor` role** — and the session wallet must equal
`auditor_address` (403 otherwise).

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