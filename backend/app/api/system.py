"""Operational system status — powers the in-app Status page.

Read-only: no secrets are exposed, only *whether* each capability is
configured, plus dashboard counts. Gated to admins (config insight is
operational data).
"""

from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_roles
from app.config import settings
from app.models import Admin as AdminModel
from app.models import Auditor, ESGReport

router = APIRouter(tags=["system"])


@router.get("/system/status")
def system_status(db: Session = Depends(get_db), _: dict = Depends(require_roles("admin"))):
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:  # pragma: no cover - degraded env
        db_ok = False

    counts: dict = {}
    if db_ok:
        counts = {
            "reports_total": db.query(ESGReport).count(),
            "awaiting_audit": db.query(ESGReport).filter(ESGReport.status == "AWAITING_AUDIT").count(),
            "verified": db.query(ESGReport).filter(ESGReport.status == "VERIFIED").count(),
            "auditors": db.query(Auditor).count(),
            "admins_bootstrap": len(settings.admin_addresses),
            "admins_runtime": db.query(AdminModel).count(),
        }

    return {
        "status": "ok" if db_ok else "degraded",
        "db_connected": db_ok,
        "integrations": {
            "ipfs": settings.pinata_configured,
            "ai": settings.groq_configured,
            "ai_model": settings.groq_model,
            "chain_rpc": bool(settings.alchemy_rpc_url),
            "chain_contract": bool(settings.contract_address),
            "chain_key": bool(settings.chain_private_key),
            "chain": settings.chain_configured,
        },
        "benchmark_present": Path(settings.benchmark_xlsx).exists(),
        "auth": {
            "jwt_secret_is_default": settings.jwt_secret == "dev-secret-change-me",
            "jwt_ttl_hours": settings.jwt_ttl_hours,
            "admin_bootstrap_count": len(settings.admin_addresses),
        },
        "counts": counts,
    }