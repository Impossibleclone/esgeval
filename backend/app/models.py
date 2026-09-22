"""SQLAlchemy ORM models.

Central place for every persisted table used by the pipeline. The column DDL
dictionary below is the single source of truth for the self-healing migration
in :mod:`app.database` (keep model and DDL in sync).
"""

import datetime

from sqlalchemy import JSON, Column, DateTime, Integer, String

from app.database import Base


# DDL for every column in ESGReport. Kept in sync with the model below.
COLUMN_DDL = {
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
}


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