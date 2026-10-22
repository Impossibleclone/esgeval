"""Phase 2 — report text extraction and Groq-powered KPI extraction."""

import json
import re

import pymupdf as fitz
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

from app.config import settings
from app.schemas import ESGMetrics
from app.services.kpi_registry import KPIS

# Matches the failed_generation payload Groq returns when strict tool-output
# validation rejects a response (single-quoted JSON string inside the error dict).
_FAILED_GENERATION_RE = re.compile(r"""['"]failed_generation['"]\s*:\s*'(.*?)'""", re.DOTALL)


def extract_pdf_pages(file_bytes: bytes) -> list[dict]:
    """Return the text of a PDF, one entry per page (1-based page numbers).

    Keeping page boundaries is what makes per-KPI source evidence possible:
    the extracted KPI can be tied back to a page and a quoted sentence. The
    character offsets are relative to the concatenated document text, so the
    existing extraction pipeline (which only sees that flat string) is
    unchanged.
    """
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    try:
        pages = []
        offset = 0
        for number, page in enumerate(doc, start=1):
            text = page.get_text()
            pages.append(
                {
                    "page": number,
                    "text": text,
                    "start": offset,
                    "end": offset + len(text),
                }
            )
            offset += len(text)
        return pages
    finally:
        doc.close()


def extract_pdf_text(file_bytes: bytes) -> str:
    """Return the raw text of a PDF document (pure text; scans extract nothing).

    The concatenation is deliberately unchanged (no page separators) so the
    extraction schemas, RAG chunking and scoring see exactly what they saw
    before page-aware evidence was introduced.
    """
    return "".join(page["text"] for page in extract_pdf_pages(file_bytes))


def _pillar_grouping() -> str:
    """Short human summary of which KPIs belong to which pillar."""
    from app.services.kpi_registry import PILLAR_LABELS, kpis_by_pillar

    lines = []
    for pillar in ("E", "S", "G"):
        labels = ", ".join(k["label"] for k in kpis_by_pillar(pillar))
        lines.append(f"{PILLAR_LABELS[pillar]} ({pillar}): {labels}")
    return "\n".join(lines)


def _salvage_partial_metrics(error_text: str) -> dict | None:
    """Recover a partially-valid structured response from a tool-call failure.

    Groq's strict-tool validation occasionally rejects output for a single
    missing key while still returning the full ``failed_generation`` payload as
    a JSON string in the error. Parse it and zero-fill the registry so the
    caller's merge keeps whatever the model did extract instead of throwing
    away the whole pass. Returns None when there is nothing salvageable.
    """
    match = _FAILED_GENERATION_RE.search(error_text)
    if not match:
        return None
    try:
        payload = json.loads(match.group(1))
        args = payload.get("arguments") or payload
        return {k["key"]: float(args.get(k["key"], 0.0) or 0.0) for k in KPIS}
    except (ValueError, TypeError, AttributeError):
        return None


def extract_esg_metrics(text: str) -> dict:
    """Ask the Groq-hosted LLM for structured ESG KPIs.

    The model is constrained (structured output) to exactly the KPIs in the
    registry. Values that the report does not state must still be filled: use
    context for a best estimate, otherwise 0.0. Falls back to all-zero metrics
    when GROQ_API_KEY is unset so the pipeline stays testable locally.
    """
    if not settings.groq_configured:
        print("Warning: Groq API key not set. Returning dummy (all-zero) metrics.")
        return {k["key"]: 0.0 for k in KPIS}

    llm = ChatGroq(model=settings.groq_model, api_key=settings.groq_api_key, temperature=0)
    structured_llm = llm.with_structured_output(ESGMetrics)

    prompt = ChatPromptTemplate.from_messages([
        ("system", (
            "You are an expert ESG analyst. Extract every KPI listed below from "
            "the provided report text. If a value is not explicitly stated, give a "
            "conservative, defensible best estimate from context. If it is completely "
            "unknown, use 0.0. Percentages must be between 0 and 100.\n\n"
            "KPIs to extract:\n" + _pillar_grouping()
        )),
        ("human", "Report Text:\n{text}"),
    ])

    chain = prompt | structured_llm
    try:
        result = chain.invoke({"text": text})
        return result.model_dump()
    except Exception as exc:  # strict tool-output validation failure etc.
        partial = _salvage_partial_metrics(str(exc))
        if partial is None:
            raise
        print("Warning: LLM output failed schema validation; salvaging partial metrics.")
        return partial