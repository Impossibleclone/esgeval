# Development

How to run, test and extend the project.

## Prerequisites

- Docker + Docker Compose
- Python 3.14 (local venv, for tests) — `backend/.venv/` already exists
- No LLM/model/chain keys are required to run the **test suite** (tests are
  offline by design); keys are only needed for live API calls.

## Run the full stack

```bash
docker compose up -d
```

| Service | URL |
|---|---|
| Frontend (Vite) | http://localhost:5173 |
| Backend (FastAPI, live reload via `--reload`) | http://localhost:8000 |
| Postgres | localhost:5432 (`esg_user` / `esg_password` / `esg_eval_db`) |

### Configuration

Copy `backend/.env.example` → `backend/.env` and fill in:

| Key | Purpose |
|---|---|
| `PINATA_API_KEY` / `PINATA_SECRET_API_KEY` | IPFS pinning (proof-of-existence) |
| `GROQ_API_KEY` | LLM KPI extraction |
| `ALCHEMY_RPC_URL` / `CHAIN_PRIVATE_KEY` / `CONTRACT_ADDRESS` | real on-chain commits (Polygon Amoy) — optional |
| `ADMIN_ADDRESSES` | comma-separated wallets that bootstrap as `admin` (manage the auditor allowlist) |
| `JWT_SECRET` | signs session JWTs — **change** outside local dev |
| `JWT_TTL_HOURS` | session length (default 12) |

The embedding model (`BAAI/bge-small-en-v1.5`) is downloaded once (~130MB) at
backend startup and cached; the first large upload therefore does not stall.

### Docker gotchas

- **Backend live reload** can exit on rapid multi-file saves → restart with
  `docker compose up -d backend`.
- **Frontend rebuilds:** if the container predates `- /app/node_modules` (anon
  volume) or a new Tailwind plugin, rebuild fresh:
  ```bash
  docker compose up -d --build --force-recreate --renew-anon-volumes
  ```
- **Adding backend dependencies** (e.g. `fastembed`): update
  `backend/requirements.txt`, then `docker compose build backend` and
  `docker compose up -d backend`. The Dockerfile keeps a **persistent pip
  cache** (BuildKit cache mount, seeded from `backend/.pip-cache/`) so a
  requirements change re-downloads only the new wheels instead of the whole
  dependency tree; the first build on a new machine is the slow one.

## Testing

```bash
cd backend
../.venv/bin/python -m pytest tests -q        # 169 tests, offline, fast
cd ../frontend
npm test                                     # 65 tests (node:test + oxlint)
npm run lint                                 # oxlint --deny-warnings — 0 warnings
npm run build                                # production bundle
```

| File | Covers |
|---|---|
| `tests/test_api_smoke.py` | health/root/KPIs endpoints (import-time, no DB) |
| `tests/test_scoring.py` | deterministic scoring + implied scores |
| `tests/test_rag.py` | chunking, retrieval ranking, sweep, merge (pure functions — no model download) |
| `tests/test_extraction_dispatch.py` | single-pass vs RAG dispatch + fallback merge |
| `tests/test_extraction_salvage.py` | recovering partially-valid LLM structured output (`failed_generation`) |
| `tests/test_auth.py` | nonce → EIP-191 sign → JWT, role resolution, allowlist, role gating |
| `tests/test_accounts.py` | username/password accounts: hashing, policy, lockout, role gating, wallet-only approval |
| `tests/test_audit_workflow.py` | KPI corrections, deterministic rescore, original-metric snapshot, verdict manifest, case-insensitive session wallet |
| `tests/test_evidence.py` | page-aware PDF extraction, value-near-keyword matching, quotes/confidence, zero and unmatched gaps, form/scanned/old-report “not captured” states |
| `tests/test_comparison.py` | reporting-period parsing/order/dedupe, score and KPI trends, same-period peer cohorts, industry context, honest limitations |
| `tests/test_regulator.py` | receipt construction and canonical digest, verified-only 404s, manifest/signature/on-chain checks, warn-vs-fail semantics |
| `tests/test_audit_security.py` | auth/role/ownership gates on prepare, correct, reject and approve |
| `tests/test_error_sanitization.py` | no internal detail (URLs, secrets, key material, tracebacks) ever reaches a client |
| `tests/test_blockchain.py` | the Polygon PoA middleware, chain-skip guards, the manifest-bound audit message, duplicate-CID precheck, gas/fee planner |
| `tests/test_upload_limits.py` | oversized uploads are rejected with 413 (the limit is real, not a label) |
| `tests/test_public_ledger.py` | the public index, the case-insensitive company lookup, the `/ipfs/{cid}` redirect |
| `tests/test_ipfs_pinning.py` | pin health: is a document still retrievable, and can it be re-pinned (same CID) |
| `frontend/tests/errors.test.mjs` | the UI error mapper — a raw MetaMask/ethers dump can never be rendered |
| `frontend/tests/render.test.mjs` | **every screen renders in every identity** (signed out · auditor · admin · password account) — a crash shows up here, not as a white page |
| `frontend/tests/imports.test.mjs` | every React hook a file uses is imported; no screen renders a raw error |

The RAG embedding model and LLM are **not** exercised by the suite; test them
live via the sample reports below.

## Live verification with sample reports

`scripts/` generates test PDFs; both live in `sample_reports/`:

```bash
.venv/bin/python scripts/make_sample_pdf.py            # NOVA — small (~3.4k chars)
.venv/bin/python scripts/make_large_sample_pdf.py      # HELIOS — large (~105k chars, RAG path)
```

Then upload against the running backend. Mutating endpoints now require a
session token (see [auth.md](auth.md)); obtain one by signing the nonce with a
wallet (e.g. via `eth_account` in a script or the MetaMask flow in the UI):

```bash
curl -s -F "company_id=NOVA" -F "file=@sample_reports/NOVA_ESG_Report_2024.pdf" \
  -H "Authorization: Bearer <JWT>" http://localhost:8000/report
curl -s -F "company_id=HELIOS" -F "file=@sample_reports/HELIOS_ESG_Report_2024_Large.pdf" \
  -H "Authorization: Bearer <JWT>" http://localhost:8000/report
```

The HELIOS response should show `"extraction_mode": "rag"` (or
`"rag+fallback"`) with many non-zero KPIs despite the report being far larger
than the single-pass budget.

> Gotcha: **no OCR.** PDFs whose text layer is missing (scanned images) extract
> nothing. Sample PDFs use a real text layer.
> Gotcha: the free-tier Groq limit is ~8k tokens/minute; the RAG context and
> prompt are budgeted under this, and the rare fallback path is paced.

## On-chain verification (Polygon Amoy)

The chain path is live in this environment: `ESGRegistry` is deployed at
`0x273e78A5f9D8D8e05f1118Df0b5a76B00b8c1358` and a verdict was committed
end-to-end (tx `0x093dd43c…834cc`, read back from the contract by
`/history`). To redeploy or verify on a fresh machine:

```bash
# 1. check the RPC + the gas wallet balance (no deploy)
./scripts/deploy_contract.sh --check

# 2. deploy (writes CONTRACT_ADDRESS into backend/.env, refreshes the ABI)
./scripts/deploy_contract.sh
#    …or wait for the faucet, then deploy automatically:
./scripts/deploy_contract.sh --watch

# 3. pick up the new env and confirm the backend sees the chain
docker compose up -d --force-recreate backend
curl -s localhost:8000/health      # "chain_configured": true
```

Key details worth knowing before you touch it:

- **Polygon is a PoA chain** — blocks carry a 32-byte checkpoint inside
  `extraData` (104 bytes total) and web3.py's validation middleware rejects
  it. The POA formatter is injected in `services/blockchain.py::_web3_client()`.
- **Amoy enforces a 25 gwei minimum gas tip**; forge defaults to 1 wei, so the
  deploy script reads the live base fee and sets the fees explicitly.
- **Foundry 1.x forbids `vm.writeFile`** without an fs permission — the deploy
  script reads the address from the Solidity script's stdout instead.
- Credentials and where to get them: [keys-and-accounts.md](keys-and-accounts.md).

## Code layout

```
backend/app/
  main.py           FastAPI app, lifespan (DB init + embedding-model warmup)
  config.py         env-driven settings + capability flags
  database.py       engine/session + self-healing migrations
  models.py         SQLAlchemy models (esg_reports) + column DDL
  schemas.py        registry-generated pydantic schemas (ESGMetrics, FormSubmission)
  services/
    kpi_registry.py  39-KPI source of truth (drives extraction/scoring/RAG/UI)
    extraction.py    PyMuPDF text + Groq structured-output extraction
    rag.py           chunking → embeddings → retrieval → context/fallback
    scoring.py       deterministic benchmark scoring
    ipfs.py          Pinata pinning (bytes + JSON)
    blockchain.py    ESGRegistry commit + on-chain read (Web3)
    auth.py          Phase 6 RBAC: nonce → EIP-191 verify → role JWT (PyJWT + eth_account)
  api/
    health.py kpis.py reports.py submissions.py audit.py history.py
    auth.py auditors.py          # MetaMask login + allowlist management
    deps.py                     # get_db + require_auth/require_roles (Bearer)
tests/              pytest suite (offline)
```

## Contribution flow

- `main` is the only branch; commits stay **local** unless a push is explicitly
  requested.
- Keep the registry, schemas, scoring and `/kpis` in sync — the registry is the
  single source of truth.
- API response keys consumed by the frontend (the static
  `frontend/src/data/kpis.js` snapshot, pages, and the live `/kpis` registry
  behind the KPI Registry page) are contract: add new fields, don't rename
  existing ones.