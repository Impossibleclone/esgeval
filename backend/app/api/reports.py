"""Phase 1 & 2 — report ingestion, listing and detail."""

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.config import settings
from app.models import ESGReport
from app.services.extraction import (
    extract_esg_metrics,
    extract_pdf_text,
    select_kpi_window,
)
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
        "timestamp": r.timestamp.isoformat() if r.timestamp else None,
    }


@router.post("/report")
async def upload_report(
    company_id: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    file_bytes = await file.read()

    # 1. Pin to IPFS (immutable original)
    cid = pin_to_pinata(file_bytes, file.filename)

    # 2. Extract text using PyMuPDF, then window it down to the KPI-dense pages
    pages = extract_pdf_text(file_bytes)
    text = select_kpi_window(pages)

    # 3. Extract KPIs via Groq/LangChain
    metrics = extract_esg_metrics(text)

    # 4. Deterministic benchmark scoring
    breakdown = calculate_score(metrics, benchmark_xlsx=settings.benchmark_xlsx)
    provisional_score = breakdown["final_score"]

    # 5. Save to DB
    report = ESGReport(
        company_id=company_id,
        cid=cid,
        source="pdf",
        status="AWAITING_AUDIT",
        provisional_score=provisional_score,
        metrics=metrics,
        score_breakdown=breakdown,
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
    }


@router.get("/reports")
async def get_reports(status: str = "AWAITING_AUDIT", db: Session = Depends(get_db)):
    reports = db.query(ESGReport).filter(ESGReport.status == status).all()
    return [serialize_report(r) for r in reports]


@router.get("/report/{report_id}")
async def get_report(report_id: int, db: Session = Depends(get_db)):
    report = db.query(ESGReport).filter(ESGReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return serialize_report(report)