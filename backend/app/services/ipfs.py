"""Phase 1 — pinning report PDFs to IPFS via Pinata."""

import datetime
import json

import requests
from fastapi import HTTPException

from app.config import settings
from app.services.safe_errors import upstream_failure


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


def pin_json_payload(payload: dict, filename: str, with_timestamp: bool = True) -> str:
    """Serialize a structured payload to JSON, pin it to IPFS and return its CID.

    Used by the form/API submission paths so structured inputs get the same
    proof-of-existence on IPFS as uploaded PDFs.
    """
    if with_timestamp and "submitted_at" not in payload:
        payload = {**payload, "submitted_at": datetime.datetime.utcnow().isoformat() + "Z"}
    data = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
    return pin_to_pinata(data, filename)