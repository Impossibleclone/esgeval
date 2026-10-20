"""Internal details must never reach an API client.

Covers the sanitizer (URLs, secrets, key material, dumps), the upstream
failure helper, and the two global exception handlers in ``app.main``.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.services.safe_errors import sanitize_detail, upstream_failure


# ---------------------------------------------------------------------------
# sanitize_detail
# ---------------------------------------------------------------------------

def test_sanitize_detail_removes_urls_because_they_carry_api_keys():
    text = "POST https://polygon-amoy.g.alchemy.com/v2/SUPERSECRET timed out"
    out = sanitize_detail(text)
    assert "SUPERSECRET" not in out
    assert "alchemy.com" not in out
    assert "<url>" in out


def test_sanitize_detail_removes_secret_values():
    out = sanitize_detail("api_key=abcd1234efgh5678 was rejected")
    assert "abcd1234efgh5678" not in out
    assert "<redacted>" in out


def test_sanitize_detail_removes_private_key_material():
    key = "0x" + "ab" * 32
    out = sanitize_detail(f"failed with key {key}")
    assert "abab" not in out
    assert "<redacted>" in out


def test_sanitize_detail_keeps_ordinary_prose():
    assert (
        sanitize_detail("Password must be at least 10 characters.")
        == "Password must be at least 10 characters."
    )
    # A short value after a colon is prose, not a secret.
    assert sanitize_detail("Password: too short") == "Password: too short"


def test_sanitize_detail_collapses_newlines_and_caps_length():
    assert "\n" not in sanitize_detail("line1\nline2\tline3")
    assert len(sanitize_detail("x" * 500)) <= 200


def test_sanitize_detail_handles_empty():
    assert sanitize_detail("") == "Unexpected error."
    assert sanitize_detail(None) == "Unexpected error."


# ---------------------------------------------------------------------------
# upstream_failure
# ---------------------------------------------------------------------------

def test_upstream_failure_returns_a_clean_detail():
    exc = RuntimeError("POST https://polygon-amoy.g.alchemy.com/v2/TOPSECRET failed")
    http_exc = upstream_failure(
        "Chain commit",
        exc,
        public="Chain commit failed. Check the RPC configuration.",
    )
    assert http_exc.status_code == 502
    assert "TOPSECRET" not in http_exc.detail
    assert http_exc.detail == "Chain commit failed. Check the RPC configuration."


# ---------------------------------------------------------------------------
# Global handlers
# ---------------------------------------------------------------------------

def test_unhandled_exception_returns_a_generic_500():
    from app.main import unhandled_exception_handler

    app = FastAPI()
    app.add_exception_handler(Exception, unhandled_exception_handler)

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    client = TestClient(app, raise_server_exceptions=False)
    response = client.get("/boom")
    assert response.status_code == 500
    detail = response.json()["detail"]
    assert "secret internal detail" not in detail
    assert detail == "Internal server error. The failure was logged server-side."


def test_validation_errors_become_one_readable_sentence():
    from app.main import validation_exception_handler

    app = FastAPI()
    app.add_exception_handler(
        __import__("fastapi").exceptions.RequestValidationError,
        validation_exception_handler,
    )

    class Payload(BaseModel):
        count: int

    @app.post("/items")
    def create(payload: Payload):
        return {"ok": True}

    client = TestClient(app)
    response = client.post("/items", json={"count": "not-a-number"})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert isinstance(detail, str)
    assert "count" in detail
    assert "not-a-number" not in detail or "invalid" in detail.lower()
