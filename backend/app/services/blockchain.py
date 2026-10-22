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


def build_audit_message_from_values(
    report_id: int,
    company_id: str,
    score: int,
    cid: str,
    verdict_cid: str | None = None,
) -> str:
    """The exact message signed by the auditor, from raw values.

    Useful for independent verification of an on-chain record or an IPFS
    manifest without a database row.
    """
    lines = [
        "ESG Audit Approval",
        f"Report ID: {report_id}",
        f"Company: {company_id}",
        f"Score: {score}",
        f"CID: {cid}",
    ]
    if verdict_cid:
        lines.append(f"Verdict: {verdict_cid}")
    return "\n".join(lines)


def build_audit_message(report: ESGReport, verdict_cid: str | None = None) -> str:
    """The exact message the frontend signs with MetaMask. Keep in sync.

    When ``verdict_cid`` is supplied (the normal path), the signature commits
    to the IPFS-pinned verdict manifest as well as the score and document.
    """
    return build_audit_message_from_values(
        report.id,
        report.company_id,
        report.provisional_score,
        report.cid,
        verdict_cid,
    )


def recover_message_signer(message: str, signature: str) -> str | None:
    """Recover the EIP-191 signer address, or None if unavailable/invalid."""
    try:
        from eth_account import Account as EthAccount
        from eth_account.messages import encode_defunct
    except ImportError:
        print("Warning: eth-account not installed; cannot recover signatures.")
        return None
    try:
        encoded = encode_defunct(text=message)
        return EthAccount.recover_message(encoded, signature=signature)
    except Exception as exc:
        print(f"Signature recovery failed: {exc}")
        return None


def verify_auditor_signature(
    report: ESGReport,
    signature: str,
    claimed_address: str,
    verdict_cid: str | None = None,
) -> bool:
    """Recover the signer from an EIP-191 signature and compare wallets."""
    message = build_audit_message(report, verdict_cid)
    recovered = recover_message_signer(message, signature)
    if recovered is None:
        # Keep the historical behaviour when eth-account is not installed:
        # imports are optional and the rest of the prototype stays usable.
        try:
            import eth_account  # noqa: F401
        except ImportError:
            print("Warning: eth-account not installed; skipping signature verification.")
            return True
        return False
    return recovered.lower() == claimed_address.lower()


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


#: Polygon Amoy accepts a 25 gwei priority fee (observed in recent blocks).
#: The RPC often suggests ~33 gwei; paying that is fine when the wallet can
#: afford it, but a small verdict should not be blocked by an inflated tip.
AMOY_MIN_TIP_WEI = 25_000_000_000
MAX_GAS_LIMIT = 2_000_000


def _plan_gas(
    gas_estimate: int,
    balance: int,
    base_fee: int,
    suggested_tip: int,
    wallet_address: str,
) -> tuple[int, int, int]:
    """Pick a gas limit and EIP-1559 fees the wallet can actually afford.

    Returns ``(gas_limit, max_fee_per_gas, max_priority_fee_per_gas)``. Raises
    a clean 502 when even the network floor would overdraw the oracle wallet —
    better than sending a transaction the node will reject for insufficient
    funds, which surfaces as an opaque "chain commit failed".
    """
    gas = min(int(gas_estimate * 1.05) + 10_000, MAX_GAS_LIMIT)
    tip = max(int(suggested_tip), AMOY_MIN_TIP_WEI)
    max_fee = int(base_fee) * 2 + tip
    if gas * max_fee <= balance:
        return gas, max_fee, tip

    # The suggested tip would overdraw the wallet; the chain still accepts the
    # minimum, so use it rather than failing an otherwise valid audit.
    tip = AMOY_MIN_TIP_WEI
    max_fee = int(base_fee) * 2 + tip
    if gas * max_fee <= balance:
        return gas, max_fee, tip

    worst_case = gas * max_fee
    raise HTTPException(
        status_code=502,
        detail=(
            f"The oracle gas wallet {wallet_address} is underfunded: this "
            f"transaction needs at most {worst_case / 1e18:.6f} MATIC and the "
            f"wallet holds {balance / 1e18:.6f}. Top it up on Polygon Amoy and retry."
        ),
    )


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
        balance = w3.eth.get_balance(account.address)
        base_fee = w3.eth.get_block("latest").get("baseFeePerGas") or 0
        try:
            suggested_tip = int(w3.eth.max_priority_fee)
        except Exception:
            suggested_tip = int(w3.eth.gas_price)
        gas, max_fee, tip = _plan_gas(
            gas_estimate, balance, base_fee, suggested_tip, account.address
        )

        tx = txn.build_transaction({
            "from": account.address,
            "nonce": w3.eth.get_transaction_count(account.address),
            "gas": gas,
            "maxFeePerGas": max_fee,
            "maxPriorityFeePerGas": tip,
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


def is_cid_logged_onchain(cid: str) -> bool | None:
    """Whether this exact document was already anchored (None = cannot tell).

    The contract deduplicates by CID, so a second submission of the same file
    (even under a different company id) can never be committed. Checking before
    the auditor signs avoids wasting a signature on a doomed verdict; the
    commit path still enforces it as the source of truth.
    """
    if not (settings.alchemy_rpc_url and settings.contract_address) or not cid:
        return None
    abi = load_contract_abi()
    if abi is None:
        return None
    try:
        from web3 import Web3

        w3 = _web3_client()
        if not w3.is_connected():
            return None
        contract = w3.eth.contract(
            address=Web3.to_checksum_address(settings.contract_address), abi=abi
        )
        # Mirrors keccak256(abi.encodePacked(ipfsCid)) in ESGRegistry.logReport.
        return bool(contract.functions.reportLogged(w3.keccak(text=cid)).call())
    except Exception as exc:
        # Never block an audit because the RPC is down — commit will re-check.
        print(f"On-chain duplicate check skipped: {exc}")
        return None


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


def read_onchain_verdict(company_id: str, cid: str) -> dict:
    """Read one verdict from the contract, distinguishing 'unavailable' from 'absent'.

    Returns ``{"available": bool, "found": bool, "record": dict|None, "reason": str|None}``.
    The verifier must not treat an RPC outage as evidence of tampering.
    """
    if not (settings.alchemy_rpc_url and settings.contract_address):
        return {"available": False, "found": False, "record": None, "reason": "Chain is not configured."}
    if not company_id or not cid:
        return {"available": False, "found": False, "record": None, "reason": "Company or CID is missing."}
    abi = load_contract_abi()
    if abi is None:
        return {"available": False, "found": False, "record": None, "reason": "Contract ABI is unavailable."}

    try:
        from web3 import Web3

        w3 = _web3_client()
        if not w3.is_connected():
            return {"available": False, "found": False, "record": None, "reason": "The RPC node is unreachable."}
        contract = w3.eth.contract(
            address=Web3.to_checksum_address(settings.contract_address), abi=abi
        )
        raw = contract.functions.getCompanyHistory(company_id).call()
        for entry in raw:
            if entry[2] == cid:
                return {
                    "available": True,
                    "found": True,
                    "reason": None,
                    "record": {
                        "company_id": entry[0],
                        "provisional_score": entry[1],
                        "cid": entry[2],
                        "auditor_address": entry[3],
                        "timestamp": datetime.datetime.utcfromtimestamp(entry[4]).isoformat() + "Z",
                        "signature": entry[5],
                        "tx_hash": None,
                        "onchain": True,
                    },
                }
        return {"available": True, "found": False, "record": None, "reason": "CID is not in the contract history."}
    except Exception as exc:
        print(f"On-chain verdict read failed: {sanitize_detail(exc)}")
        return {
            "available": False,
            "found": False,
            "record": None,
            "reason": "The RPC node could not be read.",
        }
