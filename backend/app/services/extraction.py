"""Phase 2 — report text extraction and Groq-powered KPI extraction."""

import pymupdf as fitz
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

from app.config import settings
from app.schemas import ESGMetrics


def extract_pdf_text(file_bytes: bytes) -> str:
    """Return the raw text of a PDF document (pure text; scans extract nothing)."""
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    try:
        return "".join(page.get_text() for page in doc)
    finally:
        doc.close()


def extract_esg_metrics(text: str) -> dict:
    """Ask the Groq-hosted LLM for structured ESG KPIs.

    Falls back to fixed demo metrics when GROQ_API_KEY is unset so the rest of
    the pipeline stays testable locally.
    """
    if not settings.groq_configured:
        print("Warning: Groq API key not set. Returning dummy metrics.")
        return {
            "carbon_emissions": 15000.0,
            "energy_consumption": 45000.0,
            "water_usage": 12000.0,
            "board_diversity_percentage": 25.0,
        }

    llm = ChatGroq(model=settings.groq_model, api_key=settings.groq_api_key, temperature=0)
    structured_llm = llm.with_structured_output(ESGMetrics)

    prompt = ChatPromptTemplate.from_messages([
        ("system", (
            "You are an expert ESG analyst. Extract the requested ESG metrics "
            "from the provided report text. If a metric is not explicitly found, "
            "provide a best estimate based on the context, but always return "
            "valid numbers. Return 0 if completely unknown."
        )),
        ("human", "Report Text:\n{text}"),
    ])

    chain = prompt | structured_llm
    result = chain.invoke({"text": text})
    return result.model_dump()