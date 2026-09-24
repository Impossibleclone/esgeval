"""FastAPI application entrypoint.

Run with: ``uvicorn app.main:app --host 0.0.0.0 --port 8000``
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import audit, health, history, kpis, reports, submissions
from app.database import init_db


def _init_db_best_effort() -> None:
    """Apply schema migrations at startup, but never prevent the app from
    booting (DB-dependent endpoints surface real errors per request)."""
    try:
        init_db()
    except Exception as exc:  # pragma: no cover - depends on environment
        print(f"WARNING: database unavailable at startup: {exc}")


_init_db_best_effort()

app = FastAPI(title="ESG Eval API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(kpis.router)
app.include_router(reports.router)
app.include_router(submissions.router)
app.include_router(audit.router)
app.include_router(history.router)