# Keys & Accounts — how to get everything you need

Status as of 2026-10-20 (verified live via `GET /system/status`):

| Item | State | Where it lives |
|---|---|---|
| `PINATA_API_KEY` + `PINATA_SECRET_API_KEY` | ✅ working | `backend/.env` |
| `GROQ_API_KEY` | ✅ working | `backend/.env` |
| `ADMIN_ADDRESSES` | ✅ 2 bootstrap admins | `backend/.env` |
| `JWT_SECRET` | ✅ real 32-byte secret | `backend/.env` |
| `CHAIN_PRIVATE_KEY` | ✅ gas wallet generated + funded | `backend/.env` + `~/.esgeval/chain_wallet.json` |
| `ALCHEMY_RPC_URL` | ✅ Polygon Amoy endpoint | `backend/.env` |
| `CONTRACT_ADDRESS` | ✅ **deployed on Amoy** | `backend/.env` → `0x273e78A5f9D8D8e05f1118Df0b5a76B00b8c1358` |
| Foundry (`forge`) | ✅ installed | `~/.config/.foundry/bin` |
| `ESGRegistry.sol` | ✅ compiles + **deployed** | `contracts/` |

**The chain path is live.** A verdict was committed on Polygon Amoy and read
back from the contract:

```
tx   0x093dd43cc1059d7e1525fccf05632409b4d254138891f1035b709958c72834cc
     status 1 · 400,874 gas · block 50,676,961
view https://amoy.polygonscan.com/tx/0x093dd43cc1059d7e1525fccf05632409b4d254138891f1035b709958c72834cc
```

This page is the reference for *doing it again* (a fresh machine, a new
deployment) — the two steps below are all a new environment needs.

---

## 1. `ALCHEMY_RPC_URL` — a Polygon Amoy RPC endpoint

**What it is:** the JSON-RPC endpoint the backend and the deploy script talk
to. It is not a secret you generate — it is a URL *issued* to you by a
provider, and it embeds your provider key (so treat it like a key).

### Option A — Alchemy (recommended, free tier)

1. Sign up: <https://www.alchemy.com/> (Google/GitHub login).
2. Dashboard → **Create App** → name it (e.g. `esgeval`) → **Create**.
3. Open the app's **Networks** tab
   (<https://dashboard.alchemy.com/apps> → your app → *Networks*):
   - if **Polygon Amoy** is not listed as *Enabled*, **enable it** — this is
     the step people miss, and the symptom is
     `MATIC_AMOY is not enabled for this app`;
   - then copy the **Polygon Amoy** RPC URL. It looks like:
     ```
     https://polygon-amoy.g.alchemy.com/v2/AbCdEf123456...
     ```
   - ⚠️ The **Ethereum** endpoint (`eth-mainnet…`) is the wrong network — the
     same key works for Amoy, only the hostname changes. The deploy script
     refuses an Ethereum URL.
4. Put it in `backend/.env`:
   ```
   ALCHEMY_RPC_URL=https://polygon-amoy.g.alchemy.com/v2/AbCdEf123456...
   ```
5. Check it:
   ```bash
   curl -s -X POST -H "Content-Type: application/json" \
     -d '{"jsonrpc":"2.0","method":"eth_chainId","params":[],"id":1}' \
     "$ALCHEMY_RPC_URL"
   ```
   → `{"jsonrpc":"2.0","id":1,"result":"0x13882"}` — `0x13882` = **80002 =
   Amoy**. If you get a different chain id, you picked the wrong network; if
   you get `MATIC_AMOY is not enabled for this app`, go back to step 3.

### Option B — a public endpoint (no signup)

Public Amoy RPCs exist, but they are rate-limited and sometimes geo-blocked
(this machine could not reach any of them on 2026-10-20):

```
https://rpc-amoy.polygon.technology
https://amoy.drpc.org
https://polygon-amoy.public.blastapi.io
```

Use Alchemy — it is what the project is wired for and what the docs assume.

---

## 2. The gas wallet — already generated, needs testnet POL

**What it is:** the wallet that *pays gas* for the commit transactions. It is
**not** an auditor wallet and it never signs verdicts — it only pays.

- Address: `0x9844D8C92176b2B9215027505C3dA1c5c80dcd56`
- Key: `backend/.env` → `CHAIN_PRIVATE_KEY` (and `~/.esgeval/chain_wallet.json`, mode 600)

**It needs Amoy POL (testnet, free):**

1. Open a faucet: <https://faucet.polygon.technology/> (pick the **Amoy**
   tab) or <https://amoy.thefaucet.io/>
2. Paste the address above, solve the captcha, request **0.5 POL** (that is
   hundreds of transactions' worth).
3. Check the balance:
   ```bash
   cast balance 0x9844D8C92176b2B9215027505C3dA1c5c80dcd56 --rpc-url "$ALCHEMY_RPC_URL"
   ```
   (or just re-run `./scripts/deploy_contract.sh --check`)

**Optional:** import the key into MetaMask (Account → Import) to watch the
balance and receive the faucet POL without a captcha round-trip.

---

## 3. `CONTRACT_ADDRESS` — one command

Once the RPC works and the wallet is funded:

```bash
./scripts/deploy_contract.sh            # deploy + write CONTRACT_ADDRESS
./scripts/deploy_contract.sh --watch    # wait for the faucet, then deploy
./scripts/deploy_contract.sh --check    # only check RPC + gas balance
```

`--watch` polls the balance every 15s for up to 30 minutes and deploys
automatically the moment the faucet lands — so you can start it, tap the
faucet, and walk away.

The script:

1. loads `backend/.env`,
2. derives the deployer address from `CHAIN_PRIVATE_KEY`,
3. checks the RPC is reachable and the wallet has gas,
4. runs `forge script script/Deploy.s.sol:DeployESGRegistry --broadcast`,
5. writes `CONTRACT_ADDRESS` back into `backend/.env`,
6. refreshes the ABI in `backend/app/contracts/esg_registry_abi.json`,
7. prints what to do next.

Then:

```bash
docker compose up -d backend
curl -s localhost:8000/health     # chain_configured should now be true
```

Approve a report from **/audit** — the row will carry a real `tx_hash` and
`onchain: true`, and **Public Ledger** (`/history`) reads it back from the
contract.

---

## 4. `JWT_SECRET` — already generated, how to rotate

Signs the session tokens (HS256). It is now a 32-byte random value in
`backend/.env` (the old value was the literal `dev-secret-change-me`).

To rotate:

```bash
.venv/bin/python -c "import secrets; print(secrets.token_hex(32))"
# paste into backend/.env → JWT_SECRET=…
docker compose up -d --force-recreate backend
```

Rotating invalidates every session (users sign in again). Never commit it.

---

## 5. `ADMIN_ADDRESSES` — who bootstraps as admin

A comma-separated list of wallet addresses that are **admin from the first
boot** (currently two, in `backend/.env`). They are always admin and cannot
be deleted through the API, so a runtime mistake can never lock you out.

To change it: edit `backend/.env` → `ADMIN_ADDRESSES=0x...,0x...` and
recreate the backend (`docker compose up -d --force-recreate backend`).
Extra admins can be granted in-app at **Users & Roles → Admins** without
touching the file.

---

## 6. Optional keys (not required to run)

| Key | Where to get it | What it adds |
|---|---|---|
| `PINATA_GATEWAY_URL` | — (default `https://gateway.pinata.cloud/ipfs`) | Which gateway serves pinned files. The app redirects `/ipfs/{cid}` here, so switching gateways is a one-line change |
| `PINATA_PUBLIC_PIN` | — (default `true`) | `true` = the CID is offered on the public IPFS network (any gateway can fetch it). `false` = Pinata's private network only — use it if a report must stay confidential |
| `POLYGONSCAN_API_KEY` | <https://polygonscan.com/apis> → create API key | Contract source verification on Polygonscan |
| `SMTP_*` / Resend / SendGrid | provider console | e-mail notifications on approval |
| `INFURA_RPC_URL` / `QUICKNODE_*` | provider console | RPC redundancy if Alchemy rate-limits |
| `SENTRY_DSN` | <https://sentry.io> | frontend/backend error reporting |
| `PINATA_JWT` (optional) | Pinata console | scoped, higher-rate IPFS pinning |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | provider console | alternative LLM (Groq already covers AI) |

None of these are needed for the demo; the app degrades gracefully without
them (see `GET /system/status` → `integrations`).

---

## 7. Verify everything at once

```bash
curl -s localhost:8000/health
# {"status":"ok","db":"connected","chain_configured":true,"pinata_configured":true,"groq_configured":true}

./scripts/deploy_contract.sh --check
# ✓ RPC reachable and the gas wallet is funded — ready to deploy.
```

| `chain_configured` | Meaning |
|---|---|
| `false` | RPC or contract address missing (steps 1 and 3) |
| `true` | the backend can commit verdicts on-chain |
