"""FastAPI application entrypoint.

Run with: ``uvicorn app.main:app --host 0.0.0.0 --port 8000``
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.requests import Request

from app.api import (
    admins,
    audit,
    auth,
    auditors,
    comparison,
    health,
    history,
    ipfs,
    kpis,
    regulator,
    reports,
    submissions,
    system,
    users,
)
from app.config import settings
from app.database import init_db

logger = logging.getLogger("esg_eval")


def _init_db_best_effort() -> None:
    """Apply schema migrations at startup, but never prevent the app from
    booting (DB-dependent endpoints surface real errors per request)."""
    try:
        init_db()
    except Exception as exc:  # pragma: no cover - depends on environment
        print(f"WARNING: database unavailable at startup: {exc}")


_init_db_best_effort()


def _warmup_rag_model() -> None:
    """Eagerly download/load the local embedding model at startup so the first
    large-report upload does not stall on a ~130MB one-time download."""
    try:
        from app.services import rag

        rag.warmup()
    except Exception as exc:  # pragma: no cover - network-dependent
        print(f"WARNING: embedding model warmup skipped: {exc}")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _warmup_rag_model()
    yield


app = FastAPI(title="ESG Eval API", version="1.0.0", lifespan=lifespan)

# CORS: permissive in dev ("*"), explicit in production via TRUSTED_ORIGINS.
# The frontend is served from a different origin than the API, so it must be
# listed explicitly once the app is served over HTTPS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.trusted_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Last line of defence: a bug must never reach the client as a dump.

    The traceback is logged server-side; the client gets one clean sentence.
    """
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. The failure was logged server-side."},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Turn FastAPI's validation list into one readable sentence.

    The default 422 body is a list of objects — useful for a machine, noisy
    for a human. The frontend renders `detail` verbatim, so it must be a
    clean string.
    """
    problems = []
    for err in exc.errors():
        field = ".".join(
            str(part) for part in err.get("loc", []) if part not in ("body", "query", "path")
        )
        problems.append(f"{field or 'input'}: {err.get('msg', 'invalid value')}")
    detail = "; ".join(problems)[:300] or "Invalid request."
    return JSONResponse(status_code=422, content={"detail": detail})

app.include_router(health.router)
app.include_router(kpis.router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(auditors.router)
app.include_router(admins.router)
app.include_router(reports.router)
app.include_router(submissions.router)
app.include_router(audit.router)
app.include_router(history.router)
app.include_router(comparison.router)
app.include_router(regulator.router)
app.include_router(ipfs.router)
app.include_router(system.router)
