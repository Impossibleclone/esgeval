"""Phase 3 & 4 — the auditor's review workflow.

Approval is the last step, not the only one. An auditor can:

* **correct** AI-extracted values (the score is recomputed, the change is
  recorded, and the original extraction is preserved);
* **reject** a submission with a reason (no on-chain write — nothing was
  attested yet);
* **prepare** the verdict manifest — the full explanation of the verdict,
  pinned to IPFS;
* **approve** by signing that manifest's CID, after which the verdict is
  committed to the chain.

The prepared manifest is invalidated whenever the values change, so the
auditor can never sign a verdict that no longer matches the report.
"""

import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_roles, require_wallet
from app.config import settings
from app.models import ESGReport
from app.schemas import AuditApproval, AuditCorrection, AuditReject
from app.services.audit_workflow import (
    CorrectionError,
    apply_corrections,
    pin_verdict_manifest,
)
from app.services.blockchain import (
    build_audit_message,
    commit_report_to_chain,
    is_cid_logged_onchain,
    verify_auditor_signature,
)
from app.services.ipfs import ensure_pinned

router = APIRouter(tags=["audit"])


def _pending_report(db: Session, report_id: int) -> ESGReport:
    report = db.query(ESGReport).filter(ESGReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.status != "AWAITING_AUDIT":
        raise HTTPException(
            status_code=409,
            detail=f"This report is already {report.status.lower().replace('_', ' ')}.",
        )
    if report.cid is None or report.provisional_score is None:
        raise HTTPException(status_code=400, detail="Report is missing core data")
    return report


def _ensure_document_retrievable(report: ESGReport) -> None:
    """The verdict must point at a document somebody can actually fetch."""
    if not report.cid:
        return
    try:
        pin = ensure_pinned(report.cid)
    except Exception:  # a gateway hiccup must not block an audit
        return
    if not pin.get("resolvable"):
        raise HTTPException(
            status_code=409,
            detail=(
                "The pinned document for this report is no longer retrievable "
                "— re-upload the report before approving it."
            ),
        )


def _ensure_document_not_logged(report: ESGReport) -> None:
    """Fail before a signature is wasted on a document the chain already has."""
    if is_cid_logged_onchain(report.cid):
        raise HTTPException(
            status_code=409,
            detail=(
                "This exact document is already anchored on-chain (each CID can "
                "be logged once). Upload a revised version, or find the existing "
                "record in the public ledger."
            ),
        )


def _session_wallet_matches(session: dict, claimed: str) -> bool:
    # Addresses are case-insensitive; sessions may carry checksummed or
    # lowercase forms depending on the auth path.
    return (session.get("sub") or "").strip().lower() == (claimed or "").strip().lower()


@router.post("/audit/prepare/{report_id}")
async def prepare_verdict(
    report_id: int,
    db: Session = Depends(get_db),
    auditor: dict = Depends(require_roles("auditor")),
    wallet_session: dict = Depends(require_wallet),
):
    """Pin the verdict manifest and return the exact message to sign.

    The manifest contains the metrics, the score breakdown, any corrections and
    the extraction provenance. The returned message includes its CID, so the
    MetaMask signature commits to the whole verdict.
    """
    report = _pending_report(db, report_id)
    _ensure_document_retrievable(report)
    _ensure_document_not_logged(report)

    manifest_cid = pin_verdict_manifest(report)
    report.verdict_cid = manifest_cid
    db.commit()
    db.refresh(report)

    return {
        "report_id": report.id,
        "manifest_cid": manifest_cid,
        "message": build_audit_message(report, manifest_cid),
        "company_id": report.company_id,
        "score": report.provisional_score,
        "cid": report.cid,
        "reporting_period": report.reporting_period,
    }


@router.post("/audit/correct")
async def correct_report(
    payload: AuditCorrection,
    db: Session = Depends(get_db),
    auditor: dict = Depends(require_roles("auditor")),
    wallet_session: dict = Depends(require_wallet),
):
    """Correct AI-extracted KPIs and rescore before the verdict is signed.

    The original extraction is kept, every change is logged with who made it
    and why, and any prepared manifest is invalidated — the auditor must
    prepare and sign again.
    """
    report = _pending_report(db, payload.report_id)
    try:
        breakdown = apply_corrections(
            report,
            payload.corrections,
            payload.note.strip(),
            actor=wallet_session["sub"],
        )
    except CorrectionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    report.auditor_address = wallet_session["sub"]
    db.commit()
    db.refresh(report)

    return {
        "message": "Values corrected and rescored. Prepare the verdict again to sign it.",
        "report_id": report.id,
        "provisional_score": report.provisional_score,
        "score_breakdown": breakdown,
        "metrics": report.metrics,
        "original_metrics": report.original_metrics,
        "corrections": report.corrections,
        "audit_note": report.audit_note,
        "verdict_cid": None,
    }


@router.post("/audit/reject")
async def reject_report(
    payload: AuditReject,
    db: Session = Depends(get_db),
    auditor: dict = Depends(require_roles("auditor")),
    wallet_session: dict = Depends(require_wallet),
):
    """Reject a submission with a reason.

    Nothing has been written on-chain at this point, so rejection is a database
    transition: the company can fix the report and submit it again. Rejections
    are attributable to the wallet that made them.
    """
    report = _pending_report(db, payload.report_id)
    report.status = "REJECTED"
    report.audit_note = payload.reason.strip()
    report.auditor_address = wallet_session["sub"]
    report.reviewed_at = datetime.datetime.utcnow()
    report.verdict_cid = None
    db.commit()
    db.refresh(report)

    return {
        "message": "Report rejected. The submitter can correct it and submit again.",
        "report_id": report.id,
        "status": report.status,
        "reason": report.audit_note,
        "reviewed_at": report.reviewed_at.isoformat() if report.reviewed_at else None,
    }


@router.post("/audit/approve")
async def approve_report(
    approval: AuditApproval,
    db: Session = Depends(get_db),
    auditor: dict = Depends(require_roles("auditor")),
    wallet_session: dict = Depends(require_wallet),
):
    report = _pending_report(db, approval.report_id)

    # RBAC: the session wallet must be the same wallet submitting the approval
    # (prevents a signed payload being replayed by a different logged-in wallet).
    if not _session_wallet_matches(auditor, approval.auditor_address):
        raise HTTPException(
            status_code=403,
            detail="Session wallet does not match the approving auditor address",
        )

    # The signature must cover a manifest that matches the *current* values.
    # Corrections clear the manifest, so a stale approval cannot be replayed.
    if not report.verdict_cid:
        raise HTTPException(
            status_code=409,
            detail="Prepare the verdict manifest before approving this report.",
        )
    if approval.manifest_cid != report.verdict_cid:
        raise HTTPException(
            status_code=409,
            detail=(
                "The verdict changed after it was prepared. Review the latest "
                "values and prepare the verdict again before signing."
            ),
        )

    _ensure_document_retrievable(report)
    _ensure_document_not_logged(report)

    # Cryptographic verification: the recovered signer must match the claimed
    # MetaMask wallet before anything is committed.
    if not verify_auditor_signature(
        report,
        approval.signature,
        approval.auditor_address,
        verdict_cid=report.verdict_cid,
    ):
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
    report.reviewed_at = datetime.datetime.utcnow()
    db.commit()
    db.refresh(report)

    return {
        "message": "Report verified successfully",
        "report_id": report.id,
        "status": report.status,
        "auditor": report.auditor_address,
        "tx_hash": tx_hash,
        "contract_address": report.contract_address,
        "verdict_cid": report.verdict_cid,
        "onchain": tx_hash is not None,
    }
