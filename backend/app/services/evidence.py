"""Phase 3 — deterministic per-KPI source evidence.

Every extracted KPI should be explainable: *where* in the source document did
this number come from? This module answers that without asking the LLM again.

The extraction LLM still produces the 39 numeric KPIs exactly as before. This
pass is additive and deterministic: for each non-zero KPI it scans the
page-aware PDF text for the extracted value near a KPI keyword, and records the
page number, the quoted sentence and whether the value was found verbatim.

It is deliberately not report-specific: only the KPI registry and generic
number/keyword matching are used. When no defensible match exists the KPI is
listed as unmatched instead of inventing a citation.
"""

import re

from app.services.kpi_registry import KPIS

EVIDENCE_SCHEMA_VERSION = 1
METHOD = "deterministic_page_scan"

#: Generic search terms per KPI. These are registry-level synonyms, not
#: report-specific tuning: they describe the KPI, nothing about a company.
EVIDENCE_KEYWORDS = {
    "ghg_emissions_total": ["ghg", "greenhouse gas", "scope 1", "scope 2", "emissions", "co2", "tco2"],
    "energy_consumption_total": ["energy consumption", "total energy", "energy consumed", "mwh", "gj"],
    "renewable_energy_wind_produced": ["wind energy", "wind power", "wind", "renewable energy produced"],
    "renewable_energy_pct_produced": ["renewable energy produced", "renewable share", "renewable energy"],
    "renewable_energy_pct_consumed": ["renewable energy consumed", "renewable sources", "renewable share", "renewable energy"],
    "nox_sox_emissions": ["nox", "sox", "nitrogen oxides", "sulfur oxides", "sulphur oxides"],
    "renewable_investment_pct": ["renewable investment", "investments in renewable", "renewable energy projects", "renewable"],
    "water_consumption": ["water consumption", "water consumed", "water withdrawal", "water use"],
    "water_recycled": ["water recycled", "water reused", "recycled water", "water recycling"],
    "waste_produced": ["waste produced", "total waste", "waste generated", "waste"],
    "waste_recycled_pct": ["waste recycled", "waste recycling", "diverted", "recycled"],
    "land_used": ["land used", "land area", "land occupied", "hectares", "m2"],
    "carbon_footprint_reduction_pct": ["carbon footprint", "emissions reduction", "reduction", "reduced"],
    "sustainable_tech_investments": ["sustainable technology", "green technology", "clean technology", "sustainable"],
    "energy_reduction_pct": ["energy reduction", "energy consumption", "energy efficiency", "reduction"],
    "training_hours_total": ["training hours", "hours of training", "learning hours", "training"],
    "employee_satisfaction_rate": ["employee satisfaction", "satisfaction", "engagement survey", "esat"],
    "women_in_leadership_pct": ["women in leadership", "female representation", "women in management", "gender diversity", "women"],
    "community_outreach_programs": ["community outreach", "community programs", "community initiatives", "outreach"],
    "charitable_donations": ["charitable", "donations", "charity", "community investment"],
    "health_safety_incidents": ["health and safety", "safety incidents", "injuries", "lost time", "ltifr", "incidents"],
    "health_insurance_coverage_pct": ["health insurance", "medical coverage", "insurance coverage", "benefits"],
    "employee_turnover_rate": ["employee turnover", "turnover", "attrition"],
    "discrimination_complaints": ["discrimination", "complaints", "harassment"],
    "wellbeing_initiatives": ["well-being", "wellbeing", "mental health", "wellness"],
    "employee_development_investments": ["learning and development", "training investment", "development", "upskilling"],
    "diversity_initiatives": ["diversity", "inclusion", "d&i", "dei"],
    "independent_board_pct": ["independent board", "independent directors", "board independence", "independent"],
    "governance_training_sessions": ["governance training", "board training", "training sessions"],
    "board_industry_expertise_pct": ["industry expertise", "board expertise", "board experience", "expertise"],
    "ethical_violations": ["ethical violations", "ethics", "misconduct", "code of conduct", "violations"],
    "governance_policies_implemented": ["governance policies", "policies implemented", "policy", "guidelines"],
    "compliance_audited_pct": ["compliance audit", "audited", "audits", "compliance"],
    "risk_assessments": ["risk assessment", "risk assessments", "risk evaluation", "enterprise risk"],
    "data_breaches": ["data breach", "data breaches", "cyber", "unauthorized access", "privacy incident"],
    "business_continuity_pct": ["business continuity", "continuity plan", "disaster recovery", "resilience"],
    "stakeholder_engagement_initiatives": ["stakeholder engagement", "stakeholder", "engagement initiatives"],
    "whistleblower_policy_pct": ["whistleblower", "whistle-blowing", "speak up", "grievance"],
    "conflicts_of_interest_managed": ["conflict of interest", "conflicts of interest", "coi"],
}

_KPI_BY_KEY = {k["key"]: k for k in KPIS}
_WHITESPACE = re.compile(r"\s+")


def _number_patterns(value: float) -> list[str]:
    """Text spellings of one extracted number (e.g. 1234 → 1234 / 1,234)."""
    number = float(value)
    candidates: set[str] = set()
    if number.is_integer():
        integer = int(number)
        candidates.add(str(integer))
        candidates.add(f"{integer:,}")
        candidates.add(f"{integer}.0")
        candidates.add(f"{integer:,}.0")
    else:
        raw = format(number, ".10f").rstrip("0").rstrip(".")
        candidates.add(raw)
        candidates.add(f"{number:,.2f}".rstrip("0").rstrip("."))
    return sorted(candidates, key=len, reverse=True)


def _number_regex(value: float):
    patterns = _number_patterns(value)
    return re.compile(
        r"(?<![\d.,])(" + "|".join(re.escape(p) for p in patterns) + r")(?![\d.,])"
    )


def _keyword_regex(keywords: list[str]):
    return re.compile(
        "|".join(re.escape(word) for word in sorted(keywords, key=len, reverse=True)),
        re.IGNORECASE,
    )


def _quote(text: str, start: int, end: int, radius: int = 220) -> str:
    """A readable sentence around a match, capped at 420 characters."""
    left = max(0, start - radius)
    right = min(len(text), end + radius)

    before = text[left:start]
    cut = max(
        before.rfind(". "),
        before.rfind("! "),
        before.rfind("? "),
        before.rfind("\n"),
    )
    if cut != -1 and cut > len(before) - 180:
        left += cut + 1

    after = text[end:right]
    cuts = [i for i in (after.find(". "), after.find("! "), after.find("? "), after.find("\n")) if i != -1]
    if cuts:
        right = end + min(cuts) + 1

    quote = _WHITESPACE.sub(" ", text[left:right]).strip()
    if left > 0:
        quote = "…" + quote
    if right < len(text):
        quote = quote + "…"
    return quote[:420]


def _distance_to_keyword(position: int, keyword_positions: list[int]) -> int:
    if not keyword_positions:
        return 10**9
    return min(abs(position - other) for other in keyword_positions)


def _find_evidence(pages: list[dict], key: str, value: float) -> dict | None:
    meta = _KPI_BY_KEY[key]
    keywords = EVIDENCE_KEYWORDS.get(key) or [meta["label"]]
    keyword_re = _keyword_regex(keywords)
    value_re = _number_regex(value)

    exact_best: dict | None = None
    context_best: dict | None = None

    for page in pages:
        text = page.get("text") or ""
        if not text:
            continue
        keyword_positions = [m.start() for m in keyword_re.finditer(text)]
        if not keyword_positions:
            continue

        page_exact = None
        for match in value_re.finditer(text):
            distance = _distance_to_keyword(match.start(), keyword_positions)
            candidate = {
                "page": page["page"],
                "quote": _quote(text, match.start(), match.end()),
                "value_on_page": match.group(1),
                "keyword": _nearest_keyword(text, match.start(), keyword_re, keywords),
                "match": "exact",
                "confidence": 0.9 if distance <= 300 else 0.7,
                "_distance": distance,
            }
            if page_exact is None or candidate["_distance"] < page_exact["_distance"]:
                page_exact = candidate
        if page_exact is not None:
            if exact_best is None or page_exact["_distance"] < exact_best["_distance"]:
                exact_best = page_exact
            continue  # an exact value on this page beats a context-only quote

        if context_best is None:
            position = keyword_positions[0]
            context_best = {
                "page": page["page"],
                "quote": _quote(text, position, position + 1),
                "value_on_page": None,
                "keyword": _nearest_keyword(text, position, keyword_re, keywords),
                "match": "context",
                "confidence": 0.35,
                "_distance": 0,
            }

    chosen = exact_best or context_best
    if chosen is None:
        return None
    chosen.pop("_distance", None)
    return chosen


def _nearest_keyword(text: str, position: int, keyword_re, fallback: list[str]) -> str:
    best = None
    best_distance = 10**9
    for match in keyword_re.finditer(text):
        distance = abs(match.start() - position)
        if distance < best_distance:
            best = match.group(0)
            best_distance = distance
    return best or fallback[0]


def build_evidence(pages: list[dict], metrics: dict, source: str = "pdf") -> dict:
    """Build the stored evidence record for one report.

    Non-zero KPIs are scanned; a zero is the extraction default for "not
    stated", so it is not given a citation. KPIs with no defensible match are
    listed under ``unmatched`` rather than guessed at.
    """
    extracted = [key for key in _KPI_BY_KEY if float(metrics.get(key, 0) or 0) != 0]

    if source != "pdf" or not pages:
        reason = (
            "Structured form submission — no source document to quote."
            if source != "pdf"
            else "The PDF yielded no extractable text (scanned/image-only document)."
        )
        return {
            "schema_version": EVIDENCE_SCHEMA_VERSION,
            "captured": False,
            "method": METHOD,
            "source": source,
            "reason": reason,
            "kpis": {},
            "unmatched": extracted,
        }

    matches = {}
    for key in extracted:
        found = _find_evidence(pages, key, float(metrics.get(key, 0) or 0))
        if found:
            matches[key] = found

    return {
        "schema_version": EVIDENCE_SCHEMA_VERSION,
        "captured": True,
        "method": METHOD,
        "source": source,
        "pages": len(pages),
        "extracted_kpis": len(extracted),
        "kpis_with_evidence": len(matches),
        "kpis": matches,
        "unmatched": [key for key in extracted if key not in matches],
    }


def evidence_is_captured(evidence: dict | None) -> bool:
    return bool(isinstance(evidence, dict) and evidence.get("captured"))
