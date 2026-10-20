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
 PDF upload ──► POST /report ──► PyMuPDF text ──► KPI extraction ──► Groq LLM
     │  (Bearer JWT)            │                                  (openai/gpt-oss-120b)
     │                          │  embeddings ──► fastembed (local, no API key)
     │                          ▼
     │                 Deterministic scoring (esg_benchmarks.xlsx)
     │                          │        (E 0.4 · S 0.3 · G 0.3)
     │                          ▼
     │                 Pinata IPFS pin (immutable original) ──────► IPFS
     │                          ▼
     │                 esg_reports (PostgreSQL, status=AWAITING_AUDIT)
     │
 Form submission ─► POST /submit_form ─► same scoring engine ──► same queue
     │  (Bearer JWT)
     ▼
 Auditor dashboard (React + MetaMask)
     │  EIP-191 audit signature + allowlisted session (auditor role)
     ▼
 POST /audit/approve ─► verify signature ─► ESGRegistry.sol ──► Polygon Amoy (Alchemy RPC)
     ▼
 GET /history/{company} ─► read on-chain records (DB fallback) ──► investor/regulator dashboard
```

## Stage 1 — Ingestion & immutability

- **PDF upload** (`backend/app/api/reports.py`): bytes → pinned to Pinata (IPFS) for
  proof-of-existence → text extracted with PyMuPDF.
  Two **KPI extraction strategies** exist depending on document size (see
  [extraction-pipeline.md](extraction-pipeline.md)) — neither is report-specific;
  the RAG context uses **pillar-fair coverage** so the E/S/G pillars split the
  token budget by their registry weights and no pillar is starved.
- **Form submission** (`backend/app/api/submissions.py`): structured KPI JSON posted
  directly (SME path, no PDF required), pinned to IPFS as JSON, scored by the
  *same* deterministic engine, and entered into the identical audit queue.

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

## Stage 3 — Oracle (human verification)

- An **allowlisted** auditor (`auditors` table, admin-managed) reviews
  extracted KPIs + score in the React dashboard and approves with a MetaMask
  signature (EIP-191 personal sign).
- `POST /audit/approve` requires the `auditor` role **and** that the session
  wallet equals the signing wallet in the payload, then verifies the recovered
  signer matches before anything is committed (`backend/app/api/audit.py`).
- The submitter (`submitted_by`) and extraction strategy (`extraction_mode`)
  are persisted on each report for a complete audit trail.

## Stage 4 — Blockchain commitment

- The verified payload (company, score, IPFS CID, auditor, signature) is committed
  to `ESGRegistry.sol` on **Polygon Amoy testnet** via an Alchemy RPC node
  (`backend/app/services/blockchain.py`, `contracts/src/ESGRegistry.sol`).
- **Live**: deployed at `0x273e78A5f9D8D8e05f1118Df0b5a76B00b8c1358`, with an
  on-chain commit verified end-to-end (tx `0x093dd43c…834cc`).
- Needs `ALCHEMY_RPC_URL`, `CHAIN_PRIVATE_KEY`, `CONTRACT_ADDRESS` in
  `backend/.env`; without them the API degrades gracefully (`onchain: false`).
- Polygon is a **PoA chain**: its blocks carry a checkpoint inside `extraData`,
  so the POA formatter is injected into the web3 middleware stack
  (`_web3_client()`) — without it web3.py rejects every block.

## Stage 5 — Public retrieval

- `GET /history/{company}` reads verified records straight from the smart
  contract; falls back to the database when the chain is not configured.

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
  Mutating endpoints are gated; public GETs stay anonymous.
- **Graceful degradation**: every external capability (Pinata, Groq, chain,
  embeddings) degrades to a safe fallback rather than breaking boot — see
  `backend/app/config.py` capability flags surfaced in `/health`.
- **Contract stability**: API responses keep the keys the frontend consumes
  (the static `frontend/src/data/kpis.js` mirror + pages, and the live
  `GET /kpis` registry shown on the KPI Registry page); new fields are
  additive only.