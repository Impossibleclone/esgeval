# Architecture

FYP-ESGEval is a 5-stage pipeline that verifies corporate ESG reports end-to-end,
then records the verdict immutably on a blockchain. A **Phase 6 identity layer**
(MetaMask RBAC, [auth.md](auth.md)) gates every mutating action with a
wallet-bound, role-scoped session.

```
 Company                     Backend (FastAPI)                    External
 ───────                     ─────────────────                    ────────
 MetaMask sign-in ──► POST /auth/nonce ──► EIP-191 verify ──► JWT {role, wallet}
     │                          │                                  (admin/auditor/participant)
     ▼                          ▼
 PDF upload ──► POST /report ──► PyMuPDF page-aware text ──► KPI extraction ──► Groq LLM
     │  (Bearer JWT)            │                                  (openai/gpt-oss-120b)
     │                          │  embeddings ──► fastembed (local, no API key)
     │                          ▼
     │                 Deterministic scoring (esg_benchmarks.xlsx)
     │                          │        (E 0.4 · S 0.3 · G 0.3)
     │                          │
     │                 Deterministic page/quote evidence (Phase 3, additive)
     │                          ▼
     │                 Pinata IPFS pin (immutable original) ──────► IPFS
     │                          ▼
     │                 esg_reports (PostgreSQL, status=AWAITING_AUDIT)
     │
 Form submission ─► POST /submit_form ─► same scoring engine ──► same queue
     │  (Bearer JWT)
     ▼
 Auditor dashboard (React + MetaMask)
     │  correct / reject (DB-only, attributed) ──► POST /audit/{correct,reject}
     │  prepare ──► verdict manifest pinned to IPFS ──► POST /audit/prepare/{id}
     ▼  MetaMask signs a message ending "Verdict: <manifest CID>"
 POST /audit/approve ─► verify signature + manifest ─► ESGRegistry.sol ──► Polygon Amoy (Alchemy RPC)
     ▼
 GET /history[/{company}] ─► read on-chain records (DB fallback, enriched by CID) ──► investor/regulator dashboard
```

## Stage 1 — Ingestion & immutability

- **PDF upload** (`backend/app/api/reports.py`): bytes → pinned to Pinata (IPFS) for
  proof-of-existence → **page-aware** text extracted with PyMuPDF. The page
  boundaries are preserved for per-KPI evidence; the flat text handed to
  extraction, RAG and scoring is byte-identical to the previous concatenation.
  Two **KPI extraction strategies** exist depending on document size (see
  [extraction-pipeline.md](extraction-pipeline.md)) — neither is report-specific;
  the RAG context uses **pillar-fair coverage** so the E/S/G pillars split the
  token budget by their registry weights and no pillar is starved.
- **Deterministic evidence capture** (`backend/app/services/evidence.py`):
  for each non-zero extracted KPI, scan the page texts for the extracted value
  near a registry-level keyword and record the page, a quoted sentence, the
  match type and a locator confidence. This is additive and deterministic: it
  never changes a metric, never asks the LLM again, skips zero values (zero is
  also the "not stated" default), and lists non-zero KPIs with no defensible
  match as `unmatched` instead of inventing a citation. Scanned/image-only
  PDFs are marked `captured: false` with the extraction reason, not silently
  treated as evidence-free reports.
- **Form submission** (`backend/app/api/submissions.py`): structured KPI JSON posted
  directly (SME path, no PDF required), pinned to IPFS as JSON, scored by the
  *same* deterministic engine, and entered into the identical audit queue. It
  carries `evidence.captured = false` with an explicit reason — there is no
  source document to quote.

## Stage 2 — AI extraction & deterministic scoring

- KPI extraction is driven by a **single 39-KPI registry**
  (`backend/app/services/kpi_registry.py`) — the registry generates the LLM
  structured-output schema, the scoring bins, the `/kpis` API and the frontend
  fields (see [kpi-registry.md](kpi-registry.md)).
- Scoring (`backend/app/services/scoring.py`) is **deterministic**: per-KPI
  piecewise curves map each physical value to an implied 0–100 quality score,
  pillars are weighted averages (E 40% / S 30% / G 30%), the implied total is
  blended 70/30 with the report's percentile rank against the Refinitiv/LSEG
  industry cohort, and the result is clamped to 0–100. No LLM is involved in
  scoring, so the same values always produce the same score.
- **Explainability is kept separate from extraction**: the evidence record shows
  *where a value was found* in the source (page + quote), while the score
  breakdown shows *how that value was scored*. Neither is presented as the
  LLM's hidden chain of thought. Old reports without evidence are labelled
  "not captured", never reconstructed after the fact.

## Stage 3 — Oracle (human verification)

- An **allowlisted** auditor (`auditors` table, admin-managed) reviews the
  extracted KPIs and the deterministic score in the React dashboard. The review
  is a workflow, not a binary approve:
  - `POST /audit/correct` fixes a mis-extracted KPI, preserves the original AI
    metrics, recomputes the score deterministically and logs every change with
    a note and the auditor's wallet;
  - `POST /audit/reject` closes a submission with a reason (terminal,
    attributed, nothing on-chain);
  - `POST /audit/prepare/{id}` pins a **verdict manifest** to IPFS — final and
    original metrics, corrections, score breakdown, extraction mode/model,
    reporting period and (schema v2) the per-KPI page/quote evidence — and
    returns the exact EIP-191 message;
  - `POST /audit/approve` verifies the signature over that message and commits.
- The signed message ends with `Verdict: {manifest_cid}`, so the on-chain
  signature commits to the full verdict, not just score + document. A
  correction clears the prepared manifest, so a stale verdict cannot be signed;
  a duplicate document CID is rejected before the signature is requested.
- `POST /audit/approve` requires the `auditor` role **and** that the session
  wallet equals the signing wallet in the payload (case-insensitive), then
  verifies the recovered signer before anything is committed
  (`backend/app/api/audit.py`, `backend/app/services/audit_workflow.py`).
- The submitter (`submitted_by`), reporting period and extraction strategy
  (`extraction_mode`) are persisted on each report for a complete audit trail.

## Stage 4 — Blockchain commitment

- The verified payload (company, score, IPFS CID, auditor, signature) is committed
  to `ESGRegistry.sol` on **Polygon Amoy testnet** via an Alchemy RPC node
  (`backend/app/services/blockchain.py`, `contracts/src/ESGRegistry.sol`).
- **Live**: deployed at `0x273e78A5f9D8D8e05f1118Df0b5a76B00b8c1358`; the first
  commit was tx `0x093dd43c…834cc`, and the 2026-10-23 audit-workflow proof is
  tx `0x18684ff9…2090` (score 69, verdict manifest `QmVAmisec…`), verified from
  chain + IPFS alone.
- Needs `ALCHEMY_RPC_URL`, `CHAIN_PRIVATE_KEY`, `CONTRACT_ADDRESS` in
  `backend/.env`; without them the API degrades gracefully (`onchain: false`).
- The commit path estimates gas, keeps a tight 1.05× + 10k buffer, pays the
  RPC's suggested tip when the wallet can afford it (otherwise Amoy's 25 gwei
  floor), and refuses an underfunded wallet with an explicit 502 naming the
  shortfall instead of a generic "chain commit failed".
- Polygon is a **PoA chain**: its blocks carry a checkpoint inside `extraData`,
  so the POA formatter is injected into the web3 middleware stack
  (`_web3_client()`) — without it web3.py rejects every block.

## Stage 5 — Public retrieval, comparison & regulator tools

- `GET /history` is the anonymous, verified-only public index;
  `GET /history/{company}` reads the company's records straight from the smart
  contract (case-insensitive lookup, database fallback). Chain records are
  enriched by CID with `id`, `tx_hash`, source, reporting period, verdict CID,
  metrics and evidence status, while the chain stays authoritative for
  score/CID/auditor/timestamp.
- **Phase 2 comparison** (`backend/app/services/comparison.py`,
  `/comparison[/{company}]`) is built only from verified records. It orders
  periods with a best-effort parse of the persisted `reporting_period`, dedupes
  to the newest record per period, computes score/KPI movements, ranks against
  other verified companies with the **same reporting period**, and reports the
  existing deterministic Refinitiv/LSEG percentile context separately. The
  payload carries explicit limitations, including when only one period exists.
- **Phase 3 regulator tools** (`backend/app/services/regulator.py`,
  `/receipt/{id}` and `/verify/{id}`) are public for verified records only.
  The receipt includes the verdict, full score breakdown, evidence, corrections,
  signed message, chain pointers and a SHA-256 digest over canonical JSON. The
  verifier compares the database row, IPFS manifest, recovered auditor signature
  and contract record, returning `pass` / `warn` / `fail` per check. Gateway or
  RPC unavailability is a warning, never proof of tampering.
- The frontend exposes the public **Ledger** (`/history`), **Verify**
  (`/verify[/{id}]`) and **Receipt** (`/receipt/{id}`) pages outside the login
  gate, and **Comparison & Trends** (`/comparison`) inside the workspace.

## Repository layout

```
backend/            FastAPI app (services, api, models, schemas, tests)
contracts/          Solidity ESGRegistry + Foundry deployment scripts
frontend/           React 19 + Vite + Tailwind dashboards (Company/Auditor/Investor)
sample_reports/     Sample PDFs: NOVA (small, single-pass) + HELIOS (large, RAG)
                    + Infosys (real 77-page report; 32 MB, untracked in git)
scripts/            Sample-report generators for testing
esg.xlsx            Refinitiv benchmark source (copied into the image as esg_benchmarks.xlsx)
docker-compose.yml  db (postgres:15) · backend · frontend
docs/               This documentation
progress.md         Whitepaper-coverage progress report
```

## Cross-cutting concerns

- **Self-healing migrations** (`backend/app/database.py`): `create_all` +
  `ensure_columns` add any missing tables/columns to a persisted PostgreSQL
  volume at startup.
- **RBAC identity layer** (`backend/app/services/auth.py` + `app/api/deps.py`):
  one-time nonce → EIP-191 signature → role-scoped JWT
  (admin > auditor > participant). Adds `submitted_by` provenance on reports.
  Mutating endpoints are gated; the verified ledger and the comparison /
  receipt / verification tools stay anonymous, while `/reports` and
  `/report/{id}` require a session and scope participants to their own
  submissions.
- **Verified-only public surface**: `/history*`, `/comparison*`,
  `/receipt/{id}` and `/verify/{id}` return verified records only. An
  unverified report is a `404` on the regulator endpoints, so private company
  data does not leak through a guessed report id.
- **Graceful degradation**: every external capability (Pinata, Groq, chain,
  embeddings) degrades to a safe fallback rather than breaking boot — see
  `backend/app/config.py` capability flags surfaced in `/health`.
- **Contract stability**: API responses keep the keys the frontend consumes
  (the static `frontend/src/data/kpis.js` mirror + pages, and the live
  `GET /kpis` registry shown on the KPI Registry page); new fields are
  additive only.