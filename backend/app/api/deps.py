"""Shared FastAPI dependencies (DB session + RBAC auth).

The RBAC dependencies decode the JWT minted by ``/auth/verify`` and expose
``{"sub": wallet, "role": role}`` to handlers:

    wallet = Depends(require_auth)              # any verified wallet
    wallet = Depends(require_roles("auditor"))  # allowlisted auditor (or admin)
    wallet = Depends(require_roles("admin"))    # allowlist management

Roles always permit a superset: an admin satisfies every role requirement.
"""

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.database import get_db
from app.services.auth import decode_token

__all__ = [
    "get_db",
    "require_auth",
    "require_auth_optional",
    "require_roles",
    "require_wallet",
    "identity_label",
]

_bearer = HTTPBearer(auto_error=False)


def require_auth(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict:
    """Require a valid Bearer JWT; returns ``{"sub", "role", ...}`` claims."""
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Sign in with MetaMask.",
        )
    try:
        return decode_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token.",
        ) from exc


def require_auth_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict | None:
    """Like ``require_auth`` but anonymous requests yield ``None`` instead of
    401 — for endpoints that are richer when authenticated (e.g. ``mine=true``
    on GET /reports) without breaking their public baseline."""
    if credentials is None or not credentials.credentials:
        return None
    try:
        return decode_token(credentials.credentials)
    except jwt.PyJWTError:
        return None


def require_roles(*roles: str):
    """Dependency factory: allow only the given roles (admins always pass)."""

    def _check(wallet: dict = Depends(require_auth)) -> dict:
        role = wallet.get("role")
        # Admin is the only superset: normal gates never apply to it.
        if role != "admin" and role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{role}' is not allowed to perform this action "
                       f"(requires one of: {', '.join(roles)}).",
            )
        return wallet

    return _check


def require_wallet(session: dict = Depends(require_auth)) -> dict:
    """Require a *wallet* session (MetaMask), not a username/password one.

    Approving a report is a cryptographic act: the verdict is signed with the
    auditor's wallet, and that signature is what the chain and the public
    ledger attest to. A password account has no key to sign with, so it can
    never approve — separation of duties by construction.
    """
    if session.get("auth_type", "wallet") != "wallet":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This action requires a MetaMask wallet session — a "
                   "username/password account cannot sign.",
        )
    return session


def identity_label(session: dict) -> str:
    """The audit-trail identity of a session: username or wallet address.

    Stored in ``esg_reports.submitted_by`` so the platform can attribute a
    submission to whoever actually made it, whichever way they signed in.
    """
    if session.get("auth_type") == "password":
        return session.get("username") or session.get("sub", "")
    return session.get("sub", "")