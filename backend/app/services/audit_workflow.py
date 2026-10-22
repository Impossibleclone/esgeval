"""Auditor workflow: corrections, rejection, and the verdict manifest.

The whitepaper's step 6 is *"auditor validates AI results"* — validation is not
the same as approval. An auditor may need to:

* reject a submission outright (bad document, wrong company, unusable data);
* correct a KPI the model mis-read, and have the score recomputed;
* see exactly what they are signing.

Every correction is recorded, and the complete verdict (values before/after,
score breakdown, extraction provenance, notes) is pinned to IPFS as a
*verdict manifest*. The auditor's EIP-191 signature covers the manifest CID,
so the on-chain signature commits to the reasoning behind the score, not just
the score itself.
"""

import datetime
import math

from app.config import settings
from app.services.ipfs import pin_json_payload
from app.services.kpi_registry import KPIS
from app.services.scoring import calculate_score

KPI_BY_KEY = {k["key"]: k for k in KPIS}

#: Increment when the manifest shape changes (old CIDs stay valid).
#: v2 adds the per-KPI page/quote evidence captured at ingestion.
MANIFEST_SCHEMA_VERSION = 2


class CorrectionError(ValueError):
    """A correction the API should answer with a clean 422."""


def _iso(value: datetime.datetime | None) -> str | None:
    if value is None:
        return None
    return value.replace(microsecond=0).isoformat() + ("" if value.tzinfo else "Z")


def validate_corrections(corrections: dict) -> dict[str, float]:
    """Validate a partial KPI update against the registry (no DB needed)."""
    if not corrections:
        raise CorrectionError("At least one KPI value must be corrected.")

    cleaned: dict[str, float] = {}
    for key, raw in corrections.items():
        meta = KPI_BY_KEY.get(key)
        if meta is None:
            raise CorrectionError(f"'{key}' is not a KPI in the registry.")
        try:
            value = float(raw)
        except (TypeError, ValueError) as exc:
            raise CorrectionError(f"'{key}' must be a number.") from exc
        if not math.isfinite(value) or value < 0:
            raise CorrectionError(f"'{key}' must be a non-negative number.")
        if meta["value_type"] == "pct" and value > 100:
            raise CorrectionError(f"'{key}' is a percentage and cannot exceed 100.")
        cleaned[key] = value
    return cleaned


def apply_corrections(report, corrections: dict, note: str, actor: str) -> dict:
    """Merge corrections into a report, record them and rescore.

    Mutates the report but does not commit — the API owns the transaction.
    The prepared manifest is invalidated because it no longer matches the
    values the auditor would sign.
    """
    cleaned = validate_corrections(corrections)
    before = dict(report.metrics or {})

    # Keep the first snapshot only: it is the AI's original output, which is
    # what a regulator wants to compare the human correction against.
    if report.original_metrics is None:
        report.original_metrics = before.copy()

    merged = {**before, **cleaned}
    log = list(report.corrections or [])
    stamped = _iso(datetime.datetime.utcnow())
    for key, value in cleaned.items():
        log.append(
            {
                "key": key,
                "from": before.get(key),
                "to": value,
                "note": note,
                "by": actor,
                "at": stamped,
            }
        )

    breakdown = calculate_score(merged, benchmark_xlsx=settings.benchmark_xlsx)
    report.metrics = merged
    report.corrections = log
    report.audit_note = note
    report.score_breakdown = breakdown
    report.provisional_score = breakdown["final_score"]
    report.reviewed_at = datetime.datetime.utcnow()
    report.verdict_cid = None  # the prepared manifest is now stale
    return breakdown


def build_verdict_manifest(report) -> dict:
    """The complete, public record of *why* a verdict says what it says.

    Deliberately built from stable fields only (no wall-clock "prepared at"),
    so re-preparing an unchanged report yields the same CID.
    """
    return {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "kind": "esg_verdict",
        "report": {
            "id": report.id,
            "company_id": report.company_id,
            "reporting_period": report.reporting_period,
            "source": report.source,
            "submitted_by": report.submitted_by,
            "submitted_at": _iso(report.timestamp),
        },
        "document": {"cid": report.cid},
        "extraction": {
            "mode": report.extraction_mode,
            "model": settings.groq_model,
        },
        "metrics": report.metrics or {},
        "original_metrics": report.original_metrics,
        "corrections": report.corrections or [],
        "audit_note": report.audit_note,
        # Additive in schema v2: the deterministic page/quote trail behind each
        # extracted KPI. Reports ingested before this existed carry an explicit
        # "not captured" marker rather than invented citations.
        "evidence": getattr(report, "evidence", None) or {
            "schema_version": 0,
            "captured": False,
            "reason": "Evidence capture was not enabled when this report was ingested.",
        },
        "score": report.provisional_score,
        "score_breakdown": report.score_breakdown,
    }


def pin_verdict_manifest(report) -> str:
    """Pin the manifest and return its CID (stable for unchanged content)."""
    manifest = build_verdict_manifest(report)
    filename = f"{report.company_id}_verdict_{report.id}.json"
    # No added timestamp: the CID must stay stable between prepare calls, and
    # the manifest already carries the submission time.
    return pin_json_payload(manifest, filename, with_timestamp=False)
