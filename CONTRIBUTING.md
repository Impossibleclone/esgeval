# Contributing to ESGEval

ESGEval is an ESG evaluation prototype: immutable logging + AI-driven KPI
scoring + on-chain audit trails (whitepaper in `~/dox/whitepaperesg.pdf`).

Stack: React 19 / Vite 8 / Tailwind 4 / ethers.js (frontend) ·
FastAPI / SQLAlchemy / Web3.py / LangChain / PyMuPDF (backend) ·
PostgreSQL 15 · IPFS via Pinata · Groq LLM · Solidity 0.8.23 / Foundry ·
Polygon Amoy (testnet).

---

## 1. Prerequisites

| Tool | Why | Version |
|---|---|---|
| Docker + Compose v2 | Run the full stack | Engine 24+ |
| Git + GitHub SSH key | Clone (`git@github.com:Impossibleclone/esgeval.git`) & push | any |
| MetaMask (browser) | Auditor approval flow (sign with a wallet) | latest |
| Node.js + npm | Frontend local lint/build | ≥ 20 (LTS 22) |
| Python 3.11 | Backend local dev / pytest | 3.11 |
| Foundry (`foundryup`) | Solidity build/test/deploy | latest |

Optional: `psql`, `curl`, `jq`, VS Code.

## 2. First-time setup

```bash
git clone git@github.com:Impossibleclone/esgeval.git
cd esgeval

# Secrets are NOT in git — copy the template and fill in the keys.
cp backend/.env.example backend/.env
#   → set PINATA_API_KEY, PINATA_SECRET_API_KEY, GROQ_API_KEY (required)
#   → ALCHEMY_RPC_URL / CHAIN_PRIVATE_KEY / CONTRACT_ADDRESS (optional, enables real on-chain commits)

docker compose up -d --build --force-recreate --renew-anon-volumes
```

Ports: frontend `http://localhost:5173` · API `http://localhost:8000`

> **Gotcha:** if the frontend container predates the `@tailwindcss/vite`
> plugin or the anonymous `/app/node_modules` volume, rebuild with
> `--renew-anon-volumes` (exact command above) so the fresh `npm ci` takes.

## 3. Repo layout

```
frontend/    React SPA — src/pages/*, src/components/ui.jsx (design system), src/layouts/
backend/     FastAPI package — app/api/* (routers), app/services/* (logic), app/models.py,
             app/schemas.py, app/config.py, app/database.py, tests/
contracts/   Foundry project — src/ESGRegistry.sol, test/, script/Deploy.s.sol
scripts/     Utilities (e.g. make_sample_pdf.py)
progress.md  Living progress report vs the whitepaper
```

## 4. Daily workflows

```bash
# Run everything
docker compose up -d --build

# Backend tests (no DB needed to run)
cd backend && ../.venv/bin/python -m pytest tests/ -v

# Frontend
cd frontend && npm run lint && npm run build

# Contracts
cd contracts && forge build && forge test      # 5 tests
```

API smoke:

```bash
curl localhost:8000/health
curl -X POST localhost:8000/submit_form -H 'Content-Type: application/json' \
  -d '{"company_id":"ACME","metrics":{"carbon_emissions":8000,"energy_consumption":18000,"water_usage":22000,"board_diversity_percentage":42}}'
```

## 5. Git workflow

- Create a branch: `git checkout -b feat/your-change`. Never commit to `main`.
- Commits: Conventional style — `feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `chore:`.
- Before opening a PR: stack runs, `pytest` green, `npm run lint/build` clean, `forge build && forge test` green.
- Keep `backend/.env` and any secrets out of commits (`.gitignore` covers it).

## 6. Code conventions

**Backend (FastAPI)**
- Routers in `app/api/`, business logic in `app/services/`, schemas in `app/schemas.py`.
- Never break an existing endpoint response shape — the frontend depends on them.
- New DB column? Add it to BOTH `ESGReport` in `app/models.py` **and** `COLUMN_DDL`
  (the self-healing migration applies it to running Postgres volumes automatically).
- Capability that depends on a missing key must degrade gracefully (return None / demo value), never crash.

**Frontend (React + Tailwind)**
- Reuse `src/components/ui.jsx` (PageHeader, ScoreRing, StatCard, …) and token
  classes (`card`, `btn-*`, `input-field`). Keep every page visually consistent.
- New page → add its route in `src/App.jsx` and a nav item in `src/layouts/SidebarLayout.jsx`.
- Run `npm run lint` (oxlint, 0 errors required).

**Contracts (Solidity/Foundry)**
- Solidity 0.8.23, evm shanghai. Keep `forge test` green; update the ABI after any
  contract change: `forge inspect src/ESGRegistry.sol:ESGRegistry abi --json > ../backend/app/contracts/esg_registry_abi.json`.

## 7. Environment variables

See `backend/.env.example` for the full annotated list.

| Var | Required? | Purpose |
|---|---|---|
| `PINATA_API_KEY` / `PINATA_SECRET_API_KEY` | yes | IPFS pinning (proof-of-existence) |
| `GROQ_API_KEY` | yes | AI KPI extraction |
| `ALCHEMY_RPC_URL` | no (demo mode) | Polygon Amoy RPC — real on-chain commits |
| `CHAIN_PRIVATE_KEY` | no (demo mode) | Gas-paying oracle wallet |
| `CONTRACT_ADDRESS` | no (demo mode) | Deployed `ESGRegistry` |
| `DATABASE_URL` | no | Postgres DSN (compose sets it) |
| `BENCHMARK_XLSX` | no | Benchmark workbook path (default `/app/esg_benchmarks.xlsx`) |

Deploy the contract (optional): `forge script script/Deploy.s.sol:DeployESGRegistry --rpc-url $ALCHEMY_RPC_URL --broadcast --verify`

## 8. Troubleshooting

- **Frontend unstyled / old volume:** rebuild with `--renew-anon-volumes` (see §2).
- **Backend exits with code 0 after edits:** the uvicorn `--reload` watcher can exit on rapid multi-file saves; `docker compose up -d backend` restarts it cleanly.
- **`Migration: adding column esg_reports.source VARCHAR` in logs** = the self-healing migration applied a new column — expected, not an error.
- **Chain features read "Demo":** `ALCHEMY_RPC_URL`/`CONTRACT_ADDRESS` not configured — everything else still works.