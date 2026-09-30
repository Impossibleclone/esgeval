# Authentication & RBAC (MetaMask)

Phase 6 implements the whitepaper's identity layer (§9 Identity & Trust, §11
Governance): **oracle-gated approvals** are enforced by an **auditor
allowlist**, and every wallet proves itself by signing a nonce with **MetaMask
(EIP-191 personal_sign)**, in exchange for a role-scoped session JWT.

## Roles

| Role | How you get it | Can do |
|---|---|---|
| `admin` | wallet listed in `ADMIN_ADDRESSES` env | everything, including managing the auditor allowlist |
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

The `session wallet == signing wallet` rule on audit approval stops a signed
payload from being replayed by a different logged-in wallet — the oracle
identity is the person in the allowlist.

## Auditors allowlist

- Bootstrap: an admin is any address in `ADMIN_ADDRESSES` (comma-separated,
  from `backend/.env`). In a real deployment set this to the deployer/oracle
  authority's wallet.
- Admins add/remove oracle wallets via the Auditors page (`/auditors` UI) or
  the API. Only allowlisted wallets resolve to the `auditor` role and can
  approve.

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
- Audit dashboard is gated to allowlisted auditors; the Auditors page to
  admins (read-only for auditors).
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