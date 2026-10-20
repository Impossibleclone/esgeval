"""Unit tests for username + password accounts (offline, sqlite in-memory).

Covers the account service (hashing, policy, lockout), the login flow that
mints a session JWT, and the role/wallet gating that separates password
sessions from wallet sessions.
"""

import datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.services import auth, users


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


GOOD_PASSWORD = "correct-horse-9"


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------

def test_hash_password_roundtrip_and_wrong_password():
    stored = users.hash_password(GOOD_PASSWORD)
    assert stored.startswith("pbkdf2_sha256$")
    assert GOOD_PASSWORD not in stored
    assert users.verify_password(GOOD_PASSWORD, stored) is True
    assert users.verify_password("wrong-password", stored) is False


def test_hashes_are_salted():
    a = users.hash_password(GOOD_PASSWORD)
    b = users.hash_password(GOOD_PASSWORD)
    assert a != b  # different salt → different hash
    assert users.verify_password(GOOD_PASSWORD, a)
    assert users.verify_password(GOOD_PASSWORD, b)


def test_verify_password_rejects_malformed_hash():
    assert users.verify_password("x", "not-a-hash") is False
    assert users.verify_password("x", "pbkdf2_sha256$abc$def") is False


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def test_create_user_normalizes_and_stores_hash(db):
    row = users.create_user(db, "  Alice.Smith ", GOOD_PASSWORD, role="participant")
    assert row.username == "alice.smith"
    assert row.password_hash != GOOD_PASSWORD
    assert users.verify_password(GOOD_PASSWORD, row.password_hash)
    assert row.is_active is True
    assert row.failed_attempts == 0


def test_create_user_rejects_duplicate(db):
    users.create_user(db, "alice", GOOD_PASSWORD)
    with pytest.raises(users.AccountError, match="already taken"):
        users.create_user(db, "alice", GOOD_PASSWORD)


@pytest.mark.parametrize("bad", ["ab", "a b", "x" * 40, "_leading"])
def test_create_user_rejects_invalid_usernames(db, bad):
    with pytest.raises(users.AccountError):
        users.create_user(db, bad, GOOD_PASSWORD)


def test_create_user_rejects_weak_password(db):
    with pytest.raises(users.AccountError, match="at least"):
        users.create_user(db, "alice", "short")
    with pytest.raises(users.AccountError, match="common"):
        users.create_user(db, "alice", "password123")
    with pytest.raises(users.AccountError, match="username"):
        users.create_user(db, "alice", "alice-alice-1")


def test_create_user_rejects_unknown_role(db):
    with pytest.raises(users.AccountError, match="Role must be one of"):
        users.create_user(db, "alice", GOOD_PASSWORD, role="superuser")


def test_password_accounts_cannot_be_auditors(db):
    # An auditor without a wallet could never sign an approval, so the role
    # is refused for password accounts (wallets get it via the allowlist).
    with pytest.raises(users.AccountError, match="Role must be one of"):
        users.create_user(db, "alice", GOOD_PASSWORD, role="auditor")
    row = users.create_user(db, "alice", GOOD_PASSWORD)
    with pytest.raises(users.AccountError, match="Role must be one of"):
        users.set_role(db, row.id, "auditor")


def test_password_account_roles_are_limited_to_participant_and_admin(db):
    assert users.PASSWORD_ACCOUNT_ROLES == ("participant", "admin")
    assert "auditor" in users.ACCOUNT_ROLES  # …but it is a valid role overall


# ---------------------------------------------------------------------------
# Authentication + lockout
# ---------------------------------------------------------------------------

def test_authenticate_returns_account_and_updates_last_login(db):
    users.create_user(db, "alice", GOOD_PASSWORD)
    row = users.authenticate(db, "alice", GOOD_PASSWORD)
    assert row.username == "alice"
    assert row.last_login_at is not None
    assert row.failed_attempts == 0


def test_authenticate_rejects_wrong_password(db):
    users.create_user(db, "alice", GOOD_PASSWORD)
    with pytest.raises(users.AccountError, match="Invalid username or password"):
        users.authenticate(db, "alice", "nope-not-it")


def test_authenticate_unknown_user_gives_same_message(db):
    with pytest.raises(users.AccountError, match="Invalid username or password"):
        users.authenticate(db, "ghost", GOOD_PASSWORD)


def test_repeated_failures_lock_the_account(db):
    users.create_user(db, "alice", GOOD_PASSWORD)
    for _ in range(auth.settings.login_max_attempts):
        with pytest.raises(users.AccountError):
            users.authenticate(db, "alice", "wrong-one")
    # locked out now — even the correct password is refused
    with pytest.raises(users.AccountError, match="locked"):
        users.authenticate(db, "alice", GOOD_PASSWORD)
    # ...until the lockout window passes
    row = users.get_user(db, "alice")
    row.locked_until = datetime.datetime.utcnow() - datetime.timedelta(minutes=1)
    db.commit()
    assert users.authenticate(db, "alice", GOOD_PASSWORD).username == "alice"


def test_deactivated_account_cannot_log_in(db):
    users.create_user(db, "alice", GOOD_PASSWORD)
    row = users.get_user(db, "alice")
    users.set_active(db, row.id, False)
    with pytest.raises(users.AccountError, match="deactivated"):
        users.authenticate(db, "alice", GOOD_PASSWORD)


# ---------------------------------------------------------------------------
# Session minting + role gating
# ---------------------------------------------------------------------------

def test_account_login_mints_password_session(db):
    users.create_user(db, "alice", GOOD_PASSWORD, role="admin")
    token, username, role = auth.authenticate_account(db, "alice", GOOD_PASSWORD)
    claims = auth.decode_token(token)
    assert claims["sub"] == "alice"
    assert claims["username"] == "alice"
    assert claims["role"] == "admin"
    assert claims["auth_type"] == "password"
    assert claims["exp"] > claims["iat"]


def test_wallet_session_is_marked_as_wallet(db):
    from eth_account import Account as EthAccount
    from eth_account.messages import encode_defunct

    key = "0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d"
    addr = EthAccount.from_key(key).address.lower()
    _, message = auth.create_nonce(db, addr)
    sig = EthAccount.sign_message(
        encode_defunct(text=message), private_key=key
    ).signature.hex()
    token, _, _ = auth.verify_challenge(db, addr, sig)
    assert auth.decode_token(token)["auth_type"] == "wallet"


def test_require_wallet_rejects_password_sessions():
    from app.api.deps import require_wallet

    assert require_wallet({"sub": "0x1", "role": "admin", "auth_type": "wallet"})
    with pytest.raises(HTTPException) as exc:
        require_wallet({"sub": "alice", "role": "admin", "auth_type": "password"})
    assert exc.value.status_code == 403
    assert "MetaMask" in exc.value.detail


def test_role_gate_applies_to_accounts_too():
    from app.api.deps import require_roles

    check = require_roles("admin")
    assert check({"sub": "alice", "role": "admin", "auth_type": "password"})
    with pytest.raises(HTTPException) as exc:
        check({"sub": "bob", "role": "participant", "auth_type": "password"})
    assert exc.value.status_code == 403


def test_identity_label_distinguishes_identity_types():
    from app.api.deps import identity_label

    assert identity_label({"sub": "0xabc", "auth_type": "wallet"}) == "0xabc"
    assert identity_label({"sub": "alice", "username": "alice", "auth_type": "password"}) == "alice"


# ---------------------------------------------------------------------------
# Administration
# ---------------------------------------------------------------------------

def test_set_role_and_deactivate(db):
    row = users.create_user(db, "alice", GOOD_PASSWORD)
    users.set_role(db, row.id, "admin")
    assert users.get_user(db, "alice").role == "admin"
    users.set_active(db, row.id, False)
    assert users.get_user(db, "alice").is_active is False


def test_reset_password_clears_lockout(db):
    row = users.create_user(db, "alice", GOOD_PASSWORD)
    for _ in range(auth.settings.login_max_attempts):
        with pytest.raises(users.AccountError):
            users.authenticate(db, "alice", "wrong-one")
    users.reset_password(db, row.id, "brand-new-pass-1")
    assert users.authenticate(db, "alice", "brand-new-pass-1").username == "alice"


def test_public_view_never_leaks_the_hash(db):
    row = users.create_user(db, "alice", GOOD_PASSWORD)
    view = users.public_view(row)
    assert "password_hash" not in view
    assert view["username"] == "alice"
    assert view["role"] == "participant"
    assert view["is_active"] is True


def test_public_view_can_hide_the_email(db):
    # Auditors may read the account list; who owns which email is admin-only.
    row = users.create_user(db, "alice", GOOD_PASSWORD, email="alice@example.com")
    assert users.public_view(row)["email"] == "alice@example.com"
    assert users.public_view(row, include_email=False)["email"] is None
    assert users.public_view(row, include_email=False)["username"] == "alice"
