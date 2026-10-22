"""SQLAlchemy ORM models.

Central place for every persisted table used by the pipeline. The table/column
DDL dictionary below is the single source of truth for the self-healing
migration in :mod:`app.database` (keep model and DDL in sync).
"""

import datetime

from sqlalchemy import JSON, Boolean, Column, DateTime, Integer, String

from app.database import Base

# DDL per table. ``init_db`` calls ``create_all`` for new tables, then
# ``ensure_columns`` per table so a column added on an existing volume is
# created via ALTER TABLE. Keep in sync with the models below.
TABLE_COLUMN_DDL = {
    "esg_reports": {
        "id": "SERIAL PRIMARY KEY",
        "company_id": "VARCHAR",
        "cid": "VARCHAR",
        "source": "VARCHAR",
        "status": "VARCHAR DEFAULT 'PENDING'",
        "provisional_score": "INTEGER",
        "metrics": "JSON",
        "score_breakdown": "JSON",
        "auditor_address": "VARCHAR",
        "auditor_signature": "TEXT",
        "tx_hash": "VARCHAR",
        "contract_address": "VARCHAR",
        "timestamp": "TIMESTAMP",
        "submitted_by": "VARCHAR",
        "extraction_mode": "VARCHAR DEFAULT 'single_pass'",
        "reporting_period": "VARCHAR",
        "verdict_cid": "VARCHAR",
        "audit_note": "TEXT",
        "original_metrics": "JSON",
        "corrections": "JSON",
        "reviewed_at": "TIMESTAMP",
        "evidence": "JSON",
    },
    "auth_nonces": {
        "id": "SERIAL PRIMARY KEY",
        "address": "VARCHAR",
        "nonce": "VARCHAR",
        "created_at": "TIMESTAMP",
        "expires_at": "TIMESTAMP",
        "used": "BOOLEAN DEFAULT FALSE",
    },
    "auditors": {
        "id": "SERIAL PRIMARY KEY",
        "address": "VARCHAR",
        "label": "VARCHAR",
        "added_by": "VARCHAR",
        "created_at": "TIMESTAMP",
    },
    "admins": {
        "id": "SERIAL PRIMARY KEY",
        "address": "VARCHAR",
        "added_by": "VARCHAR",
        "created_at": "TIMESTAMP",
    },
    # Username + password identities for users who do not sign with a wallet
    # (company participants, back-office staff). They can never approve a
    # report — that needs a wallet signature — but they can hold the same
    # roles and are managed from the app like every other identity.
    "users": {
        "id": "SERIAL PRIMARY KEY",
        "username": "VARCHAR",
        "email": "VARCHAR",
        "password_hash": "VARCHAR",
        "role": "VARCHAR DEFAULT 'participant'",
        "is_active": "BOOLEAN DEFAULT TRUE",
        "created_by": "VARCHAR",
        "created_at": "TIMESTAMP",
        "last_login_at": "TIMESTAMP",
        "failed_attempts": "INTEGER DEFAULT 0",
        "locked_until": "TIMESTAMP",
    },
}

# Backwards-compatible alias for consumers of the old single-table dict.
COLUMN_DDL = TABLE_COLUMN_DDL["esg_reports"]


class ESGReport(Base):
    """A single uploaded report tracked through the verification pipeline."""

    __tablename__ = "esg_reports"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(String, index=True)
    cid = Column(String, nullable=True)
    source = Column(String, nullable=True, default="pdf")  # pdf | form | api
    status = Column(String, default="PENDING")  # PENDING, AWAITING_AUDIT, VERIFIED
    provisional_score = Column(Integer, nullable=True)
    metrics = Column(JSON, nullable=True)
    score_breakdown = Column(JSON, nullable=True)
    auditor_address = Column(String, nullable=True)
    auditor_signature = Column(String, nullable=True)
    tx_hash = Column(String, nullable=True)
    contract_address = Column(String, nullable=True)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)
    submitted_by = Column(String, nullable=True)  # authenticated wallet address
    extraction_mode = Column(String, nullable=True, default="single_pass")  # single_pass | rag | rag+fallback
    reporting_period = Column(String, nullable=True)  # e.g. FY2024, Q1 2025
    #: CID of the signed *verdict manifest* (metrics, score breakdown, corrections,
    #: extraction provenance). The auditor's signature commits to this CID, so the
    #: full reasoning behind a verdict — not just its number — is pinned on IPFS.
    verdict_cid = Column(String, nullable=True)
    audit_note = Column(String, nullable=True)  # rejection reason or correction note
    original_metrics = Column(JSON, nullable=True)  # snapshot before auditor corrections
    corrections = Column(JSON, nullable=True)  # [{key, from, to, note, by, at}]
    reviewed_at = Column(DateTime, nullable=True)  # last review, correction, rejection or approval action
    #: Deterministic per-KPI source evidence captured at ingestion: page number,
    #: quoted sentence and whether the extracted value was found verbatim. Null
    #: on reports ingested before evidence capture existed — older rows are
    #: labelled "evidence not captured" rather than back-filled with guesses.
    evidence = Column(JSON, nullable=True)


class AuthNonce(Base):
    """One-time challenge issued to a wallet for MetaMask login."""

    __tablename__ = "auth_nonces"

    id = Column(Integer, primary_key=True, index=True)
    address = Column(String, index=True)  # normalized lowercase
    nonce = Column(String)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)
    used = Column(Boolean, default=False)


class Auditor(Base):
    """Allowlisted oracle addresses permitted to approve/verify reports."""

    __tablename__ = "auditors"

    id = Column(Integer, primary_key=True, index=True)
    address = Column(String, index=True)  # normalized lowercase
    label = Column(String, nullable=True)  # human name, e.g. "NIST Lead Auditor"
    added_by = Column(String, nullable=True)  # admin wallet that added this auditor
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class Admin(Base):
    """Runtime admin wallets.

    `ADMIN_ADDRESSES` in the environment bootstraps the first admins; after
    that, wallets can be granted/revoked here (in-app) without touching config.
    A wallet that appears in the environment *and* the table is equivalent —
    the env bootstrap cannot be removed through the API (it returns 409) so a
    misconfigured runtime can never lock the last administrator out.
    """

    __tablename__ = "admins"

    id = Column(Integer, primary_key=True, index=True)
    address = Column(String, index=True)  # normalized lowercase
    added_by = Column(String, nullable=True)  # wallet that granted this role
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class UserAccount(Base):
    """A username + password identity (no wallet, therefore no signing key).

    Roles work exactly as they do for wallets (``participant`` / ``auditor`` /
    ``admin``), but a password session can never *approve* a report: signing
    the verdict is what proves the oracle's identity, so approval always
    requires a wallet session (see ``app.api.deps.require_wallet``).

    Passwords are stored as PBKDF2-HMAC-SHA256 hashes with a per-user salt —
    never in plain text, never reversible.
    """

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)  # normalized lowercase
    email = Column(String, nullable=True)
    password_hash = Column(String)
    role = Column(String, default="participant")  # participant | auditor | admin
    is_active = Column(Boolean, default=True)  # deactivated instead of deleted
    created_by = Column(String, nullable=True)  # admin who created the account
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    last_login_at = Column(DateTime, nullable=True)
    failed_attempts = Column(Integer, default=0)  # consecutive failed logins
    locked_until = Column(DateTime, nullable=True)  # lockout window