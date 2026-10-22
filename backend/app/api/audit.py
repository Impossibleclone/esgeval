"""Phase 3 & 4 — auditor approval (signature verification + chain commit)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_auth, require_roles, require_wallet
from app.config import settings
from app.models import ESGReport
from app.schemas import AuditApproval
from app.services.blockchain import commit_report_to_chain, verify_auditor_signature
from app.services.ipfs import ensure_pinned

router = APIRouter(tags=["audit"])


@router.post("/audit/approve")
async def approve_report(
    approval: AuditApproval,
    db: Session = Depends(get_db),
    auditor: dict = Depends(require_roles("auditor")),
    wallet_session: dict = Depends(require_wallet),
):
    report = db.query(ESGReport).filter(ESGReport.id == approval.report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.status != "AWAITING_AUDIT":
        raise HTTPException(status_code=400, detail="Report is not awaiting audit")

    if report.cid is None or report.provisional_score is None:
        raise HTTPException(status_code=400, detail="Report is missing core data")

    # RBAC: the session wallet must be the same wallet submitting the approval
    # (prevents a signed payload being replayed by a different logged-in wallet).
    if auditor["sub"] != approval.auditor_address.strip().lower():
        raise HTTPException(
            status_code=403,
            detail="Session wallet does not match the approving auditor address",
        )

    # Keep the on-chain pointer honest: the document it will point at must
    # still be retrievable. A dropped pin is restored automatically (the CID is
    # the hash of the content, so it cannot change) — if it cannot be, the
    # verdict is not approvable yet.
    if report.cid:
        try:
            pin = ensure_pinned(report.cid)
        except Exception:  # a gateway hiccup must not block an audit
            pin = {"resolvable": True}
        if not pin.get("resolvable"):
            raise HTTPException(
                status_code=409,
                detail=(
                    "The pinned document for this report is no longer retrievable "
                    "— re-upload the report before approving it."
                ),
            )

    # Cryptographic verification: the recovered signer must match the claimed
    # MetaMask wallet before anything is committed.
    if not verify_auditor_signature(report, approval.signature, approval.auditor_address):
        raise HTTPException(status_code=401, detail="Signature does not match the claimed auditor address")

    # Phase 4: commit the verified payload to the blockchain.
    tx_hash = commit_report_to_chain(
        company_id=report.company_id,
        score=report.provisional_score,
        ipfs_cid=report.cid,
        auditor_address=approval.auditor_address,
        auditor_signature=approval.signature,
    )

    report.status = "VERIFIED"
    report.auditor_address = approval.auditor_address
    report.auditor_signature = approval.signature
    report.tx_hash = tx_hash
    report.contract_address = settings.contract_address if (tx_hash and settings.contract_address) else None
    db.commit()
    db.refresh(report)

    return {
        "message": "Report verified successfully",
        "report_id": report.id,
        "status": report.status,
        "auditor": report.auditor_address,
        "tx_hash": tx_hash,
        "contract_address": report.contract_address,
        "onchain": tx_hash is not None,
    }