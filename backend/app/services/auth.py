"""Phase 6 — MetaMask RBAC authentication (whitepaper §9, §11).

Flow (challenge → signature → session):

    1. ``POST /auth/nonce`` — the wallet requests a one-time nonce. The server
       stores it (10-minute expiry) and returns the exact message to sign.
    2. The user signs it with MetaMask (EIP-191 ``personal_sign``).
    3. ``POST /auth/verify`` — the server recovers the signer from the
       signature (eth_account) and requires it to equal the claimed address
       and the active nonce. On success a short-lived JWT is minted carrying
       the wallet and its *role*.

Roles are resolved deterministically from the allowlist tables:

    admin          address listed in settings.admin_addresses (env)
    auditor        address in the ``auditors`` allowlist (admin-managed)
    participant    any other verified wallet (can upload / submit)

There is a second identity type — **username + password accounts** (see
:mod:`app.services.users`) for people who do not sign with a wallet. They get
the same role system and the same JWT shape, but their session carries
``auth_type="password"`` and can never approve a verdict (approval requires a
wallet signature).

Signatures and JWTs never leave the backend; the frontend only ever holds the
token. GET/read endpoints stay public (the public ledger is a feature), while
mutating endpoints are gated via ``app.api.deps.require_auth/require_roles``.
"""

import datetime
import secrets

import jwt
from eth_account import Account as EthAccount
from eth_account.messages import encode_defunct
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Admin, Auditor, AuthNonce
from app.services.safe_errors import sanitize_detail

#: How long a nonce stays valid before it expires, and how long a JWT lives.
NONCE_TTL_MINUTES = 10

#: Exact text the wallet is asked to sign. The nonce endpoint returns the
#: fully rendered message so the frontend can sign it verbatim (no drift).
def auth_message(nonce: str) -> str:
    return f"ESG Eval — Authentication\nNonce: {nonce}"


def normalize_address(address: str) -> str:
    """Canonical wallet form used everywhere (lowercase, 0x kept)."""
    return address.strip().lower()


def create_nonce(db: Session, address: str) -> tuple[AuthNonce, str]:
    """Issue a fresh one-time challenge for a wallet (invalidates old ones)."""
    addr = normalize_address(address)
    now = datetime.datetime.utcnow()

    # One active nonce per wallet — supersede any outstanding previous nonce.
    db.query(AuthNonce).filter(
        AuthNonce.address == addr, AuthNonce.used.is_(False)
    ).update({AuthNonce.used: True}, synchronize_session=False)

    nonce = secrets.token_hex(8)
    row = AuthNonce(
        address=addr,
        nonce=nonce,
        created_at=now,
        expires_at=now + datetime.timedelta(minutes=NONCE_TTL_MINUTES),
        used=False,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row, auth_message(nonce)


def verify_challenge(db: Session, address: str, signature: str) -> tuple[str, str, str]:
    """Verify an EIP-191 signature against the active nonce; mint a JWT.

    Returns ``(token, wallet, role)`` or raises ValueError with a reason.
    The nonce is consumed (one-time) regardless of the outcome.
    """
    addr = normalize_address(address)
    now = datetime.datetime.utcnow()

    row = (
        db.query(AuthNonce)
        .filter(
            AuthNonce.address == addr,
            AuthNonce.used.is_(False),
            AuthNonce.expires_at > now,
        )
        .order_by(AuthNonce.id.desc())
        .first()
    )
    if row is None:
        raise ValueError("No active authentication challenge. Request a new nonce.")

    row.used = True
    db.commit()

    try:
        recovered = EthAccount.recover_message(
            encode_defunct(text=auth_message(row.nonce)), signature=signature
        )
    except Exception as exc:
        # Sanitized: the raw eth_account error can carry implementation detail.
        raise ValueError(sanitize_detail(f"Malformed signature: {exc}")) from exc

    if normalize_address(recovered) != addr:
        raise ValueError("Signature does not match the claimed wallet address.")

    role = resolve_role(db, addr)
    token = mint_session_token(addr, role, auth_type="wallet")
    return token, addr, role


def mint_session_token(
    subject: str, role: str, *, auth_type: str, username: str | None = None
) -> str:
    """Mint a role-scoped session JWT.

    ``auth_type`` is ``"wallet"`` (identity proved by an EIP-191 signature) or
    ``"password"`` (identity proved by a username + password). The backend
    uses it to refuse signing actions for password sessions.
    """
    issued = datetime.datetime.utcnow()
    payload = {
        "sub": subject,
        "role": role,
        "auth_type": auth_type,
        "iat": int(issued.timestamp()),
        "exp": int((issued + datetime.timedelta(hours=settings.jwt_ttl_hours)).timestamp()),
    }
    if username:
        payload["username"] = username
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def authenticate_account(db: Session, username: str, password: str) -> tuple[str, str, str]:
    """Verify username + password and mint a session JWT.

    Returns ``(token, username, role)`` or raises ``AccountError`` with a
    user-safe reason (invalid credentials, deactivated, locked out).
    """
    from app.services import users as users_service

    row = users_service.authenticate(db, username, password)
    token = mint_session_token(
        row.username, row.role, auth_type="password", username=row.username
    )
    return token, row.username, row.role


def resolve_role(db: Session, address: str) -> str:
    """Deterministic role resolution: admin > auditor > participant."""
    addr = normalize_address(address)
    if is_admin(db, addr):
        return "admin"
    if is_auditor(db, addr):
        return "auditor"
    return "participant"


def is_auditor(db: Session, address: str) -> bool:
    addr = normalize_address(address)
    return (
        db.query(Auditor).filter(Auditor.address == addr).first() is not None
    )


def is_admin(db: Session, address: str) -> bool:
    """Admin = env bootstrap (`ADMIN_ADDRESSES`) OR runtime `admins` table."""
    addr = normalize_address(address)
    if addr in settings.admin_addresses:
        return True
    return db.query(Admin).filter(Admin.address == addr).first() is not None


def decode_token(token: str) -> dict:
    """Decode and validate a JWT; raises jwt.PyJWTError on failure."""
    return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])