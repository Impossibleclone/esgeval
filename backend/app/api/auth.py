"""Phase 6 — MetaMask login endpoints (nonce → signature → JWT)."""

import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_auth
from app.schemas import ChallengeRequest, VerifyRequest
from app.services import auth
from app.services.safe_errors import sanitize_detail

router = APIRouter(tags=["auth"])


@router.post("/auth/nonce")
def request_nonce(payload: ChallengeRequest, db: Session = Depends(get_db)):
    """Issue a one-time challenge message for a wallet to sign with MetaMask."""
    nonce_row, message = auth.create_nonce(db, payload.address)
    return {
        "nonce": nonce_row.nonce,
        "message": message,
        "expires_at": nonce_row.expires_at.isoformat(),
        "address": auth.normalize_address(payload.address),
    }


@router.post("/auth/verify")
def verify_signature(payload: VerifyRequest, db: Session = Depends(get_db)):
    """Verify the EIP-191 signature and mint a role-scoped session JWT."""
    try:
        token, wallet, role = auth.verify_challenge(db, payload.address, payload.signature)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=sanitize_detail(str(exc))) from exc

    return {
        "token": token,
        "wallet": wallet,
        "role": role,
        "is_auditor": role in ("admin", "auditor"),
        "is_admin": role == "admin",
        "expires_at": datetime.datetime.utcfromtimestamp(
            auth.decode_token(token)["exp"]
        ).isoformat(),
    }


@router.get("/auth/me")
def whoami(wallet: dict = Depends(require_auth)):
    """The authenticated identity and its resolved role (for UI gating).

    Works for both identity types: a wallet session returns its address, a
    password session returns its username.
    """
    auth_type = wallet.get("auth_type", "wallet")
    role = wallet["role"]
    return {
        "wallet": wallet["sub"] if auth_type == "wallet" else None,
        "username": wallet.get("username"),
        "auth_type": auth_type,
        "role": role,
        "is_auditor": role in ("admin", "auditor"),
        "is_admin": role == "admin",
    }