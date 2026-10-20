#!/usr/bin/env bash
# Deploy the ESGRegistry contract to Polygon Amoy and wire it into the backend.
#
#   ./scripts/deploy_contract.sh            # deploy + write CONTRACT_ADDRESS
#   ./scripts/deploy_contract.sh --check    # only check RPC + gas balance
#
# Requires (in backend/.env):
#   ALCHEMY_RPC_URL   — a Polygon Amoy JSON-RPC endpoint (docs/keys-and-accounts.md)
#   CHAIN_PRIVATE_KEY — the gas wallet that pays for the deployment
#
# Writes: CONTRACT_ADDRESS in backend/.env and a fresh ABI in
# backend/app/contracts/esg_registry_abi.json.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$ROOT/backend/.env"
CONTRACTS="$ROOT/contracts"

# Foundry lives in ~/.foundry/bin (standard) or ~/.config/.foundry/bin.
for candidate in "$HOME/.foundry/bin" "$HOME/.config/.foundry/bin"; do
  [ -d "$candidate" ] && export PATH="$candidate:$PATH"
done

if ! command -v forge >/dev/null 2>&1; then
  echo "✗ forge not found. Install Foundry:  curl -L https://foundry.paradigm.xyz | bash && foundryup"
  exit 1
fi

if [ ! -f "$ENV_FILE" ]; then
  echo "✗ $ENV_FILE not found"
  exit 1
fi

# Load backend/.env into the environment (KEY=VALUE lines only).
set -a
# shellcheck disable=SC1090
source <(grep -E '^[A-Za-z_][A-Za-z0-9_]*=' "$ENV_FILE")
set +a

RPC="${ALCHEMY_RPC_URL:-}"
if [ -z "$RPC" ]; then
  echo "✗ ALCHEMY_RPC_URL is empty."
  echo "  Get a free Polygon Amoy RPC: https://www.alchemy.com/ → Create app → Polygon → Amoy"
  echo "  The endpoint must be https://polygon-amoy.g.alchemy.com/v2/<KEY>"
  echo "  (a public endpoint works too — see docs/keys-and-accounts.md)"
  exit 1
fi

case "$RPC" in
  *eth-mainnet*|*eth-sepolia*)
    echo "✗ That endpoint points at an Ethereum network."
    echo "  This project deploys to Polygon Amoy — use:"
    echo "    https://polygon-amoy.g.alchemy.com/v2/<KEY>"
    exit 1
    ;;
esac

KEY="${CHAIN_PRIVATE_KEY:-}"
if [ -z "$KEY" ]; then
  echo "✗ CHAIN_PRIVATE_KEY is empty (the gas wallet that pays for the deploy)."
  exit 1
fi

DEPLOYER="$(cast wallet address --private-key "$KEY")"
echo "Deployer : $DEPLOYER"
echo "RPC      : $RPC"

CHAIN_ID="$(cast chain-id --rpc-url "$RPC" 2>/dev/null || echo '?')"
echo "Chain id : $CHAIN_ID  (80002 = Amoy)"

# An unreachable endpoint exits non-zero — that is a different problem from an
# empty wallet, so it gets its own message.
rpc_error() {
  echo ""
  echo "✗ Could not reach the RPC endpoint: $RPC"
  echo ""
  echo "  Most common cause — the network is not enabled on your Alchemy app:"
  echo "    https://dashboard.alchemy.com/apps → your app → Networks → enable 'Polygon Amoy'"
  echo ""
  echo "  The endpoint must contain the network:"
  echo "    Polygon Amoy : https://polygon-amoy.g.alchemy.com/v2/<KEY>   (chain id 80002)"
  echo "    Ethereum     : https://eth-mainnet.g.alchemy.com/v2/<KEY>     (chain id 1) — wrong network"
  echo ""
  echo "  Check it by hand:"
  echo "    curl -s -X POST -H 'Content-Type: application/json' \\"
  echo "      -d '{\"jsonrpc\":\"2.0\",\"method\":\"eth_chainId\",\"params\":[],\"id\":1}' '$RPC'"
  echo "    → expect \"result\":\"0x13882\" (80002 = Amoy)"
  exit 1
}

funding_hint() {
  echo ""
  echo "✗ The gas wallet has no Amoy POL. Fund it first (testnet, free):"
  echo "    https://faucet.polygon.technology/          (Amoy tab)"
  echo "    https://amoy.thefaucet.io/"
  echo "    https://faucet.metamask.io/                (Polygon Amoy)"
  echo "  Address to fund: $DEPLOYER"
  echo ""
}

get_balance() {
  BALANCE_WEI="$(cast balance "$DEPLOYER" --rpc-url "$RPC" 2>/dev/null)" || rpc_error
  BALANCE_POL="$(cast from-wei "$BALANCE_WEI" 2>/dev/null || echo 0)"
  echo "Balance  : $BALANCE_POL POL"
}

get_balance

# --watch: poll until the faucet lands, then deploy without another command.
if [ "${1:-}" = "--watch" ]; then
  if ! awk -v b="$BALANCE_POL" 'BEGIN { exit !(b + 0 > 0) }'; then
    funding_hint
    echo "  Watching for funding (checking every 15s, up to 30 min)…"
    for _ in $(seq 1 120); do
      sleep 15
      if BALANCE_WEI="$(cast balance "$DEPLOYER" --rpc-url "$RPC" 2>/dev/null)"; then
        BALANCE_POL="$(cast from-wei "$BALANCE_WEI" 2>/dev/null || echo 0)"
        if awk -v b="$BALANCE_POL" 'BEGIN { exit !(b + 0 > 0) }'; then
          echo "✓ Funded — deploying."
          break
        fi
      fi
    done
    if ! awk -v b="$BALANCE_POL" 'BEGIN { exit !(b + 0 > 0) }'; then
      echo "✗ Still unfunded after 30 minutes — giving up."
      exit 1
    fi
  fi
fi

if ! awk -v b="$BALANCE_POL" 'BEGIN { exit !(b + 0 > 0) }'; then
  funding_hint
  exit 1
fi

if [ "${1:-}" = "--check" ]; then
  echo "✓ RPC reachable and the gas wallet is funded — ready to deploy."
  exit 0
fi

echo ""
echo "→ Deploying ESGRegistry…"
cd "$CONTRACTS"

VERIFY_ARGS=()
if [ -n "${POLYGONSCAN_API_KEY:-}" ]; then
  VERIFY_ARGS+=(--verify --verifier etherscan --etherscan-api-key "$POLYGONSCAN_API_KEY")
fi

# The Foundry script reads the key as PRIVATE_KEY (vm.envUint("PRIVATE_KEY")),
# while the backend calls it CHAIN_PRIVATE_KEY — export it under both names.
# vm.envUint wants a 0x-prefixed hex string, the env file has it bare.
export PRIVATE_KEY="0x${KEY#0x}"

FORGE_LOG="$(mktemp)"

# Amoy enforces a minimum priority fee (25 gwei). Forge's default tip is
# 1 wei, which the node rejects — so read the live base fee and set both the
# max fee and the tip ourselves.
BASE_FEE_WEI="$(cast base-fee --rpc-url "$RPC" 2>/dev/null || echo 37000000000)"
BASE_GWEI=$(( BASE_FEE_WEI / 1000000000 ))
MAX_FEE_GWEI=$(( BASE_GWEI * 2 + 60 ))
TIP_GWEI=40
echo "Gas       : base ${BASE_GWEI} gwei → max ${MAX_FEE_GWEI} gwei, tip ${TIP_GWEI} gwei"

forge script script/Deploy.s.sol:DeployESGRegistry \
  --rpc-url "$RPC" \
  --broadcast \
  --with-gas-price "${MAX_FEE_GWEI}gwei" \
  --priority-gas-price "${TIP_GWEI}gwei" \
  "${VERIFY_ARGS[@]}" \
  --private-key "$KEY" 2>&1 | tee "$FORGE_LOG" | tail -25

# The address is printed by the script ("ESGRegistry deployed at: 0x…").
ADDRESS="$(grep -oE 'ESGRegistry deployed at: *0x[0-9a-fA-F]{40}' "$FORGE_LOG" | tail -1 | grep -oE '0x[0-9a-fA-F]{40}')"
if [ -z "$ADDRESS" ] && [ -f "$CONTRACTS/deploy-address.txt" ]; then
  ADDRESS="$(tr -d '[:space:]' < "$CONTRACTS/deploy-address.txt")"
fi
rm -f "$FORGE_LOG"

if [ -z "$ADDRESS" ]; then
  echo ""
  echo "✗ The deployment did not report a contract address — nothing was written to .env."
  echo "  Scroll up for the forge error."
  exit 1
fi

echo ""
echo "✓ ESGRegistry deployed at: $ADDRESS"

# 1. Write CONTRACT_ADDRESS into backend/.env (in place).
if grep -q '^CONTRACT_ADDRESS=' "$ENV_FILE"; then
  sed -i.bak "s|^CONTRACT_ADDRESS=.*|CONTRACT_ADDRESS=$ADDRESS|" "$ENV_FILE" && rm -f "$ENV_FILE.bak"
else
  printf '\nCONTRACT_ADDRESS=%s\n' "$ADDRESS" >> "$ENV_FILE"
fi

# 2. Refresh the ABI the backend serves.
ABI_SRC="$CONTRACTS/out/ESGRegistry.sol/ESGRegistry.json"
if [ -f "$ABI_SRC" ]; then
  mkdir -p "$ROOT/backend/app/contracts"
  PY="$ROOT/.venv/bin/python"
  [ -x "$PY" ] || PY=python3
  "$PY" - "$ABI_SRC" "$ROOT/backend/app/contracts/esg_registry_abi.json" <<'PY'
import json, sys
src, dst = sys.argv[1], sys.argv[2]
data = json.load(open(src))
json.dump(data["abi"], open(dst, "w"), indent=2)
print(f"✓ ABI refreshed → {dst}")
PY
fi

echo ""
echo "Next:"
echo "  docker compose up -d backend      # pick up the new env"
echo "  curl -s localhost:8000/health     # chain_configured should be true"
echo "  Then approve a report from /audit — the tx hash and contract are recorded."
