"""Public file access for pinned reports.

``GET /ipfs/{cid}`` redirects to the configured IPFS gateway, so the CID in
a report, an audit row or the public ledger is always one click away — and
the gateway lives in exactly one place (the backend configuration) instead of
being hardcoded in every frontend page.

The two extra endpoints make the *durability* of a pin visible and fixable:
a pin can be dropped (deleted in the provider's dashboard, or expired by a
policy) while the verdict pointing at it stays on-chain. Because a CID is the
hash of the content, re-pinning the same bytes returns the same CID — so the
on-chain pointer survives.
"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from urllib.parse import quote

from app.api.deps import require_roles
from app.config import settings
from app.services.ipfs import pin_status, repin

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


@router.get("/ipfs/{cid}/status")
async def ipfs_status(cid: str):
    """Is the document behind this CID still retrievable?"""
    return pin_status((cid or "").strip())


@router.post("/ipfs/{cid}/repin")
async def ipfs_repin(cid: str, _: dict = Depends(require_roles("admin"))):
    """Re-pin a document so the account manages it again (admin only).

    The content is fetched from the gateway and pinned again; the CID is
    unchanged (it is the hash of the content), so any verdict already on
    chain keeps pointing at the right bytes.
    """
    safe_cid = (cid or "").strip()
    if not safe_cid:
        raise HTTPException(status_code=400, detail="A CID is required.")
    try:
        result = repin(safe_cid)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not result.get("restored"):
        raise HTTPException(
            status_code=409,
            detail=result.get("reason")
            or "The document could not be re-pinned. Re-upload the report to pin it again.",
        )
    return {
        "message": f"Re-pinned {safe_cid} — the CID is unchanged, so on-chain records stay valid.",
        **result,
    }
