"""Phase 6 — auditor allowlist management (admin only).

The whitepaper's oracle model requires sign-offs from *allowlisted* human
auditors, not any wallet. Admins (bootstrap via ``ADMIN_ADDRESSES`` env) add
and remove oracle addresses here; only allowlisted wallets resolve to the
``auditor`` role and may call ``POST /audit/approve``.
"""

import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_roles
from app.models import Auditor
from app.schemas import AuditorCreate
from app.services.auth import normalize_address

router = APIRouter(tags=["auditors"])


def _serialize(a: Auditor) -> dict:
    return {
        "id": a.id,
        "address": a.address,
        "label": a.label,
        "added_by": a.added_by,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


@router.get("/auditors")
def list_auditors(db: Session = Depends(get_db), _: dict = Depends(require_roles("auditor"))):
    """Allowlisted oracles (auditors and admins can view)."""
    rows = db.query(Auditor).order_by(Auditor.created_at.asc()).all()
    return {"count": len(rows), "auditors": [_serialize(a) for a in rows]}


@router.post("/auditors")
def add_auditor(
    payload: AuditorCreate,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_roles("admin")),
):
    address = normalize_address(payload.address)
    existing = db.query(Auditor).filter(Auditor.address == address).first()
    if existing:
        raise HTTPException(status_code=409, detail="That wallet is already an allowlisted auditor.")

    row = Auditor(
        address=address,
        label=payload.label,
        added_by=admin["sub"],
        created_at=datetime.datetime.utcnow(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"message": "Auditor added to allowlist.", "auditor": _serialize(row)}


@router.delete("/auditors/{address}")
def remove_auditor(
    address: str,
    db: Session = Depends(get_db),
    _: dict = Depends(require_roles("admin")),
):
    row = db.query(Auditor).filter(Auditor.address == normalize_address(address)).first()
    if not row:
        raise HTTPException(status_code=404, detail="Wallet is not on the auditor allowlist.")
    db.delete(row)
    db.commit()
    return {"message": "Auditor removed from allowlist.", "address": normalize_address(address)}