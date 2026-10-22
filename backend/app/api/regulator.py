"""Phase 3 — public regulator tools: receipt + verification bundle.

Only **verified** records are exposed, so these endpoints can stay anonymous
like the public ledger. An unverified report is indistinguishable from a
missing one (404), because its existence is private company data.
"""

import json
import re

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models import ESGReport
from app.services.regulator import build_receipt, verify_report

router = APIRouter(tags=["regulator"])


def _verified_report(db: Session, report_id: int) -> ESGReport:
    report = (
        db.query(ESGReport)
        .filter(ESGReport.id == report_id, ESGReport.status == "VERIFIED")
        .first()
    )
    if not report:
        raise HTTPException(status_code=404, detail="Verified report not found")
    return report


@router.get("/receipt/{report_id}")
async def get_receipt(
    report_id: int,
    download: bool = False,
    db: Session = Depends(get_db),
):
    """A stable regulator receipt (JSON), optionally as a file download."""
    report = _verified_report(db, report_id)
    receipt = build_receipt(report)

    if not download:
        return receipt

    safe_company = re.sub(r"[^A-Za-z0-9_.-]+", "_", report.company_id or "company")
    filename = f"esg_receipt_{report.id}_{safe_company}.json"
    return Response(
        content=json.dumps(receipt, indent=2, ensure_ascii=False),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/verify/{report_id}")
async def verify(report_id: int, db: Session = Depends(get_db)):
    """Independent verification bundle for a verified report.

    Compares the database row with the IPFS manifest and the on-chain record.
    Unavailable dependencies are reported as warnings, not as tampering.
    """
    report = _verified_report(db, report_id)
    return verify_report(report)
