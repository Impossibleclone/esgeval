"""Phase 2 — period trends and peer/industry comparison.

Built only from **verified** reports. Two comparisons are deliberately kept
separate because they mean different things:

* **Peer cohort** — other companies whose latest verified record covers the
  same persisted ``reporting_period`` on this platform. It is a real,
  reproducible cohort, but only as broad as the platform's verified records.
* **Industry benchmark** — the deterministic percentile context already stored
  in each score breakdown (Refinitiv/LSEG workbook), not a claim about named
  competitors.

Reporting periods are free text supplied by submitters. Ordering uses a
best-effort parser (years, quarters, FY labels) and never invents a period.
"""

import datetime
import re
from statistics import mean

from app.services.kpi_registry import KPIS

KPI_BY_KEY = {k["key"]: k for k in KPIS}

_YEAR_RE = re.compile(r"(?<!\d)((?:19|20)\d{2})(?!\d)")
_FY_RE = re.compile(r"\bFY\s*'?(\d{2,4})\b", re.IGNORECASE)
_QUARTER_RE = re.compile(r"\bQ([1-4])\b", re.IGNORECASE)

BASE_LIMITATIONS = [
    "Only auditor-verified records are compared; submissions still in review are excluded.",
    "reporting_period is free text supplied by the submitter. Ordering is best-effort and shown as 'period unknown' when no year can be read.",
    "The peer cohort contains other companies with a verified record for the same reporting period on this platform — it is not the full market.",
    "Industry percentiles come from the deterministic Refinitiv/LSEG benchmark workbook already used for scoring, not from named competitors.",
    "Polygon Amoy is a testnet. These records prove the verification mechanism; they are not regulatory filings.",
    "A KPI is plotted only where its extracted value is non-zero. Zero is also the extraction default for 'not stated', so a period gap is not proof that the company reported zero.",
]


def parse_period(period: str | None, timestamp: datetime.datetime | None = None) -> tuple[int, int, bool]:
    """Best-effort (year, quarter, year_was_explicit) for a period label."""
    text = (period or "").strip()
    year = None
    match = _YEAR_RE.search(text)
    if match:
        year = int(match.group(1))
    else:
        match = _FY_RE.search(text)
        if match:
            raw = int(match.group(1))
            year = raw if raw >= 100 else (2000 + raw if raw < 70 else 1900 + raw)

    quarter = None
    match = _QUARTER_RE.search(text)
    if match:
        quarter = int(match.group(1))
    elif year is not None and _FY_RE.search(text):
        quarter = 4  # a full-year period sorts after its Q1–Q3

    explicit_year = year is not None
    if year is None and timestamp is not None:
        year = timestamp.year
        quarter = quarter or ((timestamp.month - 1) // 3 + 1)

    return (year or 0, quarter or 0, explicit_year)


def _sort_key(report) -> tuple:
    year, quarter, _ = parse_period(report.reporting_period, report.timestamp)
    timestamp = report.timestamp or datetime.datetime.min
    return (year, quarter, timestamp, report.id or 0)


def latest_per_period(reports: list) -> tuple[list, int]:
    """One record per reporting period (the newest), oldest period first."""
    grouped: dict[str, object] = {}
    for report in reports:
        label = (report.reporting_period or "").strip()
        key = label.upper() if label else f"__report_{report.id}"
        current = grouped.get(key)
        if current is None or _sort_key(report) >= _sort_key(current):
            grouped[key] = report
    ordered = sorted(grouped.values(), key=_sort_key)
    return ordered, len(reports) - len(ordered)


def _score_breakdown(report) -> dict:
    return report.score_breakdown or {}


def _record(report) -> dict:
    breakdown = _score_breakdown(report)
    period = (report.reporting_period or "").strip() or None
    _, _, known = parse_period(period, report.timestamp)
    metrics = report.metrics or {}
    evidence = report.evidence or {}
    return {
        "id": report.id,
        "reporting_period": period,
        "period_known": known,
        "timestamp": report.timestamp.isoformat() if report.timestamp else None,
        "verified_at": report.reviewed_at.isoformat() if report.reviewed_at else None,
        "score": report.provisional_score,
        "implied_final": breakdown.get("implied_final"),
        "industry_index": breakdown.get("industry_index"),
        "pillar_scores": breakdown.get("pillar_scores") or {},
        "source": report.source,
        "auditor_address": report.auditor_address,
        "tx_hash": report.tx_hash,
        "verdict_cid": report.verdict_cid,
        "onchain": bool(report.tx_hash),
        "benchmark_used": bool(breakdown.get("benchmark_used")),
        "kpi_count": sum(1 for value in metrics.values() if float(value or 0) != 0),
        "evidence_captured": bool(evidence.get("captured")),
    }


def _trends(records: list) -> list:
    """Per-KPI values across periods, in registry order."""
    trends = []
    for meta in KPIS:
        key = meta["key"]
        points = []
        for record in records:
            value = float((record.metrics or {}).get(key, 0) or 0)
            if value == 0:
                continue  # zero is the "not stated" default, not a data point
            breakdown = _score_breakdown(record).get("kpis") or {}
            points.append(
                {
                    "report_id": record.id,
                    "reporting_period": (record.reporting_period or "").strip() or None,
                    "value": value,
                    "implied_score": (breakdown.get(key) or {}).get("implied_score"),
                }
            )
        if not points:
            continue

        first, last = points[0], points[-1]
        change = last["value"] - first["value"]
        epsilon = 1e-9
        if abs(change) <= epsilon:
            direction = "flat"
        elif (change < 0) == bool(meta["lower_is_better"]):
            direction = "improved"
        else:
            direction = "declined"
        trends.append(
            {
                "key": key,
                "label": meta["label"],
                "unit": meta["unit"],
                "pillar": meta["pillar"],
                "lower_is_better": bool(meta["lower_is_better"]),
                "points": points,
                "first_value": first["value"],
                "latest_value": last["value"],
                "change": change,
                "change_pct": round((change / first["value"]) * 100, 2) if first["value"] else None,
                "direction": direction if len(points) > 1 else "baseline",
            }
        )
    return trends


def _peer_comparison(company_id: str, latest, all_reports: list) -> dict:
    period = (latest.reporting_period or "").strip()
    if not period:
        return {
            "available": False,
            "reason": "The latest verified report has no reporting period, so a like-for-like peer cohort cannot be formed.",
        }

    key = period.upper()
    latest_by_company: dict[str, object] = {}
    for report in all_reports:
        if (report.company_id or "").strip().lower() == company_id.strip().lower():
            continue
        if (report.reporting_period or "").strip().upper() != key:
            continue
        current = latest_by_company.get(report.company_id.lower())
        if current is None or _sort_key(report) >= _sort_key(current):
            latest_by_company[report.company_id.lower()] = report

    peers = sorted(
        latest_by_company.values(),
        key=lambda r: (r.provisional_score or 0, _sort_key(r)),
        reverse=True,
    )
    if not peers:
        return {
            "available": False,
            "cohort_period": period,
            "reason": "No other company has a verified record for this reporting period yet.",
        }

    own_score = latest.provisional_score or 0
    rank = 1 + sum(1 for peer in peers if (peer.provisional_score or 0) > own_score)
    cohort_size = len(peers) + 1
    below = sum(1 for peer in peers if (peer.provisional_score or 0) < own_score)
    return {
        "available": True,
        "cohort_period": period,
        "cohort_size": cohort_size,
        "rank": rank,
        "percentile": round((1 + below) / cohort_size * 100),
        "peers_total": len(peers),
        "peers": [
            {
                "company_id": peer.company_id,
                "score": peer.provisional_score,
                "reporting_period": peer.reporting_period,
                "tx_hash": peer.tx_hash,
                "verdict_cid": peer.verdict_cid,
            }
            for peer in peers[:20]
        ],
    }


def _industry_context(latest) -> dict:
    breakdown = _score_breakdown(latest)
    kpis = breakdown.get("kpis") or {}
    by_pillar: dict[str, list[float]] = {}
    benchmark_records = None
    for entry in kpis.values():
        pillar = entry.get("pillar")
        percentile = entry.get("pillar_percentile")
        if pillar and percentile is not None:
            by_pillar.setdefault(pillar, []).append(float(percentile))
        bench = entry.get("benchmark")
        if benchmark_records is None and bench:
            benchmark_records = bench.get("n")

    return {
        "benchmark_used": bool(breakdown.get("benchmark_used")),
        "industry_index": breakdown.get("industry_index"),
        "pillar_percentiles": {
            pillar: round(mean(values)) for pillar, values in by_pillar.items() if values
        },
        "benchmark_records": benchmark_records,
        "blend": breakdown.get("blend"),
    }


def build_comparison(company_id: str, queried_as: str, reports: list, all_reports: list | None = None) -> dict:
    """Assemble the comparison payload for one canonical company id."""
    all_reports = all_reports if all_reports is not None else reports
    periods, duplicates_excluded = latest_per_period(reports)
    records = [_record(report) for report in periods]
    latest = periods[-1] if periods else None

    summary = {
        "periods_tracked": len(records),
        "latest_period": ((latest.reporting_period or "").strip() or None) if latest else None,
        "latest_score": latest.provisional_score if latest else None,
        "first_score": records[0]["score"] if records else None,
        "score_change": (
            (records[-1]["score"] or 0) - (records[0]["score"] or 0)
            if len(records) > 1
            else None
        ),
        "duplicates_excluded": duplicates_excluded,
    }
    if summary["score_change"] is None:
        summary["direction"] = "baseline"
    elif summary["score_change"] > 0:
        summary["direction"] = "improved"
    elif summary["score_change"] < 0:
        summary["direction"] = "declined"
    else:
        summary["direction"] = "flat"

    limitations = list(BASE_LIMITATIONS)
    if len(records) < 2:
        limitations.append(
            "Only one verified reporting period is on record; a period-over-period trend needs at least two."
        )
    if any(not record["period_known"] for record in records):
        if any(not record["reporting_period"] for record in records):
            limitations.append(
                "At least one record has no reporting period; its position in the timeline is approximated from its submission date."
            )
        else:
            limitations.append(
                "At least one record has no readable year in its reporting period, so its position in the timeline is approximate."
            )
    if latest and not (latest.evidence or {}).get("captured"):
        if latest.source == "form":
            limitations.append(
                "The latest record is a structured form submission; it has no source PDF to quote."
            )
        elif latest.evidence:
            limitations.append(
                "The latest record has no per-KPI evidence: "
                + (
                    latest.evidence.get("reason")
                    or "the source PDF yielded no usable text."
                )
            )
        else:
            limitations.append(
                "The latest record predates per-KPI page/quote evidence capture; its evidence is marked as not captured rather than reconstructed."
            )

    return {
        "company_id": company_id,
        "queried_as": queried_as,
        "summary": summary,
        "periods": records,
        "kpi_trends": _trends(periods),
        "peer": _peer_comparison(company_id, latest, all_reports) if latest else {
            "available": False,
            "reason": "No verified records for this company.",
        },
        "industry": _industry_context(latest) if latest else {},
        "limitations": limitations,
    }


def company_index(reports: list) -> list:
    """One row per verified company for the comparison picker."""
    grouped: dict[str, list] = {}
    for report in reports:
        grouped.setdefault((report.company_id or "").strip().lower(), []).append(report)

    rows = []
    for entries in grouped.values():
        periods, _ = latest_per_period(entries)
        latest = periods[-1]
        rows.append(
            {
                "company_id": latest.company_id,
                "verified_reports": len(entries),
                "periods": len(periods),
                "latest_reporting_period": (latest.reporting_period or "").strip() or None,
                "latest_score": latest.provisional_score,
                "latest_verified_at": latest.reviewed_at.isoformat() if latest.reviewed_at else None,
            }
        )
    return sorted(rows, key=lambda row: (row["latest_score"] or 0, row["company_id"]), reverse=True)
