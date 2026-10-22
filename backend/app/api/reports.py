"""Phase 1 & 2 — report ingestion, listing and detail."""

import time

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_db, identity_label, require_auth
from app.config import settings
from app.models import ESGReport
from app.services import rag
from app.services.evidence import build_evidence, evidence_is_captured
from app.services.extraction import extract_esg_metrics, extract_pdf_pages
from app.services.ipfs import pin_to_pinata
from app.services.scoring import calculate_score

router = APIRouter(tags=["reports"])


def serialize_report(r: ESGReport) -> dict:
    return {
        "id": r.id,
        "company_id": r.company_id,
        "cid": r.cid,
        "source": r.source,
        "status": r.status,
        "provisional_score": r.provisional_score,
        "metrics": r.metrics,
        "score_breakdown": r.score_breakdown,
        "auditor_address": r.auditor_address,
        "tx_hash": r.tx_hash,
        "contract_address": r.contract_address,
        "submitted_by": r.submitted_by,
        "extraction_mode": r.extraction_mode,
        "reporting_period": r.reporting_period,
        "verdict_cid": r.verdict_cid,
        "audit_note": r.audit_note,
        "original_metrics": r.original_metrics,
        "corrections": r.corrections,
        "reviewed_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
        "timestamp": r.timestamp.isoformat() if r.timestamp else None,
        "evidence": r.evidence,
        "evidence_captured": evidence_is_captured(r.evidence),
    }


def extract_report_metrics(text: str) -> tuple[dict, str]:
    """Run KPI extraction, choosing the strategy by document size.

    * Small-to-medium reports (≤ rag.SINGLE_PASS_CHARS): a single fast request
      with the whole text — the original behaviour, unchanged.
    * Large reports: RAG-assisted extraction — retrieve the KPI-relevant
      sections (see app.services.rag), extract from that compact context, and
      run a deterministic coverage sweep if retrieval comes back too sparse.

    Returns ``(metrics, mode)`` where mode is ``single_pass``, ``rag`` or
    ``rag+fallback`` — surfaced in the API response as extraction provenance.
    """
    if len(text) <= rag.SINGLE_PASS_CHARS:
        return extract_esg_metrics(text), "single_pass"

    # Large document → RAG path with graceful degradation.
    try:
        rag_metrics = extract_esg_metrics(rag.build_rag_context(text))
    except Exception as exc:  # embed model download / retrieval failure
        print(f"Warning: RAG extraction failed ({exc}); using coverage sweep.")
        return extract_esg_metrics(rag.sweep_context(text)), "rag+fallback"

    if sum(1 for v in rag_metrics.values() if v) >= rag.MIN_NONZERO_KPIS:
        return rag_metrics, "rag"

    print("RAG pass came back too sparse; merging with a coverage sweep.")
    try:
        # The fallback is a second LLM call; pace it so the back-to-back
        # requests stay inside the free-tier 8k-token/minute budget (each call
        # now carries ~5.5k tokens of context after the budget bump).
        time.sleep(55)
        sweep_metrics = extract_esg_metrics(rag.sweep_context(text))
    except Exception as exc:
        print(f"Warning: coverage sweep failed ({exc}); keeping RAG result.")
        return rag_metrics, "rag"
    return rag.merge_extractions(rag_metrics, sweep_metrics), "rag+fallback"


@router.post("/report")
async def upload_report(
    company_id: str = Form(...),
    file: UploadFile = File(...),
    reporting_period: str | None = Form(None),
    db: Session = Depends(get_db),
    wallet: dict = Depends(require_auth),
):
    file_bytes = await file.read()

    # 0. Size guard — enforced server-side so the limit is real, not a label.
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(file_bytes) > max_bytes:
        size_mb = round(len(file_bytes) / (1024 * 1024), 1)
        raise HTTPException(
            status_code=413,
            detail=(
                f"That report is {size_mb} MB — the limit is {settings.max_upload_mb} MB. "
                "Split it or compress it and try again."
            ),
        )

    # 1. Pin to IPFS (immutable original)
    cid = pin_to_pinata(file_bytes, file.filename)

    # 2. Extract text using PyMuPDF (page boundaries preserved for evidence)
    pages = extract_pdf_pages(file_bytes)
    text = "".join(page["text"] for page in pages)

    # 3. Extract KPIs via Groq/LangChain (fast path or RAG-assisted)
    metrics, extraction_mode = extract_report_metrics(text)

    # 3b. Deterministic page/quote evidence for each non-zero KPI. Additive:
    # the metrics and score are unchanged even when no evidence is found.
    evidence = build_evidence(pages, metrics, source="pdf")

    # 4. Deterministic benchmark scoring
    breakdown = calculate_score(metrics, benchmark_xlsx=settings.benchmark_xlsx)
    provisional_score = breakdown["final_score"]

    # 5. Save to DB (submitter wallet + extraction provenance for the audit trail)
    report = ESGReport(
        company_id=company_id,
        cid=cid,
        source="pdf",
        status="AWAITING_AUDIT",
        provisional_score=provisional_score,
        metrics=metrics,
        score_breakdown=breakdown,
        submitted_by=identity_label(wallet),
        extraction_mode=extraction_mode,
        reporting_period=(reporting_period or "").strip() or None,
        evidence=evidence,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    return {
        "message": "Report processed successfully",
        "cid": cid,
        "provisional_score": provisional_score,
        "metrics": metrics,
        "score_breakdown": breakdown,
        "report_id": report.id,
        "extraction_mode": extraction_mode,
        "submitted_by": report.submitted_by,
        "reporting_period": report.reporting_period,
        "evidence_captured": evidence_is_captured(evidence),
        "evidence_kpis": evidence.get("kpis_with_evidence", 0),
    }


@router.get("/reports")
async def get_reports(
    status: str = "AWAITING_AUDIT",
    mine: bool = False,
    db: Session = Depends(get_db),
    wallet: dict = Depends(require_auth),
):
    """List reports, newest first.

    Unverified submissions are company data, not public records: participants
    only ever see their own; auditors and admins see the review queue. The
    public ledger (``/history``) is the surface for *verified* records.
    """
    query = db.query(ESGReport)
    if status and status.upper() != "ALL":
        query = query.filter(ESGReport.status == status.upper())

    is_reviewer = wallet.get("role") in ("auditor", "admin")
    if mine or not is_reviewer:
        query = query.filter(ESGReport.submitted_by == identity_label(wallet))

    reports = query.order_by(ESGReport.id.desc()).all()
    return [serialize_report(r) for r in reports]


@router.get("/report/{report_id}")
async def get_report(
    report_id: int,
    db: Session = Depends(get_db),
    wallet: dict = Depends(require_auth),
):
    """One report by id.

    Verified reports are part of the public audit trail; anything still in
    review is visible only to its submitter, auditors and admins.
    """
    report = db.query(ESGReport).filter(ESGReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    is_reviewer = wallet.get("role") in ("auditor", "admin")
    is_owner = report.submitted_by == identity_label(wallet)
    if not (is_reviewer or is_owner or report.status == "VERIFIED"):
        raise HTTPException(
            status_code=403,
            detail="This report is still in review and is visible only to its submitter and auditors.",
        )
    return serialize_report(report)
