"""Unit tests for the Phase 6 RBAC auth service (offline, sqlite in-memory).

Uses a throwaway eth_account key to *actually sign* the challenge, so the
EIP-191 recovery path is exercised without any blockchain or network.
"""

import datetime

import jwt
import pytest
from eth_account import Account as EthAccount
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Auditor
from app.services import auth

# A deterministic test wallet (private key → address).
TEST_KEY = "0x59c6995e998f97a5a0044966f0945389dc9e86dae88c7a8412f4603b6b78690d"
TEST_ADDR = EthAccount.from_key(TEST_KEY).address.lower()


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def _sign(message: str, key=TEST_KEY) -> str:
    from eth_account.messages import encode_defunct

    return EthAccount.sign_message(encode_defunct(text=message), private_key=key).signature.hex()


def _login(db, address=TEST_ADDR, key=TEST_KEY):
    """Full nonce → sign → verify flow; returns (token, wallet, role)."""
    _, message = auth.create_nonce(db, address)
    sig = _sign(message, key)
    return auth.verify_challenge(db, address, sig)


def test_create_nonce_mints_single_active_challenge(db):
    row, message = auth.create_nonce(db, TEST_ADDR)
    assert row.nonce
    assert message.startswith("ESG Eval") and f"Nonce: {row.nonce}" in message

    # requesting again supersedes the previous; exactly one stays active
    row2, msg2 = auth.create_nonce(db, TEST_ADDR)
    assert row2.nonce != row.nonce
    assert msg2 != message
    active = (
        db.query(auth.AuthNonce)
        .filter(
            auth.AuthNonce.address == TEST_ADDR,
            auth.AuthNonce.used.is_(False),
            auth.AuthNonce.expires_at > datetime.datetime.utcnow(),
        )
        .all()
    )
    assert [n.id for n in active] == [row2.id]


def test_verify_returns_participant_role_and_valid_jwt(db):
    token, wallet, role = _login(db)
    assert wallet == TEST_ADDR
    assert role == "participant"
    claims = auth.decode_token(token)
    assert claims["sub"] == TEST_ADDR
    assert claims["role"] == "participant"
    assert claims["exp"] > claims["iat"]
    # nonce consumed (single use)
    assert db.query(auth.AuthNonce).filter_by(used=True).count() == 1


def test_verify_rejects_wrong_signature(db):
    _, message = auth.create_nonce(db, TEST_ADDR)
    with pytest.raises(ValueError, match="Signature"):
        auth.verify_challenge(db, TEST_ADDR, _sign(message + "X"))


def test_verify_rejects_claimed_address_mismatch(db):
    other = EthAccount.create().address.lower()  # random other wallet
    _, message = auth.create_nonce(db, other)
    # sign with TEST_KEY but claim `other` → recovered != claimed
    with pytest.raises(ValueError, match="does not match"):
        auth.verify_challenge(db, other, _sign(message))


def test_verify_rejects_no_active_nonce(db):
    with pytest.raises(ValueError, match="No active"):
        auth.verify_challenge(db, TEST_ADDR, _sign("whatever"))


def test_verify_rejects_expired_nonce(db):
    row, message = auth.create_nonce(db, TEST_ADDR)
    row.expires_at = datetime.datetime.utcnow() - datetime.timedelta(minutes=1)
    db.commit()
    with pytest.raises(ValueError, match="No active"):
        auth.verify_challenge(db, TEST_ADDR, _sign(message))


def test_resolve_role_defaults_and_allowlist(db):
    assert auth.resolve_role(db, TEST_ADDR) == "participant"
    db.add(Auditor(address=TEST_ADDR, label="Test Auditor"))
    db.commit()
    assert auth.resolve_role(db, TEST_ADDR) == "auditor"


def test_resolve_role_admin_from_env(monkeypatch, db):
    monkeypatch.setattr(auth.settings, "admin_addresses", [TEST_ADDR])
    assert auth.resolve_role(db, TEST_ADDR) == "admin"
    # admin supersedes the allowlist too
    db.add(Auditor(address=TEST_ADDR, label="x"))
    db.commit()
    assert auth.resolve_role(db, TEST_ADDR) == "admin"


def test_verify_mints_auditor_role_when_allowlisted(db):
    db.add(Auditor(address=TEST_ADDR, label="Lead Auditor"))
    db.commit()
    token, _, role = _login(db)
    assert role == "auditor"
    assert auth.decode_token(token)["role"] == "auditor"


def test_verify_mints_admin_role_when_in_admin_addresses(monkeypatch, db):
    monkeypatch.setattr(auth.settings, "admin_addresses", [TEST_ADDR])
    token, _, role = _login(db)
    assert role == "admin"
    assert auth.decode_token(token)["role"] == "admin"


def test_decode_token_rejects_garbage():
    with pytest.raises(jwt.PyJWTError):
        auth.decode_token("not.a.token")


def test_require_roles_gating():
    from fastapi import HTTPException

    from app.api.deps import require_roles

    check = require_roles("auditor")
    # matching role and admin superset both pass
    assert check({"sub": "0x1", "role": "auditor"})["role"] == "auditor"
    assert check({"sub": "0x1", "role": "admin"})["role"] == "admin"
    # participant is denied for auditor-only actions
    with pytest.raises(HTTPException) as exc:
        check({"sub": "0x1", "role": "participant"})
    assert exc.value.status_code == 403

    admin_only = require_roles("admin")
    with pytest.raises(HTTPException) as exc:
        admin_only({"sub": "0x1", "role": "auditor"})
    assert exc.value.status_code == 403