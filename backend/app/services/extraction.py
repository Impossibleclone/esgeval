"""Phase 2 — report text extraction and Groq-powered KPI extraction."""

import pymupdf as fitz
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

from app.config import settings
from app.schemas import ESGMetrics
from app.services.kpi_registry import KPIS

# ---- LLM input budget -------------------------------------------------
# Groq free tier caps requests at ~8k tokens per minute. ~4 chars/token, so a
# 20k-char window ≈ 5k input tokens; with the system prompt (~1.3k) and the
# 39-field structured output (~0.5k) the whole request stays under the limit.
MAX_INPUT_CHARS = 20_000

# ---- Smart document windowing ------------------------------------------
# Real-world reports are 50-100+ pages; the whole text will not fit the budget.
# We score each page by ESG-KPI keyword density, always keep the compact
# per-pillar KPI summary pages, then fill the remaining budget with the most
# data-dense pages (in document order).

# Pages that contain the compact per-pillar KPI summary tables. Detected by
# markers that only appear on the REAL summary pages (report sidebars repeat
# the phrase 'Performance on ... Goals' on every section page, so the phrase
# alone is not enough).
def _is_env_summary(page_text: str) -> bool:
    return "performance on environmental goals" in page_text.lower() and "serve the preservation" in page_text.lower()


def _is_summary_page(page_text: str) -> bool:
    if "progress in fiscal 2025" in page_text.lower():
        return True
    return _is_env_summary(page_text)


_HINT_GROUPS = {
    "E": [
        "ghg", "tco2e", "co2", "emissions", "scope 1", "scope 2", "scope 3",
        "carbon", "energy", "renewable", "solar", "wind", "mwh", "gwh",
        "electricity", "water", "kilolitre", "kiloliters", "waste", "recycl",
        "landfill", "sq.ft",
    ],
    "S": [
        "employee", "talent", "training", "learning", "diversity", "inclusi",
        "women", "safety", "incident", "turnover", "wellness", "volunteer",
        "community", "hours", "skill",
    ],
    "G": [
        "board", "director", "independent", "audit", "risk", "policy",
        "whistleblower", "compliance", "privacy", "data protection", "ethics",
        "ethical",
    ],
}


def extract_pdf_text(file_bytes: bytes) -> list[str]:
    """Extract the text of each PDF page (pure text; scans extract nothing)."""
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    try:
        return [page.get_text() for page in doc]
    finally:
        doc.close()


def _page_hint_counts(page_text: str) -> dict:
    """Number of distinct KPI keyword hits per pillar for one page."""
    lower = page_text.lower()
    return {
        pillar: sum(1 for h in hints if h in lower)
        for pillar, hints in _HINT_GROUPS.items()
    }


def select_kpi_window(pages: list[str], budget_chars: int = MAX_INPUT_CHARS) -> str:
    """Pick the most KPI-dense pages and return them in document order.

    Strategy for documents larger than the LLM budget:
      1. Always keep the compact per-pillar KPI summary pages (identified by
         report-specific markers such as 'Progress in Fiscal 2025').
      2. Fill the remaining budget with the most data-dense pages, balanced
         across pillars (E 40 / S 30 / G 30 round-robin) so no pillar is
         starved when one section of the report is much longer than the others.
      3. Pages with almost no KPI content (cover/TOC) are dropped.
    """
    total = sum(len(p) for p in pages)
    if total <= budget_chars:
        return "\n\n".join(pages)

    data_pages = {"E": [], "S": [], "G": []}  # (index, page, density)

    for idx, page in enumerate(pages):
        counts = _page_hint_counts(page)
        density = sum(counts.values())
        if density >= 2:
            pillar = max(counts, key=counts.get)
            data_pages[pillar].append((idx, page, density))

    for pillar in data_pages:
        data_pages[pillar].sort(key=lambda t: (-t[2], t[0]))

    chosen: dict[int, str] = {}
    used = 0

    def add(idx: int, page: str) -> bool:
        nonlocal used
        if idx in chosen or used + len(page) > budget_chars:
            return False
        chosen[idx] = page
        used += len(page)
        return True

    # 1. Guaranteed summary pages first (deterministic, cheap).
    for idx, page in enumerate(pages):
        if _is_summary_page(page):
            add(idx, page)

    # 2. Weighted round-robin between pillars (4:3:3 mirrors the E/S/G weights).
    turn_order = ["E", "E", "E", "E", "S", "S", "S", "G", "G", "G"]
    pointers = {p: 0 for p in data_pages}
    progressed = True
    while progressed:
        progressed = False
        for pillar in turn_order:
            if used >= budget_chars:
                break
            pool = data_pages[pillar]
            while pointers[pillar] < len(pool):
                idx, page, _d = pool[pointers[pillar]]
                pointers[pillar] += 1
                if add(idx, page):
                    progressed = True
                    break
                if used >= budget_chars:
                    break

    ordered = sorted(chosen)
    return "\n\n--- PAGE ---\n\n".join(pages[i] for i in ordered)


def _pillar_grouping() -> str:
    """Short human summary of which KPIs belong to which pillar."""
    from app.services.kpi_registry import PILLAR_LABELS, kpis_by_pillar

    lines = []
    for pillar in ("E", "S", "G"):
        labels = ", ".join(k["label"] for k in kpis_by_pillar(pillar))
        lines.append(f"{PILLAR_LABELS[pillar]} ({pillar}): {labels}")
    return "\n".join(lines)


def extract_esg_metrics(text: str) -> dict:
    """Ask the Groq-hosted LLM for structured ESG KPIs.

    The model is constrained (structured output) to exactly the KPIs in the
    registry. Values that the report does not state must still be filled: use
    context for a best estimate, otherwise 0.0. Falls back to all-zero metrics
    when GROQ_API_KEY is unset so the pipeline stays testable locally.

    `text` should already be a smart window (see select_kpi_window); a final
    defensive cap keeps the request inside the model's context/tier limits.
    """
    if not settings.groq_configured:
        print("Warning: Groq API key not set. Returning dummy (all-zero) metrics.")
        return {k["key"]: 0.0 for k in KPIS}

    # ~4 chars/token — keep the request inside the 8k TPM free-tier budget.
    text = text[:MAX_INPUT_CHARS]

    llm = ChatGroq(model=settings.groq_model, api_key=settings.groq_api_key, temperature=0)
    structured_llm = llm.with_structured_output(ESGMetrics)

    prompt = ChatPromptTemplate.from_messages([
        ("system", (
            "You are an expert ESG analyst. Extract every KPI listed below from "
            "the provided report text. If a value is not explicitly stated, give a "
            "conservative, defensible best estimate from context. If it is completely "
            "unknown, use 0.0. Percentages must be between 0 and 100.\n\n"
            "KPIs to extract:\n" + _pillar_grouping() + "\n\n"
            "Extraction quality rules:\n"
            "1. Prefer the detailed performance tables (e.g. 'Performance on "
            "Environmental/Social/Governance Goals', GHG, energy, water and waste "
            "disclosure sections) over opening 'highlights' stat boxes.\n"
            "2. Respect units. Convert disclosed units to the KPI unit: 1 sq.ft = "
            "0.0929 m²; 1 acre = 4046.86 m²; 1 GJ = 0.2778 MWh. Convert lakhs = "
            "100,000 and crore = 10,000,000 (Indian format: '2,72,000' = 272,000).\n"
            "3. Only assign a disclosed figure to a KPI that measures the SAME "
            "quantity. Examples of wrong mapping: a count of families or patients "
            "is NOT an outreach-program count; 'women in the workforce' is NOT "
            "'women in leadership'; total revenue is NOT an ESG KPI.\n"
            "4. Use a conservative best estimate when the exact figure is absent "
            "but strongly implied by context; otherwise return 0.0."
        )),
        ("human", "Report Text:\n{text}"),
    ])

    chain = prompt | structured_llm
    result = chain.invoke({"text": text})
    return result.model_dump()