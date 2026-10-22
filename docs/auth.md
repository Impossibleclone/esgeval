# Authentication, Identity Types & RBAC

Phase 6 implements the whitepaper's identity layer (§9 Identity & Trust, §11
Governance): **oracle-gated approvals** are enforced by an **auditor
allowlist**, and every identity proves itself — a **wallet** by signing a nonce
with **MetaMask (EIP-191 personal_sign)**, an **account** by a username and
password — in exchange for a role-scoped session JWT.

---

## 1. Two identity types (this is the part that usually confuses people)

The platform separates **who you are** from **what you may do**:

| Identity type | Sign-in | Proves identity by | Can sign a verdict? | Stored as |
|---|---|---|---|---|
| **Wallet** | MetaMask | an EIP-191 signature over a one-time nonce | ✅ yes | `0x…` address |
| **Account** | username + password | a password (PBKDF2-HMAC-SHA256, salted) | ❌ never | `users` table row |

Both identity types carry a **role**, and both are managed from the app
(**Users & Roles**, `/roles`).

> **Why the split?** Approving a report is a *cryptographic* act: the verdict is
> signed with the auditor's wallet, and that signature — which now commits to
> the IPFS verdict manifest — is what the chain and the public ledger attest to.
> A password account has no key to sign with, so it can never approve —
> separation of duties by construction, not by policy. Conversely, company staff
> who only upload reports should not be forced to install a browser extension
> and manage a seed phrase.

**Rule of thumb:** if the person must *approve* or *attest*, they need a wallet.
If they only *use* the platform, a username account is enough.

---

## 2. Roles

| Role | How you get it | Can do |
|---|---|---|
| `admin` | bootstrapped in `ADMIN_ADDRESSES` env **or** granted at runtime by another admin (`POST /admins`, or the **Administrators** tab) | everything, including managing auditors, admins and accounts |
| `auditor` | **wallet** added by an admin (`POST /auditors`, the **Auditor allowlist** tab) | prepare/correct/reject/approve reports (`/audit/*`), view allowlists |
| `participant` | default for any new identity (new wallet, new account, self-registration) | upload reports (`POST /report`), submit forms (`POST /submit_form`), see their own submissions, read verified public data |

Roles resolve deterministically: **admin > auditor > participant**. Admin is
the only superset role. The verified public ledger (`/history*`), `/kpis` and
`/health` stay anonymous — that is a feature, per the whitepaper. **Unverified
company data does not:** `/reports` and `/report/{id}` require a session, and a
participant can only see their own records.

Password accounts may hold **`participant`** or **`admin`** only. The `auditor`
role is deliberately refused for them (the API answers `400` with that
explanation) because an auditor without a wallet could never exercise it.

---

## 3. Where do I assign a role?

Everything is done in the app — **Users & Roles** (`/roles`), no file edits:

| I want to… | Do this | Backend |
|---|---|---|
| let a **wallet** approve verdicts | **Auditor allowlist** tab → paste the wallet → *Add auditor* | `POST /auditors` |
| give a **wallet** full governance | **Administrators** tab → paste the wallet → *Grant admin* | `POST /admins` |
| give a **person** an account | **Accounts** tab → *Create an account* (username, password, role) | `POST /users` |
| change an account's role | **Accounts** tab → the role dropdown on the row | `PATCH /users/{id}` |
| reset someone's password | **Accounts** tab → *Password* on the row | `POST /users/{id}/password` |
| cut someone's access | **Accounts** tab → *Deactivate* (the row is kept for the audit trail) | `PATCH /users/{id}` |

Accounts can also **sign themselves up** from the login screen (*Create an
account*) — they always start as `participant`, and an admin promotes them.
Close that door with `REGISTRATION_ENABLED=false`.

The same screen carries a **"How roles work here"** panel so the model is
explained where it is used, not only in this document.

### What is a *bootstrap* admin?

`ADMIN_ADDRESSES` (in `backend/.env`) is a comma-separated list of wallet
addresses that are **admin from the first boot**. It exists for one reason:
*somebody must be able to grant the very first roles* — otherwise a fresh
deployment would have nobody who can add auditors or admins.

- Bootstrap admins are **always** admin (they do not need a row anywhere).
- They **cannot be removed through the API** — `DELETE /admins/0x…` answers
  `409` — so a runtime mistake can never lock the last administrator out.
- They are shown with a **"Bootstrap · env"** badge in the UI.
- Additional admins are granted at runtime (`admins` table, in-app) and *can*
  be revoked.

**Revoking yourself:** you cannot remove the last admin. If you demote the
final admin, the API answers `409` rather than locking the platform.

---

## 4. Login flows

### Wallet (MetaMask)

```
 Wallet (MetaMask)               Backend
 ────────────────                ───────
 POST /auth/nonce {address} ──►  issues one-time nonce (10-min expiry,
                                 supersedes any previous unused nonce)
 ◄───────── {nonce, message}     message = "ESG Eval — Authentication\nNonce: x"
 signer.signMessage(message)
 POST /auth/verify {address,     recovers signer (eth_account), requires
                 signature} ──►  signer == address AND active nonce
 ◄───────── {token, role}        mints JWT {sub, role, auth_type:"wallet",
                                  iat, exp} (HS256)
```

- The **exact message** comes from the server, so the frontend never
  reconstructs it — no drift between sign and verify.
- Nonces are **single-use**: the verified row is marked used regardless of
  outcome, and requesting a new nonce invalidates any old one.
- The JWT (default 12h, `JWT_TTL_HOURS`) is attached as
  `Authorization: Bearer <token>`.

### Account (username + password)

```
 POST /auth/register {username, password, email?}   → creates a participant
                                                       account + signs in
 POST /auth/login    {username, password}             → {token, role, username}
```

The password path is hardened:

| Control | Behaviour |
|---|---|
| Storage | PBKDF2-HMAC-SHA256, 260k iterations, 16-byte random salt, constant-time compare. Never stored or logged in plain text. |
| Policy | ≥ `PASSWORD_MIN_LENGTH` (default 10), max 128, not a common password, must not contain the username, not highly repetitive. |
| Lockout | `LOGIN_MAX_ATTEMPTS` (default 5) consecutive failures → locked for `LOGIN_LOCKOUT_MINUTES` (default 15). |
| Enumeration | Unknown user and wrong password return the identical message; the unknown-user path still runs a hash so timing does not leak it. |
| Deactivation | A deactivated account cannot sign in (`401`); the row is kept for the audit trail. |

The JWT for an account session carries `auth_type: "password"` and the
username; the backend refuses any signing action for such a session
(`403 … requires a MetaMask wallet session`).

---

## 5. Enforcement (backend)

`backend/app/api/deps.py`:

- `require_auth` — 401 without a valid JWT.
- `require_roles("auditor")` — 403 unless auditor (admins always pass).
- `require_roles("admin")` — allowlist / account management only.
- `require_wallet` — 403 for a password session (wallet-backed review actions:
  prepare/correct/reject/approve).
- `identity_label` — the audit-trail identity of a session (username or wallet),
  stored in `esg_reports.submitted_by`.

| Endpoint | Gate |
|---|---|
| `POST /report`, `POST /submit_form` | any authenticated identity (submitter recorded as `submitted_by`) |
| `GET /reports`, `GET /report/{id}` | any authenticated identity; participants only see their own records (verified records are readable by any signed-in user) |
| `GET /history*`, `GET /kpis`, `GET /health` | public (no token) |
| `POST /audit/prepare/{id}`, `/audit/correct`, `/audit/reject` | `auditor` role **and** a **wallet** session |
| `POST /audit/approve` | `auditor` role **and** a **wallet** session **and** the session wallet must equal the signing wallet in the approval payload |
| `GET/POST/DELETE /auditors` | view: auditor/admin · write: admin |
| `GET/POST/DELETE /admins` | view: auditor/admin · write: admin (bootstrap env admins are not removable → 409) |
| `GET/POST/PATCH /users`, `POST /users/{id}/password` | `admin` |
| `GET /system/status` | `admin` |
| `POST /auth/register`, `POST /auth/login` | public (toggleable) |

The `session wallet == signing wallet` rule on audit approval stops a signed
payload from being replayed by a different logged-in wallet; because the
signature also binds the verdict manifest CID, a stale verdict cannot be
replayed after a correction. The review actions (`prepare`/`correct`/`reject`)
require a wallet session for the same reason: they change or attest the verdict.

Roles are baked into the JWT at sign-in, so **a role change needs a sign-out
and sign-in** to take effect (the UI says so on every screen that changes
roles).

---

## 6. Demo: logging in as admin

The dev environment boots one bootstrap admin from `ADMIN_ADDRESSES`.
Two ways to get an admin session in the UI:

1. **Use the bootstrap admin wallet.** Import the dev admin private key into
   MetaMask (Add account/Import account), make it the **currently selected**
   account, then sign in — the Overview shows the `ADMIN` badge and the full
   governance nav. The current dev key is stored **outside the repo and
   outside `/tmp`** (so it survives temp cleanups) at
   `~/.esgeval/dev_admin_key.txt` (mode 600 — dev only, never ship it).

   `ADMIN_ADDRESSES` in `backend/.env` holds the bootstrap wallets
   (comma-separated). If a key is ever lost, generate a fresh wallet,
   **append** its address to that list, and recreate the backend
   (`docker compose up -d --force-recreate backend` — env-file changes need a
   recreate; a plain `restart` keeps the old env).
2. **Grant your own wallet.** Sign in with the bootstrap admin once, then
   **Users & Roles → Administrators → Grant admin** and paste your wallet
   address. `POST /admins` does the same thing via API. Switch MetaMask back
   to your account, **sign out** and **sign in again** — the fresh JWT now
   carries `admin`.
3. **Use a password account instead.** An admin can create one from
   **Users & Roles → Accounts → Create an account** with role `admin`; it can
   do everything an admin wallet can **except** approve a verdict (no key to
   sign with) — which is exactly the separation of duties a production system
   wants.

To switch identities between wallets, switch the **active account in
MetaMask** — the app uses the account MetaMask reports as selected
(`eth_accounts`-first), so re-running "Connect" does not change the wallet.

---

## 7. Frontend

- **Login-first app:** the SPA redirects to `/login` until a session exists.
  The login page offers **two tabs** — *MetaMask* (auditors/admins) and
  *Username* (everyone else, with a *Create an account* flow). After signing
  in, the user lands on a **role-aware Overview** (`/`): auditors/admins see
  the audit queue and allowlist stats, everyone sees the submission entry
  points. The sidebar navigation is filtered by role too — participants never
  see Audit/Allowlist items, and the underlying pages re-enforce the gate
  server-side regardless.
- The sidebar shows an **Identity · RBAC** panel: identity (short wallet
  address or username), role badge, sign out. The token lives in
  `localStorage`, attached to every request by an axios interceptor
  (`frontend/src/lib/auth.js`); a 401 clears it.
- Upload/Form pages disable submit until signed in; **Submissions** shows a
  sign-in gate (unverified data is private) and surfaces rejected/corrected
  states with the auditor's note.
- Audit dashboard is gated to allowlisted auditors; a password session sees a
  clear "Wallet sign-in required to review" notice instead of a dead button.
  The **Users & Roles** page (`/roles`) is admin-managed (read-only for
  auditors) and manages the auditor allowlist, the runtime admin list and
  username accounts in one screen.
- Every workspace page is operated from the app: **Submissions** (`/submissions`,
  full pipeline with filters, score breakdowns, verdict & provenance — participants
  are scoped server-side to their own records), **KPI Registry** (`/kpis`, the live
  39-KPI register served by the backend) and **System Status** (`/status`, admin
  integration/config picture; everyone gets the public `/health` baseline).
  Secrets are never rendered — only whether each capability is configured.
- `POST /audit/approve` still requires the MetaMask wallet signature over the
  report payload (now including the verdict manifest CID), and *also* the
  session JWT — both must be the same wallet. Corrections and rejections also
  require a wallet session and are attributed in the audit trail.
- **MetaMask connection** is centralized in `connectSigner()`
  (`frontend/src/lib/auth.js`): it checks `eth_accounts` **first** and only
  sends the `eth_requestAccounts` prompt when the origin is not yet approved
  (guarded against re-entry). This avoids MetaMask's `-32002 "already
  pending"` collision, which used to make sign-in silently fail when a
  leftover connection popup from an earlier attempt (dismissed but never
  cancelled — it survives page refreshes) collided with a new click. If
  `-32002` still appears, the UI explains that the pending Connect/Sign
  popup must be approved or cancelled from the MetaMask extension itself
  (fox icon), and to close other tabs of the app.

---

## 8. Production hardening checklist (auth)

The prototype is honest about its scope. Before a real deployment:

| # | Item | Current state | Target |
|---|---|---|---|
| 1 | `JWT_SECRET` | generated 32-byte secret in `backend/.env` (not committed) | move to a secret manager; rotate = sign everyone out |
| 2 | Token revocation | stateless JWT, role frozen at sign-in | short-lived access token + refresh token, or a revocation list |
| 3 | HTTPS | none (localhost HTTP) | TLS termination (reverse proxy) + `TRUSTED_ORIGINS` pinned to the real origin |
| 4 | Rate limiting | per-account lockout only | IP/endpoint rate limit at the proxy, plus the account lockout here |
| 5 | MFA | none | required for admins (wallet signature *is* the second factor for auditors) |
| 6 | Audit log of role changes | implicit in the tables | append-only `role_events` table (who granted what, when, from where) |
| 7 | Company identity | `company_id` is a free string | bind a `company_id` to an identity so one company cannot file as another |
| 8 | Secret storage | `.env` on disk | Docker/Kubernetes secrets, a managed vault, automatic rotation |
| 9 | Password hygiene | PBKDF2 + policy + lockout | optional: breached-password check (HIBP k-anonymity), forced rotation on reset |
| 10 | Sessions | 12h token, no server-side view | session table + "sign out everywhere", device/IP log |

The rest of the platform's production checklist (migrations, workers, logging,
observability, backups, CI) lives in [development.md](development.md) and the
gaps list in `progress.md`.

## 9. Error hygiene (what the user sees when something breaks)

An error message is part of the product: it must be readable, and it must not
leak internals. Two rules are enforced by code, not by convention:

**Frontend** — `frontend/src/lib/errors.js` is the only place that turns a
thrown value into text. A rejected MetaMask prompt used to render the whole
ethers dump (`user rejected action (action="signMessage", reason="rejected",
info={ "error": { "code": 4001, "data": { … } }, code=ACTION_REJECTED …})`);
it now renders one sentence:

> You rejected the request in MetaMask — nothing was signed. Click the button again when you are ready.

The mapper also handles: server `detail` strings (used verbatim), FastAPI 422
lists (folded into one sentence), unreachable-API, unknown errors (fallback,
never a dump) and over-long messages (capped). Every page routes its errors
through it — there are no `err.message` reads left in the UI.

**Backend** — `backend/app/services/safe_errors.py` guarantees that no URL,
API key, provider body, private key or traceback can reach a client. The
chain service is the reason this exists: a web3 failure embeds the Alchemy
RPC URL, and that URL *is* the API key. Upstream failures are logged
server-side (redacted) and answered with a clean 502. A global handler in
`app.main` turns any unhandled error into `500 {"detail": "Internal server
error. The failure was logged server-side."}`.

Both are covered by tests: `backend/tests/test_error_sanitization.py` and
`frontend/tests/errors.test.mjs` (which pins the exact MetaMask dump from a
real rejection).
