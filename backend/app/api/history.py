"""Phase 5 — the public ledger (on-chain history + browsable index).

Two surfaces:

* ``GET /history``            — the public index: recently verified records,
                                newest first. Anyone can browse what has been
                                published without knowing a company id.
* ``GET /history/{company_id}`` — the verification lookup: every verified
                                record for one company, read from the chain
                                when it is reachable, from the database
                                otherwise.

Both are public and unauthenticated — the point of the ledger is that a
regulator, investor or journalist can check a claim without an account.
"""

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models import ESGReport
from app.services.blockchain import read_onchain_history

router = APIRouter(tags=["history"])

#: How many records the public index returns by default.
INDEX_LIMIT = 25
MAX_INDEX_LIMIT = 200


def _index_record(r: ESGReport) -> dict:
    """One row of the public index."""
    return {
        "company_id": r.company_id,
        "cid": r.cid,
        "provisional_score": r.provisional_score,
        "auditor_address": r.auditor_address,
        "tx_hash": r.tx_hash,
        "contract_address": r.contract_address,
        "timestamp": r.timestamp.isoformat() if r.timestamp else None,
        "source": r.source,
        "onchain": r.tx_hash is not None,
    }


@router.get("/history")
async def list_history(
    limit: int = INDEX_LIMIT,
    db: Session = Depends(get_db),
):
    """The public index of verified records, newest first.

    The index itself comes from the database (the contract stores history per
    company, it has no "list everything" view) — but every row carries its
    transaction hash, so each entry can be independently verified on-chain.
    """
    limit = max(1, min(limit, MAX_INDEX_LIMIT))
    reports = (
        db.query(ESGReport)
        .filter(ESGReport.status == "VERIFIED")
        .order_by(ESGReport.timestamp.desc().nullslast(), ESGReport.id.desc())
        .limit(limit)
        .all()
    )
    records = [_index_record(r) for r in reports]
    return {
        "count": len(records),
        "limit": limit,
        "records": records,
    }


@router.get("/history/{company_id}")
async def get_history(company_id: str, db: Session = Depends(get_db)):
    """Every verified record for one company.

    The lookup is case-insensitive: the id is resolved against the database
    first, so "acme ltd" finds the record stored as "Acme Ltd" — and the
    canonical spelling is what the chain is queried with, because the
    contract keys its history by exact string.
    """
    wanted = (company_id or "").strip()
    if not wanted:
        return {"company_id": company_id, "source": "none", "records": []}

    canonical = (
        db.query(ESGReport)
        .filter(
            func.upper(ESGReport.company_id) == wanted.upper(),
            ESGReport.status == "VERIFIED",
        )
        .order_by(ESGReport.timestamp.desc().nullslast(), ESGReport.id.desc())
        .first()
    )
    lookup_id = canonical.company_id if canonical is not None else wanted

    onchain = read_onchain_history(lookup_id)

    records = []
    if onchain is not None:
        records = onchain
    else:
        # DB fallback: verified + committed reports
        reports = db.query(ESGReport).filter(
            ESGReport.company_id == lookup_id,
            ESGReport.status == "VERIFIED",
        ).order_by(ESGReport.timestamp.desc().nullslast()).all()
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
        "company_id": lookup_id,
        "queried_as": wanted,
        "source": "blockchain" if onchain is not None else "database",
        "records": records,
    }
