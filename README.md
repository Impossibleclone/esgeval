# FYP-ESGEval — Blockchain Immutable Logging & Smart Contracts for ESG Transparency

A 5-stage **Web2 + AI + Web3** pipeline that verifies corporate ESG reports end-to-end:

1. **Ingestion & Immutability** — a corporate user uploads a PDF; it is pinned to IPFS (Pinata) and its metadata (company, CID, timestamp) is stored in PostgreSQL.
2. **AI Intelligence & Deterministic Scoring** — PyMuPDF extracts the raw text; a LangChain workflow routes it to the Groq API (structured output) to pull ESG KPIs (single-pass for small reports, RAG-assisted with pillar-fair coverage for large ones); a **deterministic scoring engine** compares them against industry benchmarks from `esg.xlsx` (Refinitiv S&P 500 ESG dataset) and records a `AWAITING_AUDIT` provisional score.
3. **Oracle — Human Verification** — an **allowlisted** human auditor reviews the score side-by-side with the extracted KPIs in the React dashboard. They can correct a mis-extracted KPI (with an attributed note), reject the submission, or prepare a **verdict manifest**, sign it with MetaMask and approve.
4. **Blockchain Commitment** — the backend verifies the auditor's EIP-191 signature over the score, document CID **and manifest CID**, then routes a transaction through an Alchemy RPC node to `ESGRegistry.sol` (Polygon Amoy testnet), etching the final score, the IPFS CIDs and the auditor's wallet immutably on-chain.
5. **Public Retrieval & Regulator Tools** — investors/regulators browse the verified-only public ledger or query a company and read the records straight from the smart contract, with the original document and verdict manifest streamed from the Pinata gateway. Verified companies can be compared across reporting periods and against a same-period peer cohort; each verdict has a downloadable/printable regulator receipt with per-KPI page/quote evidence, and a public verifier checks the database row against the IPFS manifest, the auditor signature and the chain record.
6. **Identity & RBAC (Phase 6)** — every mutating action is gated by a MetaMask proof-of-ownership: one-time nonce → EIP-191 signature → role-scoped JWT (`admin` > `auditor` > `participant`), with the auditor allowlist managed by admins. Unverified reports are private to their submitter; only verified records are public.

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

Copy `backend/.env.example` to `backend/.env` and fill in the keys. Every
value, where it comes from, and the exact setup steps live in
**[`docs/keys-and-accounts.md`](docs/keys-and-accounts.md)**.

| Variable | Needed for | Status in this repo |
| --- | --- | --- |
| `PINATA_API_KEY` / `PINATA_SECRET_API_KEY` | Phase 1 — pinning PDFs to IPFS | ✅ configured |
| `GROQ_API_KEY` | Phase 2 — KPI extraction (default model `openai/gpt-oss-120b`) | ✅ configured |
| `ALCHEMY_RPC_URL` | Phase 4/5 — Polygon Amoy RPC | ✅ configured (Alchemy, Amoy network) |
| `CONTRACT_ADDRESS` | Phase 4/5 — deployed `ESGRegistry` address | ✅ **deployed**: `0x273e78A5f9D8D8e05f1118Df0b5a76B00b8c1358` |
| `CHAIN_PRIVATE_KEY` | Phase 4 — gas payer for on-chain commits | ✅ configured (testnet wallet) |
| `ADMIN_ADDRESSES` | Phase 6 — comma-separated wallets that bootstrap as `admin` | ✅ configured |
| `JWT_SECRET` | Phase 6 — signs session JWTs (**change** outside dev) | ✅ 32 random bytes |
| `PASSWORD_AUTH_ENABLED` · `REGISTRATION_ENABLED` | Phase 6 — username/password login and self sign-up | ✅ enabled (set `REGISTRATION_ENABLED=false` for a closed deployment) |
| `PASSWORD_MIN_LENGTH` · `LOGIN_MAX_ATTEMPTS` · `LOGIN_LOCKOUT_MINUTES` | Phase 6 — password policy and brute-force lockout | ✅ 10 · 5 · 15 |
| `MAX_UPLOAD_MB` | Upload limit (enforced with a 413) | ✅ 50 |
| `TRUSTED_ORIGINS` | Browser origins allowed to call the API | `*` in dev — pin it when you serve over HTTPS |

The chain path is **live**: verdicts are committed to `ESGRegistry` on Polygon
Amoy and read back from the contract by `/history`. If the three Web3 values
are missing the prototype still runs end-to-end — the approval verifies the
signature and marks the report VERIFIED in the database (`onchain: false`),
and `/history` falls back to the database.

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
| `GET/POST/DELETE` | `/admins` | Runtime admin management (write: admin; env bootstrap is non-removable) |
| `POST` | `/auth/register` · `/auth/login` | Username + password sign-up / sign-in (non-signing identities) |
| `GET/POST/PATCH` | `/users` | Account list (auditor reads, admin writes) — create, change role, deactivate |
| `POST` | `/report` | Upload PDF → pin IPFS → AI extract → score (auth required) |
| `GET` | `/reports?status=ALL&mine=true` | Reports, newest-first, stage filter + submitter scoping (auth required) |
| `GET` | `/report/{id}` | Single report detail (auth required; participants see their own unverified reports) |
| `GET` | `/kpis` | Live 39-KPI E/S/G registry |
| `GET` | `/system/status` | Admin operational status incl. live DB counts (admin) |
| `POST` | `/submit_form` | Structured KPI submission, same pipeline (auth required) |
| `POST` | `/audit/prepare/{id}` | Pin the verdict manifest and return the message to sign (auditor + wallet) |
| `POST` | `/audit/correct` | Correct KPIs, rescore, log the change, invalidate the manifest (auditor + wallet) |
| `POST` | `/audit/reject` | Close a submission with a reason, no chain write (auditor + wallet) |
| `POST` | `/audit/approve` | Verify the manifest-bound signature + commit on-chain (auditor + wallet) |
| `GET` | `/history` | Public verified-only ledger index, newest first |
| `GET` | `/history/{company_id}` | Verified records (on-chain via Alchemy, DB fallback, enriched by CID) |
| `GET` | `/comparison` | Verified companies available for comparison |
| `GET` | `/comparison/{company_id}` | Period trends + same-period peer cohort + industry benchmark |
| `GET` | `/receipt/{id}` | Public regulator receipt for a verified report (`?download=true` for JSON) |
| `GET` | `/verify/{id}` | Public verification bundle: DB vs IPFS manifest vs chain |

## Demo flow

> Everything below can be tested with the bundled sample report — no need to hunt
> for a PDF: `sample_reports/NOVA_ESG_Report_2024.pdf` (regenerate / tweak with
> `scripts/make_sample_pdf.py`). Note: uploads must be *text-based* PDFs; the
> Excel benchmark workbook is scoring data and is **not** uploaded through the UI.

1. **Sign in**: open http://localhost:5173 — the app is login-first and redirects
   to **/login**, which offers two ways in:
   - **MetaMask** — for auditors and admins: sign the one-time nonce. The wallet
     is the cryptographic identity, so it is the only thing that can sign a
     verdict (prepare/correct/reject/approve).
   - **Username & password** — for everyone else (or press *Create an account*
     on the same screen): upload reports, submit forms, track your own
     submissions.

   The sidebar identity panel shows your role. Demo admin-login steps live in
   `docs/auth.md`.
2. **Ingestion**: on the role-aware **Overview** open **Report Ingestion**
   (`/upload`) and upload `sample_reports/NOVA_ESG_Report_2024.pdf` with company
   ID `NOVA`. Watch the file get pinned to IPFS (real Pinata CID), extracted by
   Groq, and scored (`extraction_mode` = `single_pass`). New PDF uploads also
   capture deterministic **page + quote evidence** for each non-zero KPI.
3. **Track & audit**: **Submissions** (`/submissions`) lists the pipeline
   newest-first with status chips and expandable score/provenance rows, including
   per-KPI evidence where it was captured. An
   allowlisted auditor (manage wallets via **Users & Roles** `/roles`,
   admin-managed) opens the **Audit Dashboard** (`/audit`) and follows
   **Prepare verdict → Sign → Approve**: preparation pins a verdict manifest to
   IPFS and returns the exact message, MetaMask signs it, and approval verifies
   the signature *and* that the session wallet is the signing wallet before
   committing. The same row supports **Correct KPIs** (attributed, rescored,
   invalidates a prepared manifest) and **Reject** with a reason (no chain
   write). A duplicate document is refused before signing.
4. **Public**: open **Public Ledger** (`/history`) → the verified-only index
   lists recent records and works without a login; search `NOVA` → the record
   shows the on-chain score, auditor, CID links to the original PDF and verdict
   manifest, and tx hash.
5. **Compare / verify**: **Comparison & Trends** (`/comparison`, workspace only)
   shows period-over-period movements for verified companies, a same-period
   peer cohort and the deterministic industry percentile — with explicit
   limitations when there is only one period. From a ledger row, **Receipt**
   (`/receipt/{id}`) opens a printable/downloadable regulator receipt and
   **Verify** (`/verify/{id}`) checks the database row against the IPFS
   manifest, the auditor signature and the contract. Ledger, receipt and
   verification pages are public and work without a login; unverified reports
   return 404 from the regulator endpoints.

Admins additionally get **System Status** (`/status`), and everyone can browse
the live **KPI Registry** (`/kpis`).

## Identity & roles (the two-minute version)

| | **Wallet** (MetaMask) | **Account** (username + password) |
|---|---|---|
| Proves identity by | signing a one-time nonce | a salted PBKDF2 password hash |
| Can prepare / correct / reject / approve a verdict | ✅ yes | ❌ never (no key to sign with) |
| Where roles are assigned | **Users & Roles** → *Auditor allowlist* / *Administrators* | **Users & Roles** → *Accounts* |

| Role | Get it by | Can do |
|---|---|---|
| `admin` | `ADMIN_ADDRESSES` (bootstrap, cannot be removed) or granted at runtime | everything, incl. accounts, allowlists, status |
| `auditor` | a wallet added to the auditor allowlist | review (correct/reject) and approve verdicts |
| `participant` | default for any new identity | upload reports, submit forms, track own submissions (private while unverified) |

Roles are baked into the session at sign-in — after a change, sign out and in
again. Full model: [`docs/auth.md`](docs/auth.md).

## Utility scripts

```bash
.venv/bin/python scripts/make_sample_pdf.py  # (re)generate the sample PDF
.venv/bin/python scripts/make_large_sample_pdf.py  # generate the large RAG stress-test PDF (HELIOS)
./scripts/deploy_contract.sh  # deploy ESGRegistry to Polygon Amoy + write CONTRACT_ADDRESS
```

Setup keys (Alchemy RPC, gas wallet, deploy) are walked through in
[`docs/keys-and-accounts.md`](docs/keys-and-accounts.md).
