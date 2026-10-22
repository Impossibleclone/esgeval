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
from app.services.evidence import evidence_is_captured

router = APIRouter(tags=["history"])

#: How many records the public index returns by default.
INDEX_LIMIT = 25
MAX_INDEX_LIMIT = 200


def _index_record(r: ESGReport) -> dict:
    """One row of the public index."""
    return {
        "id": r.id,
        "company_id": r.company_id,
        "cid": r.cid,
        "provisional_score": r.provisional_score,
        "auditor_address": r.auditor_address,
        "tx_hash": r.tx_hash,
        "contract_address": r.contract_address,
        "timestamp": r.timestamp.isoformat() if r.timestamp else None,
        "verified_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
        "source": r.source,
        "onchain": r.tx_hash is not None,
        "reporting_period": r.reporting_period,
        "verdict_cid": r.verdict_cid,
        "evidence_captured": evidence_is_captured(r.evidence),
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
        # The contract stores the verdict (score, CID, auditor, timestamp) but
        # not the descriptive details. Join them back from the database *by
        # CID* — the CID is content-addressed, so this cannot attach the wrong
        # document — to restore the transaction hash, reporting period and
        # verdict manifest link on each record.
        cids = [r.get("cid") for r in onchain if r.get("cid")]
        rows = db.query(ESGReport).filter(ESGReport.cid.in_(cids)).all() if cids else []
        details = {r.cid: r for r in rows}
        for record in onchain:
            row = details.get(record.get("cid"))
            if row is not None:
                record.update(
                    {
                        "id": row.id,
                        "tx_hash": row.tx_hash,
                        "source": row.source,
                        "reporting_period": row.reporting_period,
                        "verdict_cid": row.verdict_cid,
                        "metrics": row.metrics,
                        "evidence_captured": evidence_is_captured(row.evidence),
                        "verified_at": (
                            row.reviewed_at.isoformat()
                            if row.reviewed_at
                            else record.get("timestamp")
                        ),
                    }
                )
        records = onchain
    else:
        # DB fallback: verified + committed reports
        reports = db.query(ESGReport).filter(
            ESGReport.company_id == lookup_id,
            ESGReport.status == "VERIFIED",
        ).order_by(ESGReport.timestamp.desc().nullslast()).all()
        records = [
            {
                "id": r.id,
                "company_id": r.company_id,
                "cid": r.cid,
                "source": r.source,
                "provisional_score": r.provisional_score,
                "metrics": r.metrics,
                "auditor_address": r.auditor_address,
                "tx_hash": r.tx_hash,
                "contract_address": r.contract_address,
                "timestamp": r.timestamp.isoformat() if r.timestamp else None,
                "verified_at": r.reviewed_at.isoformat() if r.reviewed_at else None,
                "onchain": r.tx_hash is not None,
                "reporting_period": r.reporting_period,
                "verdict_cid": r.verdict_cid,
                "evidence_captured": evidence_is_captured(r.evidence),
            }
            for r in reports
        ]

    return {
        "company_id": lookup_id,
        "queried_as": wanted,
        "source": "blockchain" if onchain is not None else "database",
        "records": records,
    }
