# ESG Evaluation Software on Blockchain with AI — Progress Report

**Date:** 2026-09-22
**Source of truth:** `~/dox/whitepaperesg.pdf` (5 pages, 13 sections) → implementation in this repo.
**Run it:** `docker compose up` — frontend `http://localhost:5173`, API `http://localhost:8000`.

---

## Overall status

| Capability area | Coverage |
|---|---|
| Data ingestion | 🟡 ~70% — PDF upload ✅ · **structured form ✅ (new)** · CSV/telemetry ❌ · ERP/API ❌ |
| AI analysis layer | 🟢 ~95% — LLM KPI extraction + deterministic benchmark scoring with per-KPI explanations |
| Blockchain layer | 🟡 ~80% — `ESGRegistry` contract + commit/read logic built; live commits gated on keys (§4) |
| Frontend dashboards | 🟢 ~85% — Company / Auditor / Investor-Regulator (public ledger) |
| Governance & trust | 🟡 ~70% — oracle-gated MetaMask approvals ✅ · RBAC / DAO (future per whitepaper) |
| Multi-input options | 🟢 document + form ✅ · API integration ❌ |

**Bottom line:** Whitepaper **Phase 1 is complete**; **Phase 2 ≈ 80%** (comparison tools + RBAC remain). Phase 3–4 are future work that the whitepaper itself scopes as such.

---

## Whitepaper section-by-section coverage

### §4 Core Principles
- ✅ **Immutable logging** — report PDFs *and* structured submissions pinned to IPFS (CIDs + timestamps); on-chain etch when Alchemy/contract keys are present.
- ✅ **Auditable system** — public history endpoint + dashboard (on-chain read with DB fallback).
- ✅ **Transparent records** — deterministic, documented scoring engine; blend math published.
- ✅ **AI-driven analysis** — Groq LLM extracts KPIs; engine computes provisional scores.
- ✅ **Oracle verification** — a human auditor must MetaMask-sign before a score is finalized; EIP-191 verified server-side.
- ✅ **Decision support** — dashboards for all three stakeholder roles.
- 🟡 **Multi-input:** document upload ✅, structured form ✅ (new), **API/ERP integration ❌**.

### §5 System Architecture & Components
1. **Data ingestion layer** — PDF → IPFS ✅ · hash stored on-chain ⚠️ (key-gated) · CSV/telemetry ❌ · structured forms ✅ (new) · REST/GraphQL ERP API ❌.
2. **AI analysis layer** — ✅ NLP extraction + provisional scoring with explanations.
3. **Blockchain layer** — ✅ `ESGRegistry.sol` (`logReport`, `getCompanyHistory`); commit restricted to `onlyOwner` (oracle wallet); auditor address + EIP-191 signature stored per record.
4. **Frontend dashboards** — ✅ Company (Report Ingestion / Structured Entry), Auditor (Audit Dashboard), Investor/Regulator (Public Ledger). API interface: REST ✅, GraphQL ❌.

### §6 Key Features
- ✅ Continuous ESG data logging · ✅ verifiable, regulator-friendly · ✅ transparent records · ✅ AI-assisted KPI extraction & scoring · ✅ immutable audit trail (conditional on chain config) · ✅ decision-support dashboards · ✅ form-based structured input (new) · 🟡 REST APIs ✅ / GraphQL ❌.

### §7–8 Benefits & Use Cases
- ✅ Carbon reporting (energy logs → AI → score) · ✅ diversity metrics · ✅ regulatory/immutable audit trail · 🟡 supply-chain transparency & investor due diligence (per-company history works; no comparison tooling) · ❌ form-based SME entry **→ now ✅ (new)** · ❌ ERP API push.

### §9 Technology Stack
- ✅ EVM / Polygon Amoy · ✅ Solidity · ✅ IPFS + PostgreSQL · ✅ React + Tailwind + ethers.js · ✅ MetaMask · ✅ NLP AI (Groq) · ✅ REST.
- ⚠️ Whitepaper says **Node.js + Express**; implemented in **Python + FastAPI** — deliberate (Web3.py + LangChain are stronger in Python), functionally equivalent.
- ❌ Role-based access control (only the signature gate today) · ❌ GraphQL.

### §10 Workflow (9 steps)
| Step | Status |
|---|---|
| 1. Upload report / fill structured form | ✅ both (form new) |
| 2. Company system submits via API | ❌ |
| 3. Save data → pin to IPFS | ✅ |
| 4. Hash stored on blockchain | ⚠️ key-gated |
| 5. AI extracts KPIs → provisional score | ✅ |
| 6. Auditor validates AI results | ✅ |
| 7. Oracle posts final score to chain | ⚠️ key-gated |
| 8. Dashboards update automatically | ✅ |
| 9. API returns results | ✅ |

### §11 Governance & Trust
- ✅ Oracles — only signature-verified auditors finalize.
- ✅ Transparency — deterministic scoring + open-sourced code.
- 🙅 DAO governance — explicitly future in the whitepaper; not built.

### §12 Roadmap
- **Phase 1 — done:** contracts, DB, upload, AI pipeline, company dashboard, basic APIs.
- **Phase 2 — ≈80%:** auditor role ✅, investor/regulator dashboard ✅, structured form input ✅ (new), **comparison tools ❌**, **RBAC ❌**.
- **Phase 3 — ≈30%:** AI explainability partial (`score_breakdown` per KPI) · regulator tooling ⚠️ · DAO ❌.
- **Phase 4 — ❌** (marketplace / carbon credits; scoped as future).

---

## Verified working (tested live)

- **Stack:** `docker compose up` → db/backend/frontend healthy; `/health` returns ok with IPFS + Groq configured.
- **PDF path:** upload → Pinata pin → AI extraction → deterministic score (`benchmark_used: true`) → audit queue.
- **Form path (new):** `POST /submit_form` → structured JSON pinned to IPFS (verified on the gateway) → same scoring engine → audit queue; out-of-range values rejected `422`.
- **Audit path:** valid EIP-191 MetaMask signature → VERIFIED (+ `tx_hash` when chain keys set); invalid signature → `401`, nothing committed.
- **Ledger:** `GET /history/{company}` reads on-chain via Alchemy, falls back to Postgres.
- **Engineering:** backend restructured into a standard FastAPI package (`backend/app/{api,services,models,schemas,config,database}`); self-healing column migrations (added `source` to the live DB); pytest 8/8 green; Vite build clean; lint clean.

---

## API keys — configured vs needed

| Key | Purpose | Status |
|---|---|---|
| `PINATA_API_KEY` + `PINATA_SECRET_API_KEY` | IPFS pinning | ✅ configured |
| `GROQ_API_KEY` | AI KPI extraction | ✅ configured |
| `ALCHEMY_RPC_URL` | Polygon Amoy RPC gateway — required for real on-chain commits | ❌ **needed** (free at alchemy.com) |
| `CHAIN_PRIVATE_KEY` | Gas-paying oracle wallet that finalizes verdicts | ❌ **needed** |
| `CONTRACT_ADDRESS` | Deployed `ESGRegistry` address (`forge script script/Deploy.s.sol`) | ❌ **needed** (deployment output) |
| PostgreSQL | local container | ✅ built-in defaults |
| 🟡 *Optional/future:* Polyscan API key (tx-verification UI), SendGrid/Resend (notifications), Infura/QuickNode (RPC redundancy) | enhancements | Not required |

**To enable true immutability:** set the three chain values in `backend/.env` (template in `backend/.env.example`).

---

## Completed milestones

1. Full-stack Dockerized prototype (React/Tailwind/Ethers · FastAPI/Postgres/Web3.py/LangChain/PyMuPDF · Groq · Pinata/IPFS · Solidity/Foundry · Polygon Amoy).
2. Deterministic, auditable scoring engine blended against S&P 500 ESG benchmarks (`esg.xlsx`).
3. EIP-191 signature-verified auditor approval; `ESGRegistry` contract + tests + deploy script.
4. Production-style backend package layout; `source` column migration; in-repo pytest suite (8 tests).
5. Form-based structured input — backend endpoint + frontend page (new, verified).

## Remaining gaps & recommended next steps (priority order)

1. **Third-party ingestion API** — `POST /api/submit` (JSON/CSV from ERP/HR) + API-key authentication (§5.1, §6).
2. **Real chain enablement** — deploy `ESGRegistry` to Amoy; set Alchemy + wallet + contract keys (turns workflow steps 4 & 7 green).
3. **Comparison tooling** — per-company history charts + peer comparison for investors/regulators (Phase 2).
4. **RBAC** — MetaMask login + auditor allowlist: `POST /auth/nonce`, `/auth/verify`, `/auditors` (§9, §11).
5. **CSV upload endpoint** — emissions/energy logs (§5.1).
6. **Regulator tools & AI explainability** (Phase 3) — which KPI dragged the score, benchmark context per KPI.

---

## Demo data (current runtime DB)

Audit queue: NOVA (#1, score 61), SMPL (#2), MYCOMPANY (#3), RCHK2 (#4), FYP (#5), EVERGREEN (#6 — form submission, score 81). At least one report has completed the approved/verified flow via MetaMask.