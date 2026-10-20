"""Username + password identities: hashing, policy, lockout and CRUD.

Why a second identity type
---------------------------
Some people must *sign* (auditors approving a verdict, admins signing) — that
is a wallet, proven by an EIP-191 signature. Others only need to *use* the
platform (company staff uploading reports, regulators reading the ledger) and
should not be forced to install a browser extension and manage a seed phrase.

So the platform has two identity types and one role system:

    wallet   → MetaMask login, can sign, can approve verdicts
    account  → username + password, cannot sign, can never approve

Both carry a role (``admin`` > ``auditor`` > ``participant``) and both are
managed from the app (``Users & Roles``).

Password storage
----------------
PBKDF2-HMAC-SHA256, 260k iterations, 16-byte random salt, constant-time
comparison. The stored format is ``pbkdf2_sha256$<iters>$<salt>$<hash>`` so
the work factor can be raised later without invalidating old hashes.
"""

import base64
import datetime
import hashlib
import hmac
import os
import re

from sqlalchemy.orm import Session

from app.config import settings
from app.models import UserAccount

#: Iterations for new hashes. Old hashes keep their own count (stored).
PBKDF2_ITERATIONS = 260_000
_SALT_BYTES = 16

#: Roles an account may hold. `admin` is a superset of the others.
ACCOUNT_ROLES = ("participant", "auditor", "admin")

#: Roles a *password* account may hold. `auditor` is intentionally excluded:
#: an auditor without a wallet cannot sign an approval, so granting it would
#: create a confusing role that can never exercise its main power. Wallet
#: auditors are granted on the allowlist instead.
PASSWORD_ACCOUNT_ROLES = ("participant", "admin")

_USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")

#: A tiny blocklist of passwords that must never be accepted.
_COMMON_PASSWORDS = {
    "password", "password1", "password123", "12345678", "123456789",
    "qwertyuiop", "letmein123", "welcome123", "iloveyou1", "admin123",
    "changeme", "esgeval123",
}


class AccountError(ValueError):
    """Raised for any rejected account operation (policy, duplicate, lockout)."""


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and a fresh random salt."""
    salt = os.urandom(_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return "pbkdf2_sha256${}${}${}".format(
        PBKDF2_ITERATIONS,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def verify_password(password: str, stored: str) -> bool:
    """Constant-time check of a password against a stored hash."""
    try:
        algo, iterations, salt_b64, hash_b64 = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, int(iterations)
        )
    except Exception:
        return False
    return hmac.compare_digest(digest, expected)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def normalize_username(username: str) -> str:
    """Canonical username form (trimmed, lowercased)."""
    return (username or "").strip().lower()


def validate_username(username: str) -> str:
    """Return the normalized username or raise AccountError."""
    name = normalize_username(username)
    if not _USERNAME_RE.match(name):
        raise AccountError(
            "Username must be 3-32 characters: lowercase letters, digits, "
            "dot, dash or underscore (and start with a letter or digit)."
        )
    return name


def validate_password(password: str, username: str = "") -> str:
    """Enforce the password policy; return the password unchanged."""
    if not password or len(password) < settings.password_min_length:
        raise AccountError(
            f"Password must be at least {settings.password_min_length} characters."
        )
    if len(password) > 128:
        raise AccountError("Password must be at most 128 characters.")
    lowered = password.lower()
    if lowered in _COMMON_PASSWORDS:
        raise AccountError("That password is too common — choose something unique.")
    if username and username.lower() in lowered:
        raise AccountError("Password must not contain your username.")
    if len(set(password)) < 5:
        raise AccountError("Password is too repetitive — mix more characters.")
    return password


def validate_role(role: str, *, allowed: tuple[str, ...] = ACCOUNT_ROLES) -> str:
    """Validate a role name against the allowed set."""
    if role not in allowed:
        raise AccountError(f"Role must be one of: {', '.join(allowed)}.")
    return role


# ---------------------------------------------------------------------------
# CRUD
# ---------------------------------------------------------------------------

def get_user(db: Session, username: str) -> UserAccount | None:
    return db.query(UserAccount).filter(
        UserAccount.username == normalize_username(username)
    ).first()


def create_user(
    db: Session,
    username: str,
    password: str,
    *,
    role: str = "participant",
    email: str | None = None,
    created_by: str | None = None,
    allowed_roles: tuple[str, ...] = PASSWORD_ACCOUNT_ROLES,
) -> UserAccount:
    """Create an account. Raises AccountError on invalid or duplicate input.

    ``allowed_roles`` defaults to the roles a *password* account may hold —
    an auditor without a wallet could never sign an approval, so the role
    would be a trap rather than a privilege.
    """
    name = validate_username(username)
    validate_password(password, name)
    role = validate_role(role, allowed=allowed_roles)
    if get_user(db, name):
        raise AccountError("That username is already taken.")
    if email and "@" not in email:
        raise AccountError("Enter a valid email address.")

    row = UserAccount(
        username=name,
        email=(email or None),
        password_hash=hash_password(password),
        role=role,
        is_active=True,
        created_by=created_by,
        created_at=datetime.datetime.utcnow(),
        failed_attempts=0,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def authenticate(db: Session, username: str, password: str) -> UserAccount:
    """Verify credentials and return the account, or raise AccountError.

    Failures are deliberately indistinguishable ("Invalid username or
    password") so the endpoint cannot be used to enumerate accounts.
    """
    name = normalize_username(username)
    row = get_user(db, name)
    now = datetime.datetime.utcnow()

    if row is None:
        # Spend comparable time on unknown users to blunt timing attacks.
        verify_password(password or "", hash_password("dummy-password-value"))
        raise AccountError("Invalid username or password.")

    if row.locked_until and row.locked_until > now:
        remaining = int((row.locked_until - now).total_seconds() // 60) + 1
        raise AccountError(
            f"Account locked after too many failed attempts. Try again in "
            f"{remaining} minute{'s' if remaining != 1 else ''}."
        )

    if not row.is_active:
        raise AccountError("This account has been deactivated. Contact an administrator.")

    if not verify_password(password or "", row.password_hash):
        row.failed_attempts = (row.failed_attempts or 0) + 1
        if row.failed_attempts >= settings.login_max_attempts:
            row.locked_until = now + datetime.timedelta(
                minutes=settings.login_lockout_minutes
            )
            row.failed_attempts = 0
        db.commit()
        raise AccountError("Invalid username or password.")

    # Success: clear the failure state and stamp the login.
    row.failed_attempts = 0
    row.locked_until = None
    row.last_login_at = now
    db.commit()
    db.refresh(row)
    return row


def set_role(db: Session, user_id: int, role: str) -> UserAccount:
    """Change an account's role (admin only, enforced by the API layer).

    Only the roles a password account may hold are accepted — `auditor` is a
    wallet role.
    """
    role = validate_role(role, allowed=PASSWORD_ACCOUNT_ROLES)
    row = db.query(UserAccount).filter(UserAccount.id == user_id).first()
    if row is None:
        raise AccountError("Account not found.")
    row.role = role
    db.commit()
    db.refresh(row)
    return row


def set_active(db: Session, user_id: int, is_active: bool) -> UserAccount:
    """Activate or deactivate an account (deactivated accounts cannot log in)."""
    row = db.query(UserAccount).filter(UserAccount.id == user_id).first()
    if row is None:
        raise AccountError("Account not found.")
    row.is_active = bool(is_active)
    if not row.is_active:
        row.locked_until = None
        row.failed_attempts = 0
    db.commit()
    db.refresh(row)
    return row


def reset_password(db: Session, user_id: int, new_password: str) -> UserAccount:
    """Set a new password (admin action or self-service after verification)."""
    row = db.query(UserAccount).filter(UserAccount.id == user_id).first()
    if row is None:
        raise AccountError("Account not found.")
    validate_password(new_password, row.username)
    row.password_hash = hash_password(new_password)
    row.failed_attempts = 0
    row.locked_until = None
    db.commit()
    db.refresh(row)
    return row


def list_users(db: Session) -> list[UserAccount]:
    return db.query(UserAccount).order_by(UserAccount.created_at.asc()).all()


def public_view(row: UserAccount, *, include_email: bool = True) -> dict:
    """Serialise an account for the API — never includes the password hash.

    ``include_email`` is False for non-admin readers: who has which account
    is governance information, but who owns which email address is not.
    """
    return {
        "id": row.id,
        "username": row.username,
        "email": (row.email if include_email else None),
        "role": row.role,
        "is_active": bool(row.is_active),
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "last_login_at": row.last_login_at.isoformat() if row.last_login_at else None,
        "locked": bool(row.locked_until and row.locked_until > datetime.datetime.utcnow()),
    }
