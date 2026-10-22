"""Public file access for pinned reports.

``GET /ipfs/{cid}`` redirects to the configured IPFS gateway, so the CID in
a report, an audit row or the public ledger is always one click away — and
the gateway lives in exactly one place (the backend configuration) instead of
being hardcoded in every frontend page.
"""

from fastapi import APIRouter
from fastapi.responses import RedirectResponse
from urllib.parse import quote

from app.config import settings

router = APIRouter(tags=["files"])


@router.get("/ipfs/{cid}")
async def get_ipfs_file(cid: str):
    """Redirect to the IPFS gateway for a pinned CID."""
    safe_cid = (cid or "").strip()
    if not safe_cid:
        return RedirectResponse(url="/", status_code=307)
    # URL-encode: a CID is alphanumeric, but encoding keeps a stray "/" from
    # breaking out of the gateway path.
    return RedirectResponse(
        url=f"{settings.pinata_gateway_url}/{quote(safe_cid, safe='')}",
        status_code=307,  # temporary: the gateway, not this app, serves the file
    )
