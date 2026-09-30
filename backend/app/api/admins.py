"""Phase 6 — admin wallet management (admin only, env-bootstrap aware).

`ADMIN_ADDRESSES` in the environment bootstraps the first administrators; this
router extends that to full runtime management so adding/removing admins is
done in the application instead of editing config files.

Two sources compose the admin set:

- **bootstrap** — wallets listed in `ADMIN_ADDRESSES`. They are always admin
  and cannot be removed via the API (409) so a runtime mistake can never lock
  the last administrator out.
- **runtime** — rows in the `admins` table, granted/revoked here.

`is_admin()` in the auth service treats both sources as equal.
"""

import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_roles
from app.config import settings
from app.models import Admin
from app.schemas import AdminCreate
from app.services.auth import normalize_address

router = APIRouter(tags=["admins"])


def _bootstrap_entry(addr: str) -> dict:
    return {
        "address": addr,
        "source": "bootstrap",
        "added_by": None,
        "created_at": None,
    }


def _runtime_entry(a: Admin) -> dict:
    return {
        "address": a.address,
        "source": "runtime",
        "added_by": a.added_by,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def _all_admin_entries(db: Session) -> list[dict]:
    """Merged, de-duplicated admin list (bootstrap first, then runtime)."""
    entries = [_bootstrap_entry(addr) for addr in settings.admin_addresses]
    seen = {e["address"] for e in entries}
    for row in db.query(Admin).order_by(Admin.created_at.asc()).all():
        if row.address not in seen:
            seen.add(row.address)
            entries.append(_runtime_entry(row))
    return entries


@router.get("/admins")
def list_admins(db: Session = Depends(get_db), _: dict = Depends(require_roles("auditor"))):
    """Admin wallets (bootstrap + runtime). Auditors and admins can view."""
    entries = _all_admin_entries(db)
    return {"count": len(entries), "admins": entries}


@router.post("/admins")
def add_admin(
    payload: AdminCreate,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_roles("admin")),
):
    address = normalize_address(payload.address)
    if address in settings.admin_addresses:
        raise HTTPException(status_code=409, detail="That wallet is already an admin (bootstrapped from ADMIN_ADDRESSES).")
    if db.query(Admin).filter(Admin.address == address).first():
        raise HTTPException(status_code=409, detail="That wallet is already an admin.")

    row = Admin(address=address, added_by=admin["sub"], created_at=datetime.datetime.utcnow())
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"message": "Admin role granted.", "admin": _runtime_entry(row)}


@router.delete("/admins/{address}")
def remove_admin(
    address: str,
    db: Session = Depends(get_db),
    _: dict = Depends(require_roles("admin")),
):
    addr = normalize_address(address)
    if addr in settings.admin_addresses:
        raise HTTPException(
            status_code=409,
            detail="Bootstrap admin — it is managed by ADMIN_ADDRESSES in the environment, not removable here.",
        )

    row = db.query(Admin).filter(Admin.address == addr).first()
    if not row:
        raise HTTPException(status_code=404, detail="Wallet is not a runtime admin.")

    # Never leave the system without an admin: env bootstrap counts too.
    remaining = len(settings.admin_addresses) + db.query(Admin).filter(Admin.address != addr).count()
    if remaining == 0:
        raise HTTPException(status_code=409, detail="Cannot remove the last admin — the system would lock itself out.")

    db.delete(row)
    db.commit()
    return {"message": "Admin role revoked.", "address": addr}