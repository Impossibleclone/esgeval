"""Keep internals out of API responses.

Every error that reaches a client goes through here. Two rules:

1. **The client gets a short, actionable, generic message.** Never a raw
   exception, never an upstream response body, never a stack trace.
2. **The real error is logged server-side only** — and even there, URLs and
   secrets are redacted, because an Alchemy/Pinata exception usually embeds
   the request URL, and that URL *is* the API key.

Used by the IPFS, blockchain and auth services, and by the global exception
handler in :mod:`app.main`.
"""

import logging
import re

from fastapi import HTTPException

logger = logging.getLogger("esg_eval")

#: A URL may carry the provider API key in its path — redact it everywhere.
_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
#: `api_key=…`, `secret: …`, `token=…` — but only when a real value follows,
#: so ordinary prose ("Password: too short") is left alone.
_SECRET_RE = re.compile(
    r"(?i)\b(api[_-]?key|secret|token|password|authorization)\b\s*[=:]\s*[\"']?[A-Za-z0-9_\-./+=]{8,}[\"']?"
)
#: 32-byte hex private key material.
_PRIVATE_KEY_RE = re.compile(r"\b0x[0-9a-fA-F]{64}\b")

MAX_DETAIL_LENGTH = 200


def sanitize_detail(text: object, max_length: int = MAX_DETAIL_LENGTH) -> str:
    """Return a safe one-line version of ``text`` (no URLs, secrets or dumps)."""
    if text is None:
        return "Unexpected error."
    clean = str(text)
    clean = _SECRET_RE.sub(r"\1=<redacted>", clean)
    clean = _URL_RE.sub("<url>", clean)
    clean = _PRIVATE_KEY_RE.sub("<redacted>", clean)
    clean = " ".join(clean.split())  # collapse newlines/tabs into single spaces
    if not clean:
        return "Unexpected error."
    if len(clean) > max_length:
        clean = clean[: max_length - 1] + "…"
    return clean


def upstream_failure(
    service: str,
    exc: Exception | str,
    *,
    public: str,
    status_code: int = 502,
) -> HTTPException:
    """Log the real failure server-side; hand the client a clean message.

    ``public`` is the message the client sees — write it for a human and
    keep it free of implementation detail.
    """
    logger.error("%s failed: %s", service, sanitize_detail(exc, 500))
    return HTTPException(status_code=status_code, detail=sanitize_detail(public))
