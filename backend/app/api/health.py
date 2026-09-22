"""Health and root endpoints."""

from fastapi import APIRouter

from app.config import settings

router = APIRouter(tags=["system"])


@router.get("/health")
def health():
    return {
        "status": "ok",
        "db": "connected",
        "chain_configured": settings.chain_configured,
        "pinata_configured": settings.pinata_configured,
        "groq_configured": settings.groq_configured,
    }


@router.get("/")
def read_root():
    return {"status": "ok", "message": "ESG Eval Backend Running"}