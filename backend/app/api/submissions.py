"""Phase 2 — structured form-based submission (SME path, no PDF required).

Winner of the whitepaper's multi-input requirement: companies that cannot
produce a polished sustainability report can still enter their KPI values
directly through a form. The payload is pinned to IPFS for proof-of-existence
(like PDFs), scored by the *same* deterministic engine, and pushed through the
identical audit pipeline.
"""

import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, identity_label, require_auth
from app.config import settings
from app.models import ESGReport
from app.schemas import FormSubmission
from app.services.evidence import build_evidence
from app.services.ipfs import pin_json_payload
from app.services.scoring import calculate_score

router = APIRouter(tags=["submissions"])


@router.post("/submit_form")
async def submit_form(
    payload: FormSubmission,
    db: Session = Depends(get_db),
    wallet: dict = Depends(require_auth),
):
    metrics = payload.metrics.model_dump()

    # 1. Pin the structured payload to IPFS (immutable proof-of-existence).
    json_doc = {
        "schema_version": 1,
        "source": "form",
        "company_id": payload.company_id,
        "reporting_period": payload.reporting_period,
        "metrics": metrics,
        "submitted_by": identity_label(wallet),
    }
    cid = pin_json_payload(json_doc, f"{payload.company_id}_form_submission.json")

    # 2. Deterministic benchmark scoring (identical engine to the PDF path).
    breakdown = calculate_score(metrics, benchmark_xlsx=settings.benchmark_xlsx)
    provisional_score = breakdown["final_score"]

    # 3. Persist and enter the same audit pipeline.
    report = ESGReport(
        company_id=payload.company_id,
        cid=cid,
        source="form",
        status="AWAITING_AUDIT",
        provisional_score=provisional_score,
        metrics=metrics,
        score_breakdown=breakdown,
        submitted_by=identity_label(wallet),
        extraction_mode="single_pass",
        reporting_period=(payload.reporting_period or "").strip() or None,
        evidence=build_evidence([], metrics, source="form"),
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    return {
        "message": "Form submission processed successfully",
        "cid": cid,
        "provisional_score": provisional_score,
        "metrics": metrics,
        "score_breakdown": breakdown,
        "report_id": report.id,
        "source": report.source,
        "extraction_mode": report.extraction_mode,
        "submitted_by": report.submitted_by,
        "reporting_period": report.reporting_period,
        "evidence_captured": False,
        "submitted_at": (
            report.timestamp.isoformat() if report.timestamp else datetime.datetime.utcnow().isoformat()
        ),
    }