"""Database engine, session factory and schema management."""

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

engine = create_engine(settings.database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI dependency yielding one database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Create tables (when missing) and apply self-healing column migrations.

    ``create_all`` does not alter existing tables, so the explicit migration
    guarantees every model column exists on a persisted PostgreSQL volume.
    """
    from app import models

    Base.metadata.create_all(bind=engine)
    for table, column_ddl in models.TABLE_COLUMN_DDL.items():
        ensure_columns(column_ddl, table)


def ensure_columns(column_ddl: dict, table_name: str) -> None:
    """Self-healing migration: ensure every declared column exists on disk."""
    if not inspect(engine).has_table(table_name):
        return  # fresh database: create_all already made the full schema
    existing = {c["name"] for c in inspect(engine).get_columns(table_name)}
    with engine.begin() as conn:
        for col, coltype in column_ddl.items():
            if col not in existing:
                print(f"Migration: adding column {table_name}.{col} {coltype}")
                conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN IF NOT EXISTS {col} {coltype}"))