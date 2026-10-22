"""Phase 1 — pinning report PDFs to IPFS via Pinata.

Beyond pinning, this module knows how to *check* a pin and *restore* it:

    pin_to_pinata(bytes, name)  → pin, return the CID
    pin_status(cid)              → is the document still retrievable?
    repin(cid)                   → fetch it back and re-pin it (same CID)

The restore path matters because a pin can be dropped (deleted in the
provider's dashboard, or an account policy can expire it) while the verdict
that points at it stays on-chain. Since a CID *is* the hash of the content,
re-pinning the same bytes returns the same CID — so the on-chain pointer
stays valid and the document is managed by the account again.
"""

import datetime
import json

import requests
from fastapi import HTTPException

from app.config import settings
from app.services.safe_errors import upstream_failure

#: How long to wait for the gateway when checking a pin.
GATEWAY_TIMEOUT = 30

#: Pinata's gateway rejects some bare HTTP clients (403) while serving the same
#: CID to a browser. A normal browser UA keeps manifest/verification reads
#: working without a provider-specific SDK.
GATEWAY_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; ESG-Eval/1.0)"}


def pin_to_pinata(file_bytes: bytes, filename: str) -> str:
    """Pin a file to IPFS and return its CID. Degrades to a dummy CID when
    the Pinata keys are not configured."""
    if not settings.pinata_configured:
        print("Warning: Pinata keys not set. Returning dummy CID.")
        return "QmDummyCID1234567890"

    url = "https://api.pinata.cloud/pinning/pinFileToIPFS"
    headers = {
        "pinata_api_key": settings.pinata_api_key,
        "pinata_secret_api_key": settings.pinata_secret_api_key,
    }
    # `isPublic` decides whether the CID is offered on the *public* IPFS
    # network (fetchable from any gateway) or stays on Pinata's private
    # network (only Pinata's own gateway can serve it). Public is what makes
    # "anyone can independently fetch the document behind this CID" true.
    data = {"isPublic": "true" if settings.pinata_public_pin else "false"}
    response = requests.post(
        url, files={"file": (filename, file_bytes)}, data=data, headers=headers
    )
    if response.status_code == 200:
        return response.json()["IpfsHash"]
    # The upstream body is logged, never returned — it can carry provider
    # internals and request identifiers we do not want echoed to the client.
    raise upstream_failure(
        "Pinata pin",
        f"HTTP {response.status_code}: {response.text[:400]}",
        public=(
            f"Could not pin the report to IPFS (Pinata returned HTTP "
            f"{response.status_code}). Check the Pinata API keys and try again."
        ),
        status_code=502,
    )


# ---------------------------------------------------------------------------
# Checking and restoring a pin
# ---------------------------------------------------------------------------

def _gateway_url(cid: str) -> str:
    return f"{settings.pinata_gateway_url}/{cid}"


def fetch_from_gateway(cid: str) -> bytes | None:
    """Fetch the content behind a CID from the gateway (None if unavailable)."""
    try:
        response = requests.get(_gateway_url(cid), timeout=GATEWAY_TIMEOUT, headers=GATEWAY_HEADERS)
    except requests.RequestException:
        return None
    if response.status_code != 200 or not response.content:
        return None
    return response.content


def fetch_json_from_gateway(cid: str) -> dict | None:
    """Fetch and parse a JSON payload (a verdict manifest) from IPFS."""
    content = fetch_from_gateway(cid)
    if content is None:
        return None
    try:
        payload = json.loads(content)
    except (ValueError, UnicodeDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def pin_status(cid: str) -> dict:
    """Is the document behind this CID still retrievable?

    ``resolvable`` is the important one: it answers "can a third party fetch
    the document the chain points at?". ``size`` comes back with it.
    """
    if not cid:
        return {"cid": cid, "resolvable": False, "size": None, "gateway_url": None}
    try:
        response = requests.head(
            _gateway_url(cid),
            timeout=GATEWAY_TIMEOUT,
            allow_redirects=True,
            headers=GATEWAY_HEADERS,
        )
        size = response.headers.get("Content-Length")
        return {
            "cid": cid,
            "resolvable": response.status_code == 200,
            "size": int(size) if size and size.isdigit() else None,
            "gateway_url": _gateway_url(cid),
        }
    except requests.RequestException:
        return {
            "cid": cid,
            "resolvable": False,
            "size": None,
            "gateway_url": _gateway_url(cid),
        }


def repin(cid: str) -> dict:
    """Re-pin the content behind a CID so the account manages it again.

    The content is fetched from the gateway and pinned again. Because a CID
    is the hash of the bytes, the returned CID must be identical — which is
    exactly the property that lets an on-chain pointer survive a dropped pin.
    """
    if not cid:
        raise ValueError("A CID is required.")
    content = fetch_from_gateway(cid)
    if content is None:
        return {"cid": cid, "restored": False, "reason": "The content is no longer retrievable from the gateway."}

    new_cid = pin_to_pinata(content, f"{cid}.report")
    if new_cid != cid:
        return {
            "cid": cid,
            "restored": False,
            "reason": f"Re-pinning produced a different CID ({new_cid}) — the content changed.",
        }
    return {"cid": cid, "restored": True, "size": len(content)}


def ensure_pinned(cid: str) -> dict:
    """Make sure a CID is still resolvable; restore it if it is not.

    Called before a verdict is committed on-chain, so the pointer the chain
    stores always refers to a document somebody can actually fetch.
    """
    status = pin_status(cid)
    if status["resolvable"]:
        return {**status, "restored": False}
    restored = repin(cid)
    if restored.get("restored"):
        return {**pin_status(cid), "restored": True}
    return {**status, "restored": False, "reason": restored.get("reason")}


def pin_json_payload(payload: dict, filename: str, with_timestamp: bool = True) -> str:
    """Serialize a structured payload to JSON, pin it to IPFS and return its CID.

    Used by the form/API submission paths so structured inputs get the same
    proof-of-existence on IPFS as uploaded PDFs.
    """
    if with_timestamp and "submitted_at" not in payload:
        payload = {**payload, "submitted_at": datetime.datetime.utcnow().isoformat() + "Z"}
    data = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
    return pin_to_pinata(data, filename)