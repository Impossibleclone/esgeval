"""Phase 4/5 — EIP-191 auditor signature verification and on-chain I/O.

All Web3 access is isolated here. When the Alchemy / contract keys are missing
the functions degrade gracefully (return None) so the rest of the prototype
still runs end-to-end.
"""

import datetime
import json
from pathlib import Path

from fastapi import HTTPException

from app.config import settings
from app.models import ESGReport
from app.services.safe_errors import sanitize_detail, upstream_failure

CONTRACT_ABI_PATH = Path(__file__).resolve().parent.parent / "contracts" / "esg_registry_abi.json"


def load_contract_abi() -> list | None:
    """Load the ESGRegistry ABI packaged with the application."""
    if not CONTRACT_ABI_PATH.exists():
        print(f"Warning: {CONTRACT_ABI_PATH} not found. On-chain commit disabled.")
        return None
    try:
        with open(CONTRACT_ABI_PATH) as f:
            data = json.load(f)
        return data if isinstance(data, list) else data.get("abi")
    except Exception as exc:
        print(f"Warning: could not parse contract ABI: {exc}")
        return None


def build_audit_message(report: ESGReport) -> str:
    """The exact message the frontend signs with MetaMask. Keep in sync."""
    return "\n".join([
        "ESG Audit Approval",
        f"Report ID: {report.id}",
        f"Company: {report.company_id}",
        f"Score: {report.provisional_score}",
        f"CID: {report.cid}",
    ])


def verify_auditor_signature(report: ESGReport, signature: str, claimed_address: str) -> bool:
    """Recover the signer from an EIP-191 signature and compare wallets."""
    try:
        from eth_account import Account as EthAccount
        from eth_account.messages import encode_defunct
    except ImportError:
        print("Warning: eth-account not installed; skipping signature verification.")
        return True
    try:
        message = build_audit_message(report)
        encoded = encode_defunct(text=message)
        recovered = EthAccount.recover_message(encoded, signature=signature)
        return recovered.lower() == claimed_address.lower()
    except Exception as exc:
        print(f"Signature verification failed: {exc}")
        return False


def _web3_client():
    """A Web3 client that understands Polygon (a PoA chain).

    Polygon seals blocks with a 32-byte checkpoint inside ``extraData``, so
    the raw field is 104 bytes. web3.py's validation middleware expects 32 and
    rejects the response ("It is quite likely that you are connected to a POA
    chain") — the POA formatter renames the field before validation sees it.
    Without this, every read and every commit against Amoy fails.
    """
    from web3 import Web3
    from web3.middleware.proof_of_authority import ExtraDataToPOAMiddleware

    w3 = Web3(Web3.HTTPProvider(settings.alchemy_rpc_url))
    w3.middleware_onion.inject(ExtraDataToPOAMiddleware, "poa", layer=0)
    return w3


def commit_report_to_chain(
    company_id: str,
    score: int,
    ipfs_cid: str,
    auditor_address: str,
    auditor_signature: str,
) -> str | None:
    """
    Etch the verified score, IPFS CID and auditor wallet immutably onto the
    Polygon testnet by routing a transaction through the Alchemy RPC node.
    Returns the transaction hash, or None when chain config is missing.
    """
    if not (settings.alchemy_rpc_url and settings.contract_address and settings.chain_private_key):
        print("Chain commit skipped: ALCHEMY_RPC_URL / CONTRACT_ADDRESS / "
              "CHAIN_PRIVATE_KEY not fully configured.")
        return None

    abi = load_contract_abi()
    if abi is None:
        return None

    try:
        from web3 import Web3
        from eth_account import Account as EthAccount

        w3 = _web3_client()
        if not w3.is_connected():
            raise HTTPException(status_code=502, detail="Cannot reach Alchemy RPC node")

        contract = w3.eth.contract(address=Web3.to_checksum_address(settings.contract_address), abi=abi)
        account = EthAccount.from_key(settings.chain_private_key)

        txn = contract.functions.logReport(
            company_id,
            int(score),
            ipfs_cid,
            Web3.to_checksum_address(auditor_address),
            auditor_signature,
        )

        # Dry-run + dynamic gas estimate (signature storage is data-heavy).
        gas_estimate = txn.estimate_gas({"from": account.address})
        gas = min(int(gas_estimate * 1.3) + 50_000, 2_000_000)

        tx = txn.build_transaction({
            "from": account.address,
            "nonce": w3.eth.get_transaction_count(account.address),
            "gas": gas,
        })

        signed = account.sign_transaction(tx)
        tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
        # Wait for confirmation so the DB always stores a mined tx hash
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=90)
        if receipt["status"] != 1:
            revert_reason = "see tx on block explorer"
            try:
                w3.eth.call(tx)
            except Exception as revert_err:
                revert_reason = str(revert_err)
            raise HTTPException(
                status_code=502,
                detail=sanitize_detail(
                    f"Chain commit reverted (gasUsed={receipt['gasUsed']}): {revert_reason}"
                ),
            )
        return w3.to_hex(tx_hash)
    except HTTPException:
        raise
    except Exception as exc:
        # The contract refuses to log the same CID twice. That is correct
        # behaviour (one document = one verdict) but it looks like a random
        # failure, so it gets its own message.
        if "already logged" in str(exc).lower():
            raise HTTPException(
                status_code=409,
                detail=(
                    "This exact file was already verified on-chain — each report "
                    "can only be logged once. Upload a new version of the report, "
                    "or open the existing record in the public ledger."
                ),
            ) from exc
        # The raw exception usually embeds the Alchemy RPC URL — which *is* the
        # API key. Log it (redacted) and answer with a clean, actionable 502.
        raise upstream_failure(
            "Chain commit",
            exc,
            public=(
                "Chain commit failed. Check the Alchemy RPC URL, the deployed "
                "contract address and the gas wallet configuration."
            ),
        )


def read_onchain_history(company_id: str) -> list | None:
    """Read verified records directly from the ESGRegistry contract."""
    if not (settings.alchemy_rpc_url and settings.contract_address):
        return None
    abi = load_contract_abi()
    if abi is None:
        return None
    try:
        from web3 import Web3

        w3 = _web3_client()
        if not w3.is_connected():
            return None
        contract = w3.eth.contract(address=Web3.to_checksum_address(settings.contract_address), abi=abi)
        raw = contract.functions.getCompanyHistory(company_id).call()
        return [
            {
                "company_id": r[0],
                "provisional_score": r[1],
                "cid": r[2],
                "auditor_address": r[3],
                "timestamp": datetime.datetime.utcfromtimestamp(r[4]).isoformat() + "Z",
                "signature": r[5],
                "tx_hash": None,
                "onchain": True,
            }
            for r in raw
        ]
    except Exception as exc:
        # Sanitized: a web3 failure embeds the RPC URL, which holds the key.
        print(f"On-chain read failed, falling back to DB: {sanitize_detail(exc)}")
        return None