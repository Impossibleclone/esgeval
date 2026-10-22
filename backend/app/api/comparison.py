"""Phase 2 — public comparison and trend endpoints.

Only verified records are exposed. The company lookup is case-insensitive,
matching the public ledger: a regulator can type "acme ltd" and get the
canonical spelling stored on-chain.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models import ESGReport
from app.services.comparison import build_comparison, company_index

router = APIRouter(tags=["comparison"])


@router.get("/comparison")
async def list_comparison_companies(db: Session = Depends(get_db)):
    """Verified companies available for comparison, highest latest score first."""
    reports = (
        db.query(ESGReport)
        .filter(ESGReport.status == "VERIFIED")
        .order_by(ESGReport.timestamp.asc().nullsfirst(), ESGReport.id.asc())
        .all()
    )
    companies = company_index(reports)
    return {"count": len(companies), "companies": companies}


@router.get("/comparison/{company_id}")
async def get_comparison(company_id: str, db: Session = Depends(get_db)):
    """Period trends and the latest peer/industry context for one company."""
    wanted = (company_id or "").strip()
    if not wanted:
        raise HTTPException(status_code=404, detail="Company not found")

    reports = (
        db.query(ESGReport)
        .filter(
            func.upper(ESGReport.company_id) == wanted.upper(),
            ESGReport.status == "VERIFIED",
        )
        .order_by(ESGReport.timestamp.asc().nullsfirst(), ESGReport.id.asc())
        .all()
    )
    if not reports:
        raise HTTPException(
            status_code=404,
            detail=f"No verified records for '{wanted}'.",
        )

    all_verified = (
        db.query(ESGReport)
        .filter(ESGReport.status == "VERIFIED")
        .order_by(ESGReport.timestamp.asc().nullsfirst(), ESGReport.id.asc())
        .all()
    )
    canonical = reports[-1].company_id
    return build_comparison(canonical, wanted, reports, all_verified)
