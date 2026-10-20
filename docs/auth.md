# Authentication & RBAC (MetaMask)

Phase 6 implements the whitepaper's identity layer (§9 Identity & Trust, §11
Governance): **oracle-gated approvals** are enforced by an **auditor
allowlist**, and every wallet proves itself by signing a nonce with **MetaMask
(EIP-191 personal_sign)**, in exchange for a role-scoped session JWT.

## Roles

| Role | How you get it | Can do |
|---|---|---|
| `admin` | bootstrapped in `ADMIN_ADDRESSES` env **or** granted at runtime by another admin (`POST /admins`) | everything, including managing auditors & admins |
| `auditor` | wallet added by an admin (`POST /auditors`) | approve reports (`POST /audit/approve`), view allowlist |
| `participant` | any verified wallet | upload reports (`POST /report`), submit forms (`POST /submit_form`), read public data |

Roles resolve deterministically: **admin > auditor > participant**. Admin is
the only superset role. Public GET endpoints (history, `/kpis`, `/health`)
stay anonymous — the public ledger is a feature, per the whitepaper.

## Login flow

```
 Wallet (MetaMask)               Backend
 ────────────────                ───────
 POST /auth/nonce {address} ──►  issues one-time nonce (10-min expiry,
                                 supersedes any previous unused nonce)
 ◄───────── {nonce, message}     message = "ESG Eval — Authentication\nNonce: x"
 signer.signMessage(message)
 POST /auth/verify {address,     recovers signer (eth_account), requires
                 signature} ──►  signer == address AND active nonce
 ◄───────── {token, role}        mints JWT {sub, role, iat, exp} (HS256)
```

- The **exact message** comes from the server, so the frontend never
  reconstructs it — no drift between sign and verify.
- Nonces are **single-use**: the verified row is marked used regardless of
  outcome, and requesting a new nonce invalidates any old one.
- The JWT (default 12h, `JWT_TTL_HOURS`) is attached as
  `Authorization: Bearer <token>`.

## Enforcement (backend)

`backend/app/api/deps.py`:

- `require_auth` — 401 without a valid JWT.
- `require_roles("auditor")` — 403 unless auditor (admins always pass).
- `require_roles("admin")` — allowlist management only.

| Endpoint | Gate |
|---|---|
| `POST /report`, `POST /submit_form` | any authenticated wallet (submitter is recorded as `submitted_by`) |
| `POST /audit/approve` | `auditor` role **and** the session wallet must equal the signing wallet in the approval payload |
| `GET/POST/DELETE /auditors` | view: auditor/admin · write: admin |
| `GET/POST/DELETE /admins` | view: auditor/admin · write: admin (bootstrap env admins are not removable → 409) |
| `GET /system/status` | `admin` |

The `session wallet == signing wallet` rule on audit approval stops a signed
payload from being replayed by a different logged-in wallet — the oracle
identity is the person in the allowlist.

## Auditors & Admins allowlists

- **Bootstrap:** an admin is any address in `ADMIN_ADDRESSES` (comma-separated,
  from `backend/.env`). In a real deployment set this to the deployer/oracle
  authority's wallet. Bootstrap admins are always admin and cannot be removed
  through the API (409), so a runtime mistake can never lock the last
  administrator out.
- **Runtime:** admins grant/revoke the admin role in-app (`POST/DELETE
  /admins`, stored in the `admins` table) — no config file edits. A wallet is
  admin if it is bootstrapped **or** in the table. Removing the last admin
  (when there is no env fallback) is refused (409).
- Admins add/remove oracle wallets via the **Users & Roles** page (`/roles`
  UI) or the API. Only allowlisted wallets resolve to the `auditor` role and
  can approve.
- Role changes bake into the JWT at sign-in — a granted/revoked wallet must
  sign out and sign back in to pick up the change.

## Demo: logging in as admin

The dev environment boots one bootstrap admin from `ADMIN_ADDRESSES`.
Two ways to get an admin session in the UI:

1. **Use a bootstrap admin wallet.** Import the dev admin private key into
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

To switch identities between wallets, switch the **active account in
MetaMask** — the app uses the account MetaMask reports as selected
(`eth_accounts`-first), so re-running "Connect" does not change the wallet.

## Frontend

- **Login-first app:** the SPA redirects to `/login` until a MetaMask session
  exists. The login page explains the flow and the three roles; after signing
  in, the user lands on a **role-aware Overview** (`/`): auditors/admins see
  the audit queue and allowlist stats, everyone sees the submission
  entry points. The sidebar navigation is filtered by role too —
  participants never see Audit/Allowlist items, and the underlying pages
  re-enforce the gate server-side regardless.
- The sidebar shows an **Identity · RBAC** panel: connect → sign → role badge
  → sign out. The token lives in `localStorage`, attached to every request by
  an axios interceptor (`frontend/src/lib/auth.js`); a 401 clears it.
- Upload/Form pages disable submit until signed in.
- Audit dashboard is gated to allowlisted auditors; the **Users & Roles**
  page (`/roles`) to admins (read-only for auditors). It manages both the
  auditor allowlist and the runtime admin list in one screen.
- Every workspace page is operated from the app: **Submissions** (`/submissions`,
  full pipeline with filters, score breakdowns, verdict & provenance — participants
  are scoped server-side to their own records), **KPI Registry** (`/kpis`, the live
  39-KPI register served by the backend) and **System Status** (`/status`, admin
  integration/config picture; everyone gets the public `/health` baseline).
  Secrets are never rendered — only whether each capability is configured.
- `POST /audit/approve` still requires the MetaMask wallet signature over the
  report payload (unchanged), and now *also* the session JWT — both must be
  the same wallet.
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

## Security notes / future work

- `JWT_SECRET` must be overridden outside local dev. Tokens are HS256 and
  stateless; role changes (e.g. removing an auditor) take effect at the next
  sign-in (or token expiry). A revocation list / short TTL for the auditor
  role is the natural hardening step.
- Company identity (binding a `company_id` to a wallet) is not yet modelled —
  any participant can upload on behalf of any company string, which mirrors
  the current prototype scope. DAO-style governance of the allowlist is future
  work per the whitepaper.