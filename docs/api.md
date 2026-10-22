# API Reference

Base URL: `http://localhost:8000`. All routes are under the FastAPI app in
`backend/app/api/`. Response contracts are stable; new fields are additive only
(the frontend consumes the documented keys).

## System

Errors follow one contract, so the frontend can always render something a
human can read:

| Situation | Response |
|---|---|
| Validation error (422) | `{"detail": "count: Input should be a valid integer"}` — one readable sentence, not FastAPI's object list |
| Unhandled server error (500) | `{"detail": "Internal server error. The failure was logged server-side."}` — the traceback is logged, never returned |
| Report too large (413) | `{"detail": "That report is 51.0 MB — the limit is 50 MB. Split it or compress it and try again."}` — enforced by `MAX_UPLOAD_MB` (default 50) |
| Same file approved twice (409) | `{"detail": "This exact document is already anchored on-chain (each CID can be logged once). Upload a revised version, or find the existing record in the public ledger."}` — checked before the auditor signs, and enforced again by the contract at commit |
| Gas wallet underfunded (502) | `{"detail": "The oracle gas wallet 0x… is underfunded: this transaction needs at most N MATIC and the wallet holds M. Top it up on Polygon Amoy and retry."}` — the fee plan never sends a transaction the node will reject for insufficient funds |
| Upstream provider failure (502) | a clean, actionable message (e.g. "Chain commit failed. Check the Alchemy RPC URL…"); the provider's own body, and any URL (which carries the API key), is redacted before it is logged or returned |

### `GET /health`

Current capability flags.

```json
{
  "status": "ok",
  "db": "connected",
  "chain_configured": true,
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

See [auth.md](auth.md) for the full model. Mutating endpoints require a Bearer
JWT minted by `/auth/verify` (wallet) or `/auth/login` (username + password).
The verified public ledger (`/history`) stays anonymous; **unverified company
data does not** — `/reports` and `/report/{id}` require a session, and
participants only see their own submissions.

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

### `POST /auth/register` · `POST /auth/login`

Username + password identities (non-signing users).

- `POST /auth/register` — body `{ "username": "…", "password": "…", "email": "…" }`
  (email optional). Creates a **participant** account and signs in. 400 on a
  duplicate username or a policy violation; 403 when
  `REGISTRATION_ENABLED=false` or `PASSWORD_AUTH_ENABLED=false`.
- `POST /auth/login` — body `{ "username": "…", "password": "…" }`. 401 on bad
  credentials, a deactivated account, or a lockout (the message states the
  remaining lockout minutes).

```json
{
  "token": "eyJ…",
  "username": "alice",
  "wallet": null,
  "role": "participant",
  "auth_type": "password",
  "is_admin": false,
  "is_auditor": false
}
```

Password accounts may hold `participant` or `admin` only — `auditor` is
refused with 400 (approval needs a wallet signature).

### `GET /auth/me`

Requires auth. Returns the identity and role of the session:

```json
{
  "wallet": null,
  "username": "alice",
  "auth_type": "password",
  "role": "admin",
  "is_auditor": true,
  "is_admin": true
}
```

For a wallet session `wallet` holds the address and `username` is `null`.

### `GET /users` · `POST /users` · `PATCH /users/{id}` · `POST /users/{id}/password`

Account administration.

- `GET /users` — `{ count, users: [{ id, username, email, role, is_active,
  created_by, created_at, last_login_at, locked }] }`. Password hashes are
  never returned. Auditors may read the list (emails are stripped for them —
  `email: null`); every write stays admin-only.
- `POST /users` — **admin only**. Body `{ "username", "password", "email"?,
  "role"? }` (role `participant` | `admin`). 400 on a duplicate username, a
  policy violation, or the `auditor` role.
- `PATCH /users/{id}` — **admin only**. Body `{ "role"?, "is_active"? }`. 409
  when the change would demote or deactivate the **last** administrator.
- `POST /users/{id}/password` — **admin only**. Body `{ "new_password": "…" }`.
  Also clears any lockout.

## History

### `GET /history`

The **public index** of verified records, newest first. Anyone can browse what
has been published without already knowing a company id.

```json
{
  "count": 2,
  "limit": 25,
  "records": [
    {
      "id": 29,
      "company_id": "SAMPLE-COMPANY",
      "cid": "QmZNZvNmBx6Wcq…",
      "provisional_score": 67,
      "auditor_address": "0x98d825e5…",
      "tx_hash": "0x865b3d6a…9d20",
      "contract_address": "0x273e78A5…c1358",
      "timestamp": "2026-10-22T10:33:18",
      "verified_at": "2026-10-22T10:35:00",
      "source": "pdf",
      "onchain": true,
      "reporting_period": "FY2024",
      "verdict_cid": "QmVerdict…",
      "evidence_captured": true
    }
  ]
}
```

`limit` defaults to 25 (max 200). The index itself comes from the database —
the contract stores history per company and has no "list everything" view —
but every row carries its transaction hash, so each entry is independently
verifiable on-chain. `verdict_cid` (when present) points at the IPFS-pinned
verdict manifest described under [Audit](#audit). `id` is the database report
id used by `/receipt/{id}` and `/verify/{id}`; `verified_at` is the auditor
approval time; `evidence_captured` is false on records ingested before the
Phase 3 evidence workflow.

### `GET /history/{company_id}`

Every verified record for one company. The lookup is **case-insensitive**: the
id is resolved against the database first and the canonical spelling is what
the chain is queried with (the contract keys its history by exact string).

```json
{
  "company_id": "SAMPLE-COMPANY",
  "queried_as": "sample-company",
  "source": "blockchain",
  "records": [ … ]
}
```

`source` is `blockchain` when the contract was read, `database` when the
service fell back to the verified rows. Chain records are enriched **by CID**
from the database with `id`, `tx_hash`, `source`, `reporting_period`,
`verdict_cid`, `metrics`, `evidence_captured` and `verified_at`; the chain stays
authoritative for score, CID, auditor and timestamp.

## IPFS

### `GET /ipfs/{cid}`

Redirects (307) to the configured IPFS gateway for a pinned CID, so a CID
anywhere in the app is one click away and the gateway URL lives in exactly one
place (the backend config, `PINATA_GATEWAY_URL`).

### `GET /ipfs/{cid}/status` · `POST /ipfs/{cid}/repin`

Pin health. A pin can be dropped (deleted in the provider's dashboard, or
expired by a policy) while the verdict pointing at it stays on-chain — because
a CID **is** the hash of the content, re-pinning the same bytes returns the
*same* CID, so the on-chain pointer survives.

- `GET …/status` → `{ cid, resolvable, size, gateway_url }`
- `POST …/repin` (admin) → fetches the content back from the gateway and
  re-pins it; 409 if the content is gone or the CID no longer matches.

## Governance

### `GET /auditors` · `POST /auditors` · `DELETE /auditors/{address}`

- `GET` — allowlisted oracles (auditor/admin). Returns
  `{ count, auditors: [{ id, address, label, added_by, created_at }] }`.
- `POST` — admin adds `{ "address": "0x…", "label": "…" }`; 409 if already
  allowlisted.
- `DELETE` — admin removes; 404 if not present.

### `GET /admins` · `POST /admins` · `DELETE /admins/{address}`

Runtime admin management — grants the `admin` role without editing
`ADMIN_ADDRESSES` (which remains the bootstrap source of trust).

- `GET` — admin wallets (auditor/admin). Returns
  `{ count, admins: [{ address, source: "bootstrap" | "runtime", added_by,
  created_at }] }`. Bootstrap (env) entries come first and have no provenance
  columns.
- `POST` — admin grants `{ "address": "0x…" }` (409 duplicate / already
  bootstrapped).
- `DELETE` — admin revokes a **runtime** admin only; bootstrap env admins are
  not removable (409). Removing the last admin when no env fallback exists is
  refused (409).

## System status

### `GET /system/status`

**Requires admin.** Read-only operational picture for the Status page: DB
connectivity, integration flags (IPFS/AI/chain), benchmark workbook presence,
auth hardening flags and live DB counts. Secrets are never returned, only
whether each capability is configured.

## Reports

### `POST /report` — PDF upload

`multipart/form-data` with `company_id` (text), `file` (PDF) and optional
`reporting_period` (e.g. `FY2024`, `Q1 2025`). **Requires auth** (Bearer
session token); the submitter is recorded as `submitted_by`.

Pipeline: Pinata pin → PyMuPDF **page-aware** text (page boundaries are kept for evidence; the flat text seen by extraction/RAG is unchanged) → KPI extraction (single-pass or RAG based on document size, see [extraction-pipeline.md](extraction-pipeline.md)) → deterministic page/quote **evidence capture** → deterministic scoring → `esg_reports` row with `status=AWAITING_AUDIT`.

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
  "submitted_by": "0x…",
  "reporting_period": "FY2024",
  "evidence_captured": true,
  "evidence_kpis": 12
}
```

`extraction_mode` is `single_pass` | `rag` | `rag+fallback` — extraction
provenance for the audit trail. `reporting_period` is persisted (and included
in the verdict manifest) so history can be compared period over period.
`evidence_captured` / `evidence_kpis` summarise the deterministic source
locator: for each non-zero KPI it records the PDF page, a quoted sentence and
whether the extracted value was found verbatim. A zero is treated as the
extraction default for "not stated" and is not given a citation. KPIs with no
defensible match are listed as `unmatched` rather than guessed at.

### `GET /reports?status=AWAITING_AUDIT&mine=false`

List reports, **newest first**. **Requires auth.** Participants only ever see
their own submissions; auditors and admins see the whole pipeline. The public
ledger is `/history` and only contains verified records.

Parameters:

- `status` — pipeline stage filter: `PENDING` | `AWAITING_AUDIT` | `VERIFIED` |
  `REJECTED`, or `ALL` for every record (default `AWAITING_AUDIT`).
- `mine` — `true` narrows to the authenticated wallet's own submissions.
  Participants are scoped to their own records regardless of this flag.

Each item: `id, company_id, cid, source, status, provisional_score, metrics,
score_breakdown, auditor_address, tx_hash, contract_address, submitted_by,
extraction_mode, reporting_period, verdict_cid, audit_note, original_metrics,
corrections, reviewed_at, timestamp, evidence, evidence_captured`.
`evidence` is `null` on rows ingested before evidence capture; the API marks
those records with `evidence_captured: false` instead of back-filling citations.

### `GET /report/{report_id}`

Single report (404 if unknown) with the same shape as the listing items.
**Requires auth.** A report still in review is visible only to its submitter,
auditors and admins (403 otherwise); verified reports are readable by any
signed-in user.

## Form submissions

### `POST /submit_form`

Structured KPI entry (SME path, no PDF). Body is the registry-shaped
`FormSubmission` (company_id, reporting_period, metrics). Partial payloads are
accepted (missing KPIs → 0.0); invalid values → 422. JSON is pinned to IPFS,
scored by the same engine, and queued identically to PDF uploads. The
`reporting_period` is persisted on the report as well as pinned, so it is
available to the ledger and the verdict manifest.
**Requires auth**; the payload and DB row record `submitted_by`.

Response mirrors the PDF upload (including `source: "form"`, `cid`,
`provisional_score`, `metrics`, `score_breakdown`, `report_id`,
`extraction_mode: "single_pass"`, `submitted_by`, `reporting_period`,
`submitted_at`). A form has no source document, so it carries
`evidence_captured: false` with an explicit reason; it is not given invented
page/quote citations.

## Audit

Approval is the last step, not the only one. All four actions require the
`auditor` role **and a wallet session** (a password-only session cannot sign).
A report is editable only while `AWAITING_AUDIT`; any correction clears a
previously prepared manifest, so an auditor can never sign a verdict that no
longer matches the values.

### `POST /audit/prepare/{report_id}`

Pins the **verdict manifest** to IPFS and returns the exact message to sign.
It first checks that the document is still retrievable and has not already
been anchored on-chain (409 — the contract deduplicates by CID, so a duplicate
is caught before a signature is wasted).

```json
{
  "report_id": 31,
  "manifest_cid": "QmVerdict…",
  "message": "ESG Audit Approval\nReport ID: 31\nCompany: ACME\nScore: 69\nCID: QmDocument…\nVerdict: QmVerdict…",
  "company_id": "ACME",
  "score": 69,
  "cid": "QmDocument…",
  "reporting_period": "FY2024"
}
```

The manifest is stable JSON — re-preparing unchanged values returns the same
CID — containing:

- report id, company, reporting period, source, submitter and submission time;
- the document CID and extraction provenance (mode + model);
- the final metrics, the **original AI metrics**, every correction
  (`key`, `from`, `to`, `note`, `by`, `at`) and the latest audit note;
- the score and the full deterministic score breakdown;
- **schema v2**: the per-KPI page/quote evidence captured at ingestion. A
  report ingested before evidence capture carries an explicit
  `{ captured: false, reason: … }` marker instead of reconstructed citations.

Schema-v1 manifests already pinned to IPFS remain valid and verifiable; the
receipt/verification APIs flag their missing evidence as a warning, not as
tampering.

Because the signed message ends with `Verdict: {manifest_cid}`, the signature
stored on-chain commits to the whole explanation, not only the score.

### `POST /audit/correct`

Body: `{ "report_id": int, "corrections": { "kpi_key": 123.4 }, "note": "why" }`.

Validates keys against the 39-KPI registry, rejects negative/non-finite values
and percentages > 100 (422), snapshots the original extraction on the first
correction, recomputes the deterministic score, appends an attributed
correction entry, and clears `verdict_cid`. `note` is required (5–1000 chars).

### `POST /audit/reject`

Body: `{ "report_id": int, "reason": "…" }`. Sets `status=REJECTED`, records
`audit_note`, `auditor_address` and `reviewed_at`. Nothing is written on-chain
(nothing was attested yet); the submitter can fix the document and submit
again. `REJECTED` is terminal for that row.

### `POST /audit/approve`

Body:

```json
{
  "report_id": 31,
  "auditor_address": "0x…",
  "signature": "0x…",
  "manifest_cid": "QmVerdict…"
}
```

The session wallet must match `auditor_address` (case-insensitive; 403
otherwise). Approval fails fast when:

- the report is not `AWAITING_AUDIT` (409);
- no verdict was prepared (409);
- `manifest_cid` does not match the current prepared manifest (409 — values
  changed after prepare);
- the document is no longer retrievable (409);
- the exact CID is already on-chain (409);
- the EIP-191 signature does not recover to `auditor_address` (401).

It then commits `{company, score, document CID, auditor, signature}` to
`ESGRegistry.sol` and marks the row `VERIFIED` with `tx_hash` and
`contract_address`.

```json
{
  "message": "Report verified successfully",
  "report_id": 31,
  "status": "VERIFIED",
  "auditor": "0x…",
  "tx_hash": "0x…",
  "contract_address": "0x…",
  "verdict_cid": "QmVerdict…",
  "onchain": true
}
```

### Verifying a verdict from chain + IPFS

The chain stores the score, document CID, auditor and signature; the signature
is over the message above. Given the manifest CID (from the ledger/API), any
third party can:

1. fetch the manifest from IPFS (`GET /ipfs/{verdict_cid}`);
2. rebuild `ESG Audit Approval` using `manifest.report.id`, the on-chain
   company, score and document CID, and `Verdict: {manifest_cid}`;
3. recover the signer from the on-chain signature and compare it with the
   on-chain auditor; and
4. compare the manifest's score, document CID and company with the chain record.

Steps 2–4 require no database trust — the report id is inside the manifest.
The contract's `Report` struct is unchanged: the manifest CID travels through
the signature instead of a new storage field.

The same checks are available as a public API — `GET /verify/{report_id}` —
which compares the database row, IPFS manifest and contract record and returns
one check per property. It distinguishes:

- `pass` — the sources agree;
- `warn` — something is unavailable or predates the workflow (for example an
  RPC outage or a v1 manifest without evidence);
- `fail` — the sources disagree.

A gateway/RPC outage must never be presented as tampering. `GET
/receipt/{report_id}` returns the downloadable receipt described under
[Regulator tools](#regulator-tools).

## Comparison & trends (Phase 2)

Both endpoints are public and **verified-only**; unverified submissions stay
private.

### `GET /comparison`

The company picker: one row per company with at least one verified record.

```json
{
  "count": 4,
  "companies": [
    {
      "company_id": "E2E-AUDIT",
      "verified_reports": 1,
      "periods": 1,
      "latest_reporting_period": "FY2026-E2E",
      "latest_score": 69,
      "latest_verified_at": "2026-10-22T21:05:50"
    }
  ]
}
```

`latest_verified_at` is `null` for older rows with no recorded approval
timestamp; it is never backfilled from the submission time.

### `GET /comparison/{company_id}`

Case-insensitive company lookup. Builds a period series (newest record per
persisted `reporting_period`), KPI movements, a same-period peer cohort and
the deterministic industry context.

```json
{
  "company_id": "ACME",
  "summary": {
    "periods_tracked": 2, "latest_period": "FY2024", "latest_score": 70,
    "first_score": 55, "score_change": 15, "direction": "improved",
    "duplicates_excluded": 0
  },
  "periods": [
    {
      "id": 12, "reporting_period": "FY2023", "period_known": true,
      "timestamp": "2026-01-10T09:00:00", "verified_at": "2026-01-11T12:30:00",
      "score": 55, "implied_final": 53, "industry_index": 58,
      "pillar_scores": { "E": 55, "S": 55, "G": 55 },
      "tx_hash": "0x…", "verdict_cid": "Qm…", "kpi_count": 12,
      "evidence_captured": true
    }
  ],
  "kpi_trends": [
    {
      "key": "ghg_emissions_total", "label": "GHG Emissions (Total)",
      "unit": "tCO₂e", "lower_is_better": true,
      "points": [{ "reporting_period": "FY2023", "value": 100.0 },
                 { "reporting_period": "FY2024", "value": 50.0 }],
      "first_value": 100.0, "latest_value": 50.0, "change": -50.0,
      "change_pct": -50.0, "direction": "improved"
    }
  ],
  "peer": {
    "available": true, "cohort_period": "FY2024", "cohort_size": 4,
    "rank": 2, "percentile": 75, "peers_total": 3,
    "peers": [{ "company_id": "BETA", "score": 80, "reporting_period": "FY2024" }]
  },
  "industry": {
    "benchmark_used": true, "industry_index": 61,
    "pillar_percentiles": { "E": 55, "S": 62, "G": 58 },
    "benchmark_records": 100,
    "blend": { "implied_weight": 0.7, "industry_weight": 0.3 }
  },
  "limitations": ["…"]
}
```

Ordering is a best-effort parse of submitter-supplied free text (`FY2024`,
`Q1 2025`, a bare year); `period_known` is false when no year was present and
the report is placed using its submission time. The peer cohort contains other
companies with a **verified record for the same reporting period** — it is not
the full market. Industry percentiles come from the existing deterministic
Refinitiv/LSEG benchmark breakdown, not named competitors; `pillar_percentiles`
is the mean of the member KPIs' percentile ranks, shown as context rather than
a separate pillar benchmark. KPIs are plotted
only where the extracted value is non-zero, because zero is also the default
for "not stated". Each payload carries a `limitations` list spelling this out.

## Regulator tools (Phase 3)

Public and **verified-only**. An unverified report is indistinguishable from a
missing one (`404`) because its existence is private company data. Both tools
sit outside the login gate in the frontend (`/receipt/{id}`, `/verify/{id}`).

### `GET /receipt/{report_id}`

Returns a stable JSON receipt for a verified report. `?download=true` adds
`Content-Disposition: attachment; filename="esg_receipt_<id>_<company>.json"`.

Top-level fields:

- `report` — id, company, reporting period, source, submitter, submitted time;
- `verdict` — score, verified time, auditor address, EIP-191 signature,
  verdict manifest CID and inferred manifest schema, on-chain flag + tx hash;
- `document` — source CID and gateway path;
- `score_breakdown`, `metrics`, `original_metrics`, `corrections`, `audit_note`;
- `evidence` — the full per-KPI page/quote record, or an explicit
  `{ captured: false, reason }` marker;
- `signed_message` — the exact text the auditor signed;
- `chain` and `verification.steps` — enough to reproduce the checks manually;
- `limitations` — testnet, free-text period, unbound company id, missing evidence;
- `receipt_digest` — SHA-256 over the **canonical JSON of every field except
  `receipt_digest`** (sorted keys, compact separators). Recompute it after
  download to detect edits.

```json
{
  "receipt_version": 1,
  "kind": "esg_regulator_receipt",
  "report": { "id": 31, "company_id": "E2E-AUDIT", "reporting_period": "FY2026-E2E" },
  "verdict": { "score": 69, "auditor_address": "0x…", "verdict_cid": "Qm…" },
  "evidence": { "captured": false, "reason": "Evidence was not captured …" },
  "signed_message": "ESG Audit Approval\nReport ID: 31\n…",
  "receipt_digest": { "algorithm": "sha256", "value": "8ec4b1db…" }
}
```

### `GET /verify/{report_id}`

Independent verification bundle. Compares the database row with the IPFS
manifest and the contract record, and returns one check per property plus an
overall state:

- `verified` — every check passed;
- `verified_with_warnings` — checks that could run passed, but something was
  unavailable (gateway/RPC) or predates the workflow (v1 manifest, no evidence);
- `failed` — at least one source disagrees.

Checks include `database_status`, `manifest_available`, `manifest_content`
(company/document CID/score), `manifest_metrics`, `manifest_evidence`,
`signature`, `onchain_record` (score/CID/auditor) and, when available,
`onchain_signature`. Each check is `{ id, label, status, detail }` with
`status` = `pass` | `warn` | `fail`.

```json
{
  "report_id": 31,
  "state": "verified_with_warnings",
  "summary": "The checks that could run passed, but some evidence was unavailable …",
  "checks": [
    { "id": "signature", "label": "Auditor signature recovers to the recorded auditor",
      "status": "pass", "detail": "Recovered 0x9844…; recorded auditor 0x9844…." },
    { "id": "manifest_evidence", "label": "Per-KPI evidence is in the manifest",
      "status": "warn", "detail": "This manifest predates evidence capture …" }
  ],
  "manifest": { "schema_version": 1, "evidence_captured": false },
  "receipt_digest": "8ec4b1db…"
}
```
