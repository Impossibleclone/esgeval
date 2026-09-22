"""Phase 5 — public on-chain history (with database fallback)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models import ESGReport
from app.services.blockchain import read_onchain_history

router = APIRouter(tags=["history"])


@router.get("/history/{company_id}")
async def get_history(company_id: str, db: Session = Depends(get_db)):
    onchain = read_onchain_history(company_id)

    records = []
    if onchain is not None:
        records = onchain
    else:
        # DB fallback: verified + committed reports
        reports = db.query(ESGReport).filter(
            ESGReport.company_id == company_id,
            ESGReport.status == "VERIFIED",
        ).order_by(ESGReport.timestamp.desc()).all()
        records = [
            {
                "company_id": r.company_id,
                "cid": r.cid,
                "source": r.source,
                "provisional_score": r.provisional_score,
                "metrics": r.metrics,
                "auditor_address": r.auditor_address,
                "tx_hash": r.tx_hash,
                "contract_address": r.contract_address,
                "timestamp": r.timestamp.isoformat() if r.timestamp else None,
                "onchain": r.tx_hash is not None,
            }
            for r in reports
        ]

    return {
        "company_id": company_id,
        "source": "blockchain" if onchain is not None else "database",
        "records": records,
    }