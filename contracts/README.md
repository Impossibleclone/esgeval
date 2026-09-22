# ESGRegistry — Polygon Amoy Testnet Contract

`ESGRegistry.sol` is the immutable on-chain ledger for verified ESG reports.
After a Human Auditor signs a provisional score with MetaMask, the FastAPI
backend routes a transaction through Alchemy that calls `logReport`, etching:

- the **final verified score** (0–100)
- the **IPFS CID** of the original audited PDF
- the **auditor's wallet address** (+ signature)

onto the Polygon Amoy testnet.

## Prerequisites

- [Foundry](https://book.getfoundry.sh/getting-started/installation)
- An [Alchemy](https://www.alchemy.com/) app on **Polygon Amoy** (or any Amoy RPC)
- A funded Amoy wallet (get test MATIC from a faucet)
- An Alchemy or L1 node for deployment

## Setup

```bash
cd contracts

# install forge-std
forge install foundry-rs/forge-std

# build (outputs ABI to out/ESGRegistry.sol/ESGRegistry.json)
forge build
```

## Deploy to Amoy

```bash
export PRIVATE_KEY=0x<deployer-key>        # gas payer & contract owner
export ALCHEMY_RPC_URL=https://polygon-amoy.g.alchemy.com/v2/<your-key>

forge script script/Deploy.s.sol:DeployESGRegistry \
  --rpc-url $ALCHEMY_RPC_URL \
  --broadcast \
  --verify
```

The deployed address is written to `contracts/deploy-address.txt` and printed
to the console. Copy it into `backend/.env`:

```env
ALCHEMY_RPC_URL=https://polygon-amoy.g.alchemy.com/v2/<your-key>
CONTRACT_ADDRESS=0x<deployed-address>
CHAIN_PRIVATE_KEY=<deployer-private-key-hex-without-0x>
```

## Contract interface

| Function | Description |
| --- | --- |
| `logReport(companyId, score, ipfsCid, auditor, signature)` | Commit a verified report (owner only, one CID per report) |
| `getCompanyHistory(companyId)` | Read all immutable records for a company |
| `reportCount(companyId)` | Number of on-chain records for a company |

## ABI for the backend

The backend reads `backend/app/contracts/esg_registry_abi.json`. After `forge build`,
regenerate it from the build artifact:

```bash
forge inspect src/ESGRegistry.sol:ESGRegistry abi > ../backend/app/contracts/esg_registry_abi.json
```

## Note

Contract address and ABI must match what the backend is configured with, or
the audit approval will reject the commit. If the chain keys are not set in
`backend/.env`, the backend still verifies the auditor's signature and marks
the report VERIFIED in the database — the on-chain commit is simply skipped
(`onchain: false`) so the prototype runs end-to-end locally.