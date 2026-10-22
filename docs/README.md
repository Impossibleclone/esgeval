# Documentation

Technical documentation for FYP-ESGEval — the Web2 + AI + Web3 ESG verification pipeline.

## Index

| Doc | What it covers |
|---|---|
| [architecture.md](architecture.md) | End-to-end pipeline: ingestion → AI → scoring/evidence → audit → blockchain → public retrieval, comparison and regulator tools. Service layout, data flow, repositories. |
| [extraction-pipeline.md](extraction-pipeline.md) | **Phase 2 core.** How ESG KPIs are extracted from reports — the single-pass fast path and the RAG-assisted path for large documents (chunking, local embeddings, pillar-fair retrieval, salvage + fallback). |
| [auth.md](auth.md) | **Phase 6 — RBAC.** Two identity types (MetaMask wallet · username/password account), the role model, where each role is assigned, the admin bootstrap, endpoint gating, demo admin-login steps and a production-hardening checklist. |
| [kpi-registry.md](kpi-registry.md) | The 39-KPI E/S/G registry — the single source of truth driving extraction schemas, scoring, the API and the frontend. |
| [api.md](api.md) | Every backend HTTP endpoint: request/response shapes, error behaviour. |
| [keys-and-accounts.md](keys-and-accounts.md) | **Setup keys.** Where to get the Alchemy RPC URL, how to fund the gas wallet, how to deploy the contract, and how to rotate the JWT secret. |
| [development.md](development.md) | Running locally, testing, Docker gotchas, generating sample reports, deployment notes. |

## Quick facts

- **Stack:** FastAPI + SQLAlchemy + PostgreSQL · LangChain + Groq (LLM) · PyMuPDF (page-aware text) · fastembed (local embeddings) · Pinata/IPFS · Web3.py + Polygon Amoy · React 19 + Vite + Ethers.
- **On-chain:** `ESGRegistry` deployed on Polygon Amoy (`0x273e78A5…c1358`); verdicts are committed as real transactions and read back from the contract by `/history`.
- **Run it:** `docker compose up` → frontend `http://localhost:5173`, API `http://localhost:8000`.
- **Tests:** `cd backend && ../.venv/bin/python -m pytest tests -q` → 169 passing (no DB/network required for the suite). `cd frontend && npm test` → 65 passing (node:test + oxlint).
- **Keys:** everything is configured and the chain is live — see [keys-and-accounts.md](keys-and-accounts.md).
- **Committed:** `main` branch, local-first (do not push unless asked).