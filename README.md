# FYP-ESGEval — Blockchain Immutable Logging & Smart Contracts for ESG Transparency

A 5-stage **Web2 + AI + Web3** pipeline that verifies corporate ESG reports end-to-end:

1. **Ingestion & Immutability** — a corporate user uploads a PDF; it is pinned to IPFS (Pinata) and its metadata (company, CID, timestamp) is stored in PostgreSQL.
2. **AI Intelligence & Deterministic Scoring** — PyMuPDF extracts the raw text; a LangChain workflow routes it to the Groq API (structured output) to pull ESG KPIs (single-pass for small reports, RAG-assisted for large ones); a **deterministic scoring engine** compares them against industry benchmarks from `esg.xlsx` (Refinitiv S&P 500 ESG dataset) and records a `AWAITING_AUDIT` provisional score.
3. **Oracle — Human Verification** — an **allowlisted** human auditor reviews the score side-by-side with the extracted KPIs in the React dashboard and cryptographically approves the payload with MetaMask.
4. **Blockchain Commitment** — the backend verifies the auditor's EIP-191 signature, then routes a transaction through an Alchemy RPC node to `ESGRegistry.sol` (Polygon Amoy testnet), etching the final score, the IPFS CID and the auditor's wallet immutably on-chain.
5. **Public Retrieval** — investors/regulators query a company and read the verified records straight from the smart contract, with the original PDF streamed from the Pinata gateway.
6. **Identity & RBAC (Phase 6)** — every mutating action is gated by a MetaMask proof-of-ownership: one-time nonce → EIP-191 signature → role-scoped JWT (`admin` > `auditor` > `participant`), with the auditor allowlist managed by admins.

The architecture diagram (5-stage pipeline) is provided in the project briefing; the
implementation below follows it phase by phase.

## Stack

| Layer | Tech |
| --- | --- |
| Frontend | React 19, Tailwind CSS 4, Vite, Ethers.js, MetaMask |
| Backend | FastAPI, SQLAlchemy, PostgreSQL, PyMuPDF, LangChain, Web3.py |
| AI | Groq API — `openai/gpt-oss-120b` (structured output) |
| Storage | Pinata (IPFS), PostgreSQL |
| Web3 | Polygon Amoy testnet, Alchemy RPC, Solidity (Foundry) |

## Quick start

```bash
docker compose up --build
```

| Service | URL |
| --- | --- |
| Frontend (Vite) | http://localhost:5173 |
| Backend (FastAPI) | http://localhost:8000 |
| Postgres | localhost:5432 (`esg_user` / `esg_password` / `esg_eval_db`) |

The backend mounts `./backend` for live reload; the frontend keeps `node_modules`
inside the container (anonymous volume) so it works even without a host `npm install`.

> **Gotcha:** if the frontend container predates `- /app/node_modules` or the
> Tailwind plugin (`@tailwindcss/vite` in `frontend/package.json`), rebuild with
> fresh volumes so the container picks up the new `npm ci`:
>
> ```bash
> docker compose up -d --build --force-recreate --renew-anon-volumes
> ```

## Configuration

Copy `backend/.env.example` to `backend/.env` and fill in the keys:

| Variable | Needed for |
| --- | --- |
| `PINATA_API_KEY` / `PINATA_SECRET_API_KEY` | Phase 1 — pinning PDFs to IPFS |
| `GROQ_API_KEY` | Phase 2 — KPI extraction (default model `openai/gpt-oss-120b`) |
| `ALCHEMY_RPC_URL` | Phase 4/5 — Polygon Amoy RPC |
| `CONTRACT_ADDRESS` | Phase 4/5 — deployed `ESGRegistry` address |
| `CHAIN_PRIVATE_KEY` | Phase 4 — gas payer for on-chain commits |
| `ADMIN_ADDRESSES` | Phase 6 — comma-separated wallets that bootstrap as `admin` |
| `JWT_SECRET` | Phase 6 — signs session JWTs (**change** outside dev) |

Without the Web3 keys the prototype still runs end-to-end; the audit approval
verifies the signature and marks the report VERIFIED in the database
(`onchain: false`), and `/history` falls back to the database.

See `docs/auth.md` for the full RBAC model and `docs/` for the rest.

## The ESG benchmark workbook (`esg.xlsx`)

`backend/esg_benchmarks.xlsx` (a byte-identical copy of the repaired workbook kept
at the repo root as `esg.xlsx`; the workbook's original had a malformed date in
its core properties) holds the Refinitiv/LSEG S&P 500 ESG dataset (2010–2022,
per company/year).

The deterministic engine in `backend/app/services/scoring.py`:
1. Maps each AI-extracted physical KPI to an *implied* 0–100 quality score via
   documented piecewise curves (`KPI_CONFIG`).
2. Computes `implied_final` = weighted average (weights 35/25/20/20).
3. Computes `industry_index` = percentile rank of the report against the
   dataset's overall `ESG SCORE` distribution.
4. `final = round(0.7 × implied_final + 0.3 × industry_index)`.

Every step is pure and deterministic — identical inputs always produce identical
scores, and the full breakdown (`score_breakdown`) is stored and shown to the
auditor.

## Smart contract (`contracts/`)

```bash
cd contracts
forge install foundry-rs/forge-std
forge build
forge test                       # 5 tests
# deploy to Polygon Amoy:
forge script script/Deploy.s.sol:DeployESGRegistry --rpc-url $ALCHEMY_RPC_URL --broadcast --verify
```

After deploying, copy the address into `backend/.env` as `CONTRACT_ADDRESS` and
refresh the backend ABI if the contract changes:

```bash
forge inspect src/ESGRegistry.sol:ESGRegistry abi --json > ../backend/app/contracts/esg_registry_abi.json
```

`ESGRegistry.sol` stores per-company append-only records
`(companyId, score, ipfsCid, auditor, timestamp, signature)` and rejects
duplicate CIDs. Only the owner (backend oracle wallet) can write.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness + feature-flag status |
| `POST` | `/auth/nonce` | One-time MetaMask challenge (Phase 6) |
| `POST` | `/auth/verify` | Exchange EIP-191 signature for a role-scoped JWT |
| `GET` | `/auth/me` | Session wallet + role (auth required) |
| `GET/POST/DELETE` | `/auditors` | Auditor allowlist (view: auditor, write: admin) |
| `POST` | `/report` | Upload PDF → pin IPFS → AI extract → score (auth required) |
| `GET` | `/reports?status=AWAITING_AUDIT` | Reports pending audit |
| `GET` | `/report/{id}` | Single report detail |
| `POST` | `/submit_form` | Structured KPI submission, same pipeline (auth required) |
| `POST` | `/audit/approve` | Verify MetaMask signature + commit on-chain (auditor role) |
| `GET` | `/history/{company_id}` | Verified records (on-chain via Alchemy, DB fallback) |

## Demo flow

> Everything below can be tested with the bundled sample report — no need to hunt
> for a PDF: `sample_reports/NOVA_ESG_Report_2024.pdf` (regenerate / tweak with
> `scripts/make_sample_pdf.py`). Note: uploads must be *text-based* PDFs; the
> Excel benchmark workbook is scoring data and is **not** uploaded through the UI.

1. **Ingestion**: sign in with MetaMask (sidebar **Identity · RBAC** panel) → open
   http://localhost:5173 → Ingestion → upload
   `sample_reports/NOVA_ESG_Report_2024.pdf` with company ID `NOVA`. Watch the
   file get pinned to IPFS (real Pinata CID), extracted by Groq, and scored.
2. **Audit**: open /audit → review extracted metrics + benchmark analysis →
   **Approve, Sign & Commit**. The backend verifies your signature *and* that
   your session wallet is an allowlisted auditor (add it via the Auditors page
   using an `ADMIN_ADDRESSES` wallet) before committing the verdict to the chain.
3. **Public**: open /history → search `NOVA` → verified record shows the on-chain
   score, auditor, CID link to the original PDF, and tx hash.

## Utility scripts

```bash
.venv/bin/python scripts/make_sample_pdf.py  # (re)generate the sample PDF
```
