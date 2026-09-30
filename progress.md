# ESG Evaluation on Blockchain with AI — Progress Report

**Date:** 2026-09-22
**Run it:** `docker compose up` (db → backend → frontend). Frontend at `http://localhost:5173`, API at `http://localhost:8000`.

---

## 1. Status snapshot

| Area | Status |
|---|---|
| Data ingestion | ~75% — PDF upload ✅ · CSV/telemetry ❌ · structured forms ✅ (new) · third-party API ❌ |
| AI analysis layer | ~95% — full **39-KPI E/S/G** LLM extraction + deterministic benchmark scoring with pillar breakdown |
| Blockchain layer | ~80% — contract, ABI, commit/read logic built; live commits need keys (see §4) |
| Frontend dashboards | ~85% — Company (ingestion), Auditor, Investor/Regulator (public ledger) |
| Governance & trust | ~70% — oracle-gated MetaMask approvals ✅ · RBAC/DAO (future per whitepaper) |

**Bottom line:** Whitepaper **Phase 1 complete**, **Phase 2 ≈ 80%** (comparison tools + RBAC remain), Phase 3–4 scoped as future work in the whitepaper itself.

## 2. Verified working (tested live)

- `docker compose up` — 3 services healthy (`/health` = ok, db connected, IPFS+Groq configured).
- **PDF path:** upload → Pinata pin → AI extraction → score → audit queue. Sample NOVA report (full E/S/G) scored 67 with all 3 pillars and `benchmark_used: true`.
- **Full E/S/G KPI set:** the extraction schema, scoring engine, structured form and `/kpis` API now share a single 39-KPI registry (E 40% · S 30% · G 30%), generated in `backend/app/services/kpi_registry.py`. Deterministic per-KPI curves cover absolute values, percentages and counts; missing metrics degrade to 0.
- **Form path (new):** `POST /submit_form` → structured JSON pinned to IPFS (proof-of-existence, verified on gateway) → same scoring engine → audit queue. Partial payloads accepted (missing KPIs = 0); bad values rejected (`422`).
- **Audit path:** auditor MetaMask-signs; server verifies EIP-191 signature before finalizing; invalid signatures rejected `401`. Live commits `tx_hash` when chain keys configured (else graceful `onchain: false`).
- **Public ledger:** `GET /history/{company}` reads on-chain via Alchemy, falls back to DB.
- **Codebase:** restructured to standard FastAPI package (`backend/app/{api,services,models,schemas,config,database}`); self-healing DB migrations; pytest suite 11/11 green.

## 3. Whitepaper coverage

| Whitepaper section | Coverage |
|---|---|
| §4 Core principles (immutability, auditability, AI, oracle, dashboards, multi-input) | Mostly ✅ · multi-input: doc + form ✅, API ❌ |
| §5 Architecture (ingestion, AI, blockchain, dashboards) | Ingestion partial (no CSV/telemetry/API) · rest ✅ |
| §6 Key features | Everything except form entry ❌→✅ (now done) and GraphQL |
| §7–8 Benefits & use cases | Carbon/diversity/compliance ✅ · comparison & ERP ❌ |
| §9 Technology stack | React+Tailwind+ethers ✅ · Solidity/EVM/IPFS/PG ✅ · **Node.js→FastAPI (intentional)** · MetaMask ✅ · RBAC ❌ · GraphQL ❌ |
| §10 Workflow (9 steps) | Steps 1,3,5,6,8,9 ✅ · 2,4,7 conditional on chain config |
| §11 Governance | Oracles ✅ · DAO (future) |
| §12 Roadmap | **Phase 1 ✅ · Phase 2 ≈80% · Phase 3 ≈30% · Phase 4 ❌** |

## 4. API keys — configured vs needed

| Key | Purpose | Status |
|---|---|---|
| `PINATA_API_KEY` + `PINATA_SECRET_API_KEY` | IPFS pinning (proof-of-existence) | ✅ configured |
| `GROQ_API_KEY` | AI KPI extraction | ✅ configured |
| `ALCHEMY_RPC_URL` | Polygon Amoy RPC gateway — required for **real on-chain commits** | ❌ **needed** (sign up free at alchemy.com, Polygon Amoy network) |
| `CHAIN_PRIVATE_KEY` | Gas-paying wallet that finalizes oracle verdicts | ❌ **needed** (deployer/backend wallet, keep secret) |
| `CONTRACT_ADDRESS` | Deployed `ESGRegistry` address (get via `forge script script/Deploy.s.sol`) | ❌ **needed** (not a key — deployment output) |
| — Pinecone/vector DB, OpenAI/Anthropic, OCR keys | ‑ | Not required — Groq covers AI; PyMuPDF is local |
| — PostgreSQL credentials | local container | ✅ built-in defaults |
| 🟡 *Optional future:* Polyscan API key (tx verification UI), SendGrid/Resend (notifications), Infura/QuickNode (RPC redundancy) | enhancement | Not required for the prototype |

**To enable true immutability:** set `ALCHEMY_RPC_URL`, `CHAIN_PRIVATE_KEY`, `CONTRACT_ADDRESS` in `backend/.env` (copy from `backend/.env.example`).

## 5. Completed milestones

- Full-stack Dockerized prototype (React/Tailwind/Ethers · FastAPI/Postgres/Web3.py/LangChain/PyMuPDF · Groq · Pinata/IPFS · Solidity/Foundry · Polygon Amoy).
- Deterministic, auditable scoring engine blended with S&P 500 ESG benchmarks (`esg.xlsx`).
- EIP-191 signature-verified auditor approval; `ESGRegistry` smart contract + tests + deploy script.
- Production-style backend package layout + `source` column migration + pytest suite.
- **Form-based structured input** (SME path) — backend endpoint + frontend page.
- **Expanded 39-KPI E/S/G extraction** (2026-09-24) — single source-of-truth KPI registry drives the LLM schema, the scoring engine, `GET /kpis` and all three frontend pages (upload, form, audit); sample report regenerated as a full E/S/G document.
- **RAG-assisted extraction for large reports** (2026-09-30) — documents over ~18k chars are no longer truncated: chunked (~1k chars, line-aligned, 150-char overlap), embedded locally (fastembed + `BAAI/bge-small-en-v1.5`, no GPU/API key), retrieved per-KPI with a coverage-guarantee selection (every KPI's best chunk is reserved, then budget-capped by relevance), and extracted via the unchanged LLM call. Deterministic coverage-sweep fallback + merge when retrieval is sparse. Verified live on a **104,702-char synthetic report: 39/39 KPIs exact** in ~22s, single LLM request within the free-tier 8k-token budget (`extraction_mode` returned by `POST /report`). Docs added in `docs/`; stress asset via `scripts/make_large_sample_pdf.py`.

## 6. Gaps & next steps

1. **Third-party ingestion API** — `POST /api/submit` (JSON/CSV from ERP/HR) + API-key authentication. *(whitepaper §5.1, §6)*
2. **Real chain enablement** — deploy `ESGRegistry` to Amoy, set the three keys above. *(turns workflow steps 4 & 7 green)*
3. **Comparison tooling** — per-company history + peer comparison for investors/regulators. *(Phase 2)*
4. **RBAC** — MetaMask login + auditor allowlist (`POST /auth/nonce`, `/auth/verify`, `/auditors`). *(§9, §11)*
5. **CSV upload endpoint** — emissions/energy logs. *(§5.1)*
6. **Regulator tools & AI explainability** (Phase 3) — which KPI dragged the score, per-KPI benchmark context.

## 7. Demo data (current runtime DB)

Reports in the audit queue: NOVA (#1, 61), SMPL (#2), MYCOMPANY (#3), RCHK2 (#4), FYP (#5), EVERGREEN (#6, form), NOVA39 (#7, full E/S/G sample PDF, 67), FYP39 (#8, 39-KPI form demo, 43). At least one report has completed the approved/verified flow via MetaMask. Legacy rows (#1–6) still display via the frontend's legacy key aliases.

Live RAG-path smoke rows from 2026-09-30: NOVA #17 (single-pass, 67, 36/39 KPIs), HELIOS #18 (RAG round 1 — pre-coverage-guarantee, 59, 28/39), HELIOS #19 (RAG round 2 — coverage guarantee, 68, **39/39 KPIs exact**). #18 is superseded by #19 if the audit queue needs cleaning.
