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

### `GET /history`

The **public index** of verified records, newest first. Anyone can browse what
has been published without already knowing a company id.

```json
{
  "count": 2,
  "limit": 25,
  "records": [
    {
      "company_id": "SAMPLE-COMPANY",
      "cid": "QmZNZvNmBx6Wcq…",
      "provisional_score": 67,
      "auditor_address": "0x98d825e5…",
      "tx_hash": "0x865b3d6a…9d20",
      "contract_address": "0x273e78A5…c1358",
      "timestamp": "2026-10-22T10:33:18",
      "source": "pdf",
      "onchain": true,
      "reporting_period": "FY2024",
      "verdict_cid": "QmVerdict…"
    }
  ]
}
```

`limit` defaults to 25 (max 200). The index itself comes from the database —
the contract stores history per company and has no "list everything" view —
but every row carries its transaction hash, so each entry is independently
verifiable on-chain. `verdict_cid` (when present) points at the IPFS-pinned
verdict manifest described under [Audit](#audit).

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
from the database with `tx_hash`, `source`, `reporting_period`, `verdict_cid`
and `metrics`; the chain stays authoritative for score, CID, auditor and
timestamp.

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
  "submitted_by": "0x…",
  "reporting_period": "FY2024"
}
```

`extraction_mode` is `single_pass` | `rag` | `rag+fallback` — extraction
provenance for the audit trail. `reporting_period` is persisted (and included
in the verdict manifest) so history can be compared period over period.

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
corrections, reviewed_at, timestamp`.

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
`submitted_at`).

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
- the score and the full deterministic score breakdown.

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

## History

### `GET /history/{company_id}`

Verified records for a company — reads the blockchain via Alchemy first, falls
back to the database when the chain is not configured. Returns
`{ company_id, source: "blockchain" | "database", records: [...] }`.