# ESG Evaluation on Blockchain with AI — Progress Report

**Date:** 2026-10-20 (live re-verified — stack restart, tests, frontend build, admin login)
**Run it:** `docker compose up` (db → backend → frontend). Frontend at `http://localhost:5173`, API at `http://localhost:8000`.

---

## 1. Status snapshot

| Area | Status |
|---|---|
| Data ingestion | ~75% — PDF upload ✅ · CSV/telemetry ❌ · structured forms ✅ · third-party API ❌ |
| AI analysis layer | ~95% — full **39-KPI E/S/G** LLM extraction (single-pass + RAG for large docs) + deterministic benchmark scoring with pillar breakdown |
| Blockchain layer | ~80% — contract, ABI, commit/read logic built; live commits need keys (see §4) |
| Frontend dashboards | ~95% — full operations UI: Company (ingestion), Form entry, Auditor, Submissions, Public ledger, **Users & Roles**, **KPI Registry**, **System Status** |
| Governance & trust | ~95% — oracle-gated MetaMask approvals ✅ · **RBAC (MetaMask login + auditor allowlist + roles) ✅** · DAO (future per whitepaper) |

**Bottom line:** Whitepaper **Phase 1 complete**, **Phase 2 ≈ 85%** (comparison tools remain), Phase 3–4 scoped as future work in the whitepaper itself.

## 2. Verified working (tested live)

- `docker compose up` — 3 services healthy (`/health` = ok, db connected, IPFS+Groq configured). **Re-verified 2026-10-20** after ~2 weeks idle: stack came up clean, embedding model warm (384-dim), live API (`/kpis`, `/reports`) serving, frontend `npm run build` ✓.
- **PDF path:** upload → Pinata pin → AI extraction → score → audit queue. Sample NOVA report (full E/S/G) scored 67 with all 3 pillars and `benchmark_used: true`.
- **Full E/S/G KPI set:** the extraction schema, scoring engine, structured form and `/kpis` API now share a single 39-KPI registry (E 40% · S 30% · G 30%), generated in `backend/app/services/kpi_registry.py`. Deterministic per-KPI curves cover absolute values, percentages and counts; missing metrics degrade to 0.
- **Form path:** `POST /submit_form` → structured JSON pinned to IPFS (proof-of-existence, verified on gateway) → same scoring engine → audit queue. Partial payloads accepted (missing KPIs = 0); bad values rejected (`422`).
- **Audit path:** auditor MetaMask-signs; server verifies EIP-191 signature before finalizing; invalid signatures rejected `401`. Live commits `tx_hash` when chain keys configured (else graceful `onchain: false`).
- **Public ledger:** `GET /history/{company}` reads on-chain via Alchemy, falls back to DB.
- **RBAC (Phase 6, new):** `POST /auth/nonce` → MetaMask EIP-191 signature → `POST /auth/verify` mints a role-scoped JWT (`admin` > `auditor` > `participant`). Roles resolve from `ADMIN_ADDRESSES` env + the `auditors` allowlist table (admin-managed via `GET/POST/DELETE /auditors`). `POST /report`, `/submit_form` and `/audit/approve` are now gated (audit approval additionally requires the session wallet == signing wallet). Submitter (`submitted_by`) and extraction strategy (`extraction_mode`) persist on every report. Frontend: sidebar wallet login + role badge, upload/forms gated, auditor-gated audit dashboard, admin-only Users & Roles page — verified end-to-end against the **live HTTP API** with real `eth_account` signatures: **18/18 e2e checks pass** (401 without token, admin/participant/auditor logins, allowlist CRUD + 403s, form provenance, mismatched-session 403, bad-signature 401, proper approval → `VERIFIED`).
- **Codebase:** standard FastAPI package (`backend/app/{api,services,models,schemas,config,database}`); self-healing DB migrations (adds new tables/columns to a persisted volume); pytest suite **84/84 green** (incl. RAG dispatch, pillar-fair retrieval, partial-output salvage, RBAC unit coverage, account/password-auth coverage and admin-management API tests — re-run 2026-10-20: 84 passed).
- **Login-first, role-aware SPA:** the app opens on a dedicated `/login` screen (MetaMask connect → sign in) and redirects there when signed out. After signing in, users land on a **role-aware Overview** — auditors/admins see the audit queue + allowlist stats, everyone gets the submission entry points — and the sidebar hides pages the current role cannot use (participants never see Audit/Allowlist; the backend still enforces every gate). Allowlist management is fully doable from the **Users & Roles** page; verified live with the dev admin key.
- **Two identity types + in-app role assignment (2026-10-20)** — the model is now explicit and documented: a **wallet** (MetaMask) proves identity by signature and can therefore approve; an **account** (username + password) proves identity with a password and can **never** approve. Both carry a role (`admin` > `auditor` > `participant`). New `users` table plus `POST /auth/register` · `POST /auth/login` · `GET/POST /users` · `PATCH /users/{id}` · `POST /users/{id}/password`; passwords stored as PBKDF2-HMAC-SHA256 (260k iterations, per-user salt) with a length/complexity policy, a common-password blocklist, lockout after 5 failed attempts (15 min) and enumeration-safe error messages. `POST /audit/approve` now also requires a **wallet** session (`require_wallet`) — separation of duties by construction, verified live (a password *admin* is refused with 403). The **Users & Roles** page gained an **Accounts** tab (create · change role · reset password · deactivate) and a *"How roles work here"* explainer panel; the login page gained a **MetaMask | Username** tab split with a self-registration flow. Verified live: **30/30 e2e checks** (`/tmp/opencode/accounts_e2e.py`) + **84/84 offline tests**.
- **Full operations UI (2026-09-30):** every management task is now operated in-app, no API/file edits. New pages: **Users & Roles** (`/roles`, tabs for auditor allowlist + admin wallets with bootstrap/runtime badges), **Submissions** (`/submissions`, whole pipeline newest-first, status filter chips, expandable score breakdown / verdict / provenance rows — participants are scoped server-side via `mine=true`), **KPI Registry** (`/kpis`, the live 39-KPI register grouped by pillar with weights) and **System Status** (`/status`, admin integration/config picture + DB counts; everyone sees the public `/health` baseline). Nav is grouped into Workspace / Governance / Explore sections.

## 3. Whitepaper coverage

| Whitepaper section | Coverage |
|---|---|
| §4 Core principles (immutability, auditability, AI, oracle, dashboards, multi-input) | Mostly ✅ · multi-input: doc + form ✅, API ❌ |
| §5 Architecture (ingestion, AI, blockchain, dashboards) | Ingestion partial (no CSV/telemetry/API) · rest ✅ |
| §6 Key features | Everything except form entry ❌→✅ (now done) and GraphQL |
| §7–8 Benefits & use cases | Carbon/diversity/compliance ✅ · comparison & ERP ❌ |
| §9 Technology stack | React+Tailwind+ethers ✅ · Solidity/EVM/IPFS/PG ✅ · **Node.js→FastAPI (intentional)** · MetaMask ✅ · **RBAC ✅ (new)** · GraphQL ❌ |
| §10 Workflow (9 steps) | Steps 1,3,5,6,8,9 ✅ · 2,4,7 conditional on chain config |
| §11 Governance | Oracles ✅ · **auditor allowlist + admin-managed RBAC ✅ (new)** · DAO (future) |
| §12 Roadmap | **Phase 1 ✅ · Phase 2 ≈80% · Phase 3 ≈30% · Phase 4 ❌** |

## 4. API keys — configured vs needed

| Key | Purpose | Status |
|---|---|---|
| `PINATA_API_KEY` + `PINATA_SECRET_API_KEY` | IPFS pinning (proof-of-existence) | ✅ configured |
| `GROQ_API_KEY` | AI KPI extraction | ✅ configured |
| `ALCHEMY_RPC_URL` | Polygon Amoy RPC gateway — required for **real on-chain commits** | ❌ **needed** (sign up free at alchemy.com, Polygon Amoy network) |
| `CHAIN_PRIVATE_KEY` | Gas-paying wallet that finalizes oracle verdicts | ❌ **needed** (deployer/backend wallet, keep secret) |
| `CONTRACT_ADDRESS` | Deployed `ESGRegistry` address (get via `forge script script/Deploy.s.sol`) | ❌ **needed** (not a key — deployment output) |
| `ADMIN_ADDRESSES` | Wallets that bootstrap as `admin` (non-removable; grants supersede the auditor allowlist). Additional admins are granted at runtime in-app (`/roles` → Administrators) | ✅ configured (dev key) — set to the real oracle authority in production |
| `JWT_SECRET` | Signs session JWTs (HS256) | 🟡 dev default — **override** in any shared deployment |
| `PASSWORD_AUTH_ENABLED` | Master switch for the username+password path | ✅ enabled — set `false` for a wallet-only deployment |
| `REGISTRATION_ENABLED` | Allow self sign-up from the login screen | ✅ enabled — set `false` for closed deployments (an admin then provisions every account) |
| `PASSWORD_MIN_LENGTH` · `LOGIN_MAX_ATTEMPTS` · `LOGIN_LOCKOUT_MINUTES` | Account password policy + brute-force lockout | ✅ 10 · 5 · 15 |
| `TRUSTED_ORIGINS` | Browser origins allowed to call the API | 🟡 `*` in dev — pin the real origin **and serve over HTTPS** in production |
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
- **Real-report hardening from live 274k-char test** (2026-10-02) — the user's actual **Infosys FY25 ESG report** (77 pages, 274,479 chars, 32 MB) exposed three gaps the synthetic stress test missed, now fixed and re-verified: (a) the coverage-sweep fallback picked only **4 chunks** (`budget_chars // 4000`) and couldn't cover a long report — it now fills the token budget with evenly spaced ~1k-char chunks; (b) the RAG context budget 18k → **22k chars** (~5.5k tokens, still under the 8k TPM cap) so the phase-1 coverage guarantee stops dropping KPI-best chunks — nonzero KPIs on the Infosys report went **5 → 9** and its run time **100s → 55s** (the RAG pass alone now clears the ≥6 threshold, no slow fallback); (c) when Groq's strict tool-output validation rejects a response for one missing key (the Infosys fallback had emitted 38/39 keys), the **`failed_generation` payload is salvaged** and merged instead of discarding the whole pass. Fallback pacing 40s → 55s for the larger context; **4 new tests** (salvage ×3, sweep spread) → **57/57 green**, committed locally (`6292679`). Rows: **#22** (pre-fix, 5 KPIs, score 33) and **#23** (post-fix, 9 KPIs, score 34) — both `AWAITING_AUDIT`, mode `rag`.
- **Pillar-fair retrieval (2026-10-02)** — a live probe answered *"could the pipeline extract more Social/Governance?"* (the user's point that Infosys, a services firm, is thin on environmental KPIs but dense on S/G): the report text provably contains the S/G themes and values (attrition 14%, ESAT, women in leadership, independent board, whistleblower policy, data privacy…), but `select_chunks` reserved per-KPI best chunks in **registry order (E→S→G)**, so the 22k-char budget was spent before most G queries got a chunk (G came back 1/12). Phase-1 now splits the budget across pillars using the registry weights (0.40/0.30/0.30) so the last pillar keeps a guaranteed slice, with the remainder still filled by global relevance (`build_rag_context` passes `(key, pillar, row)`; `queries=None` keeps legacy behaviour). Live on the Infosys report: **total 9 → 12 KPIs, G 1 → 3** (independent board 44.44%, stakeholder engagement recovered), `renewable_energy_pct_consumed: 78%` recovered in E, provisional score **33 → 38**, implied final **51**, `industry_index 7`. New offline test proves a G chunk now survives a tight budget; **58/58 green** (`6d5c31f`). Row **#24** (`AWAITING_AUDIT`, mode `rag`).
- **RBAC — MetaMask login + auditor allowlist** (2026-09-30) — `POST /auth/nonce` issues a one-time challenge (10-min expiry, single active nonce, supersedes old); `POST /auth/verify` recovers the EIP-191 signer (eth_account), requires it to match the claimed address, and mints a role-scoped JWT (HS256, `ADMIN_ADDRESSES` env + `admins` table > `auditors` allowlist > participant). All mutating endpoints gated; `/audit/approve` additionally enforces session wallet == signing wallet; `submitted_by` + `extraction_mode` persisted for the audit trail. Frontend: sidebar wallet panel with role badge, gated upload/forms/audit/roles pages, users & roles management UI. The backend suite covers full nonce→sign→verify→role unit coverage (58 tests all green).
- **Runtime admin management** (2026-09-30) — new `admins` table (self-healing migration) + `GET/POST/DELETE /admins`: grant/revoke the admin role in-app without editing `ADMIN_ADDRESSES` (env stays the non-removable bootstrap, so the last admin can never be locked out; removing the final admin without env fallback is refused 409). `GET /reports` gained `status=ALL` + `mine=true` (newest-first) for the Submissions page; `GET /system/status` (admin-only) powers the Status page. Verified live (`/tmp/opencode/live_admin_e2e.py`) + 12 new offline tests.
- **Dual-identity authentication (2026-10-20)** — MetaMask **and** username/password login sharing one role system, with account management (create · role · reset password · deactivate) done in-app from **Users & Roles → Accounts**; approval is wallet-only by construction. Passwords are PBKDF2-HMAC-SHA256 salted hashes with policy, lockout and enumeration-safe errors. New `docs/auth.md` sections: identity types, where each role is assigned, what a bootstrap admin is, and a **10-item production-hardening checklist** for the auth layer.

## 6. Gaps & next steps

1. **Third-party ingestion API** — `POST /api/submit` (JSON/CSV from ERP/HR) + API-key authentication. *(whitepaper §5.1, §6)*
2. **Real chain enablement** — deploy `ESGRegistry` to Amoy, set the three keys above. *(turns workflow steps 4 & 7 green)*
3. **Comparison tooling** — per-company history + peer comparison for investors/regulators. *(Phase 2)*
4. **CSV upload endpoint** — emissions/energy logs. *(§5.1)*
5. **Regulator tools & AI explainability** (Phase 3) — which KPI dragged the score, per-KPI benchmark context.
6. **Auth hardening (partly done)** — done: username/password path with salted PBKDF2 hashing, password policy, lockout, enumeration-safe errors, wallet-only approval, non-removable bootstrap admin, last-admin protection. Still open: revocation list / short-TTL auditor tokens so allowlist changes take effect immediately; MFA for admins; bind `company_id` to a wallet (company identity); DAO-style governance of the allowlist. *(§11, future)*
7. **Multi-pass extraction for very large reports** — raise recall beyond the ~22k-char single-request window (8k/TPM free-tier cap) for 200k+-char documents: several paced calls over disjoint sections, merged with the existing first-non-zero-wins logic. *(surfaced by the Infosys test — remaining misses were outside the window, not absent from the report)*
8. **Production deployment hardening** — TLS + pinned `TRUSTED_ORIGINS`, `JWT_SECRET` from a secret manager, Docker secrets instead of `.env` on disk, Alembic migrations instead of the self-healing DDL, background worker for the long LLM extraction (today it runs inside the request), structured logs + request IDs, DB backups, CI on the pytest suite. The auth-specific half of this list is in `docs/auth.md` §8.

## 7. Demo data (current runtime DB)

Reports in the audit queue: NOVA (#1, 61), SMPL (#2), MYCOMPANY (#3), RCHK2 (#4), FYP (#5), EVERGREEN (#6, form), NOVA39 (#7, full E/S/G sample PDF, 67), FYP39 (#8, 39-KPI form demo, 43). At least one report has completed the approved/verified flow via MetaMask. Legacy rows (#1–6) still display via the frontend's legacy key aliases.

RAG-path smoke rows from 2026-09-30: NOVA #17 (single-pass, 67, 36/39 KPIs), HELIOS #19 (RAG with coverage guarantee, 68, **39/39 KPIs exact**). Superseded row #18 was removed.

Snapshot re-verified live on 2026-10-02 (stack recreated after ~45h downtime): **18 reports — 17 `AWAITING_AUDIT`, 1 `VERIFIED`** · **2 auditors** (Demo Auditor + user wallet) · **1 bootstrap admin, 0 runtime admins** · `admins` table present via self-healing migration. Pipeline, `/health`, frontend and admin APIs all healthy after restart.

Real-report test on 2026-10-02: the user's **Infosys FY25 ESG report** (`sample_reports/infosys-esg-report-2024-25.pdf`, 77 pages / 274k chars) ran live twice — **#22** pre-hardening-fix (100s, **5 KPIs** nonzero, score 33) and **#23** post-fix (55s, **9 KPIs** nonzero, score 34). Both `AWAITING_AUDIT`, `extraction_mode: rag`, pinned to IPFS. The 32 MB PDF stays out of git; the sample dir itself is tracked.

S/G follow-up on 2026-10-02: after **pillar-fair retrieval**, **#24** extracted **12 KPIs** non-zero (E 3 · S 6 · **G 3**, up from G 1) in 71s, provisional score **38**, implied final **51**. The report genuinely lacks many E metrics (tech/services company) but carries the S/G data — a probe confirmed training hours, CSR/charitable donations, health coverage, governance policies, whistleblower policy, data privacy, risk management are all discussed in the text; the single-call 22k-char window (8k/TPM free-tier cap) is the remaining recall ceiling, not the report contents.

**Current runtime state (re-verified 2026-10-20, stack restarted after ~2 weeks idle):** **21 reports — 20 `AWAITING_AUDIT`, 1 `VERIFIED`** (INFY24 rows #22/#23/#24 unchanged, newest) · **2 auditors** · **2 bootstrap admins, 0 runtime admins** · **0 accounts** (the `users` table exists; e2e probe accounts were removed) · pipeline healthy (`/health` ok, IPFS + Groq configured, embeddings warm).

RBAC demo state: `ADMIN_ADDRESSES` (in `backend/.env`) now carries **two bootstrap dev wallets** — the original `0xe37…c961` (its key file was lost to a system `/tmp` cleanup on 2026-10-20; harmless unless it was imported into MetaMask) plus a **fresh 2026-10-20 wallet** whose key is stored at `~/.esgeval/dev_admin_key.txt` (mode 600, outside the repo *and* outside `/tmp`). Verified live after the restore: nonce → sign → verify mints `role=admin`, `/system/status` → 200 (`/tmp/opencode/admin_login_check.py`). The `auth_nonces`, `auditors` and `admins` tables exist via self-healing migration. The allowlist still holds the seeded **Demo Auditor** (`0x9013…c5c6`) and the user's own wallet — but the Demo Auditor's *key* was lost to the same cleanup, so either approve live from the user's MetaMask (already auditor) or add a fresh auditor with a known key from **Users & Roles → Add auditor** using an admin session. Manage roles in-app (`/roles`) or via `GET/POST/DELETE /auditors` + `/admins`; role changes apply after sign-out/sign-in (role is baked into the JWT). Historical live e2e runs (auth **18/18**, admin all-checks) created temporary `AUTHTEST` reports (#20, #21) and throwaway auditors/admins during verification; those artifacts were deleted afterwards, and the one-off scripts themselves lived in `/tmp/opencode` (since cleaned — their check results remain recorded in §5).
