"""Username + password accounts (non-signing identities) and account admin.

Two identity types share one role system:

    wallet   → MetaMask login, can sign, can approve verdicts
    account  → username + password, cannot sign, can never approve

Account management lives here too (``/users``), so every identity — wallet or
account — is granted, demoted and disabled from the app (Users & Roles).
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_roles
from app.config import settings
from app.models import Admin
from app.schemas import (
    AccountCreate,
    AccountLogin,
    AccountRegister,
    AccountUpdate,
    PasswordReset,
)
from app.services import auth as auth_service
from app.services import users as users_service
from app.services.safe_errors import sanitize_detail

router = APIRouter(tags=["accounts"])


def _session_response(token: str, username: str, role: str) -> dict:
    return {
        "token": token,
        "username": username,
        "wallet": None,
        "role": role,
        "auth_type": "password",
        "is_admin": role == "admin",
        "is_auditor": role in ("admin", "auditor"),
    }


def _other_admin_exists(db: Session, exclude_user_id: int) -> bool:
    """Is there an admin other than this account?

    Wallet admins (env bootstrap + runtime table) always count, so the system
    can never be locked out by demoting the last password admin.
    """
    if settings.admin_addresses:
        return True
    if db.query(Admin).count() > 0:
        return True
    return (
        db.query(users_service.UserAccount)
        .filter(
            users_service.UserAccount.role == "admin",
            users_service.UserAccount.is_active.is_(True),
            users_service.UserAccount.id != exclude_user_id,
        )
        .count()
        > 0
    )


# ---------------------------------------------------------------------------
# Public sign-in / sign-up
# ---------------------------------------------------------------------------

@router.post("/auth/register")
def register_account(
    payload: AccountRegister,
    db: Session = Depends(get_db),
):
    """Self-service sign-up — creates a *participant* account and signs it in.

    Registration can be closed (`REGISTRATION_ENABLED=false`) for deployments
    where an admin provisions every account by hand.
    """
    if not settings.password_auth_enabled:
        raise HTTPException(status_code=403, detail="Password login is disabled on this deployment.")
    if not settings.registration_enabled:
        raise HTTPException(
            status_code=403,
            detail="Self-registration is closed — ask an administrator for an account.",
        )
    try:
        row = users_service.create_user(
            db,
            payload.username,
            payload.password,
            role="participant",
            email=payload.email,
            created_by="self-registration",
        )
    except users_service.AccountError as exc:
        raise HTTPException(status_code=400, detail=sanitize_detail(str(exc))) from exc

    token = auth_service.mint_session_token(
        row.username, row.role, auth_type="password", username=row.username
    )
    return {**_session_response(token, row.username, row.role), "user": users_service.public_view(row)}


@router.post("/auth/login")
def login_account(
    payload: AccountLogin,
    db: Session = Depends(get_db),
):
    """Username + password sign-in for non-signing users."""
    if not settings.password_auth_enabled:
        raise HTTPException(status_code=403, detail="Password login is disabled on this deployment.")
    try:
        token, username, role = auth_service.authenticate_account(
            db, payload.username, payload.password
        )
    except users_service.AccountError as exc:
        raise HTTPException(status_code=401, detail=sanitize_detail(str(exc))) from exc
    return _session_response(token, username, role)


# ---------------------------------------------------------------------------
# Account administration (admin only)
# ---------------------------------------------------------------------------

@router.get("/users")
def list_accounts(
    db: Session = Depends(get_db),
    viewer: dict = Depends(require_roles("auditor")),
):
    """All username + password accounts (never exposes password hashes).

    Auditors may read the list — who holds which role is governance
    information they need — but email addresses are admin-only. Every write
    stays admin-only.
    """
    rows = users_service.list_users(db)
    is_admin = viewer.get("role") == "admin"
    return {
        "count": len(rows),
        "users": [users_service.public_view(r, include_email=is_admin) for r in rows],
    }


@router.post("/users")
def create_account(
    payload: AccountCreate,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_roles("admin")),
):
    """Create an account with a chosen role."""
    if not settings.password_auth_enabled:
        raise HTTPException(status_code=403, detail="Password login is disabled on this deployment.")
    if payload.role not in users_service.PASSWORD_ACCOUNT_ROLES:
        raise HTTPException(
            status_code=400,
            detail=(
                "Password accounts cannot be auditors — approving a report requires a "
                "wallet signature. Add the wallet to the auditor allowlist instead."
            ),
        )
    try:
        row = users_service.create_user(
            db,
            payload.username,
            payload.password,
            role=payload.role,
            email=payload.email,
            created_by=admin.get("username") or admin.get("sub"),
        )
    except users_service.AccountError as exc:
        raise HTTPException(status_code=400, detail=sanitize_detail(str(exc))) from exc
    return {
        "message": f"Account '{row.username}' created with role '{row.role}'.",
        "user": users_service.public_view(row),
    }


@router.patch("/users/{user_id}")
def update_account(
    user_id: int,
    payload: AccountUpdate,
    db: Session = Depends(get_db),
    admin: dict = Depends(require_roles("admin")),
):
    """Change an account's role or activate/deactivate it."""
    row = db.query(users_service.UserAccount).filter(
        users_service.UserAccount.id == user_id
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Account not found.")

    if payload.role is not None and payload.role != row.role:
        if payload.role not in users_service.PASSWORD_ACCOUNT_ROLES:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Password accounts cannot be auditors — approving a report "
                    "requires a wallet signature. Add the wallet to the auditor "
                    "allowlist instead."
                ),
            )
        if row.role == "admin" and payload.role != "admin" and not _other_admin_exists(db, user_id):
            raise HTTPException(
                status_code=409,
                detail="Cannot demote the last administrator — the system would lock itself out.",
            )
        try:
            users_service.set_role(db, user_id, payload.role)
        except users_service.AccountError as exc:
            raise HTTPException(status_code=400, detail=sanitize_detail(str(exc))) from exc

    if payload.is_active is not None and payload.is_active != row.is_active:
        if (
            row.role == "admin"
            and not payload.is_active
            and not _other_admin_exists(db, user_id)
        ):
            raise HTTPException(
                status_code=409,
                detail="Cannot deactivate the last administrator — the system would lock itself out.",
            )
        users_service.set_active(db, user_id, payload.is_active)

    refreshed = db.query(users_service.UserAccount).filter(
        users_service.UserAccount.id == user_id
    ).first()
    return {
        "message": f"Account '{refreshed.username}' updated.",
        "user": users_service.public_view(refreshed),
    }


@router.post("/users/{user_id}/password")
def reset_account_password(
    user_id: int,
    payload: PasswordReset,
    db: Session = Depends(get_db),
    _: dict = Depends(require_roles("admin")),
):
    """Set a new password for an account (also clears any lockout)."""
    try:
        row = users_service.reset_password(db, user_id, payload.new_password)
    except users_service.AccountError as exc:
        status = 404 if "not found" in str(exc).lower() else 400
        raise HTTPException(status_code=status, detail=sanitize_detail(str(exc))) from exc
    return {"message": f"Password updated for '{row.username}'.", "user": users_service.public_view(row)}
