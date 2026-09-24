"""Phase 2 — report text extraction and Groq-powered KPI extraction."""

import pymupdf as fitz
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

from app.config import settings
from app.schemas import ESGMetrics
from app.services.kpi_registry import KPIS


def extract_pdf_text(file_bytes: bytes) -> str:
    """Return the raw text of a PDF document (pure text; scans extract nothing)."""
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    try:
        return "".join(page.get_text() for page in doc)
    finally:
        doc.close()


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
    result = chain.invoke({"text": text})
    return result.model_dump()