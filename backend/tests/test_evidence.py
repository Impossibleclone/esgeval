"""Deterministic per-KPI evidence: page, quote and honest gaps.

The evidence pass is additive — it must never change a metric or invent a
citation. These tests lock in the matching rules and the explicit
"not captured"/"unmatched" states used by the UI and the receipt.
"""

from app.services.evidence import build_evidence, evidence_is_captured
from app.services.extraction import extract_pdf_pages, extract_pdf_text


def _pages(*texts):
    return [{"page": number, "text": text, "start": 0, "end": len(text)} for number, text in enumerate(texts, 1)]


def test_exact_value_near_keyword_is_cited_with_its_page():
    pages = _pages(
        "Company overview and board list.",
        "Our total GHG emissions were 1,234 tCO2e for FY2024.",
    )
    evidence = build_evidence(pages, {"ghg_emissions_total": 1234.0})

    assert evidence["captured"] is True
    match = evidence["kpis"]["ghg_emissions_total"]
    assert match["page"] == 2
    assert match["match"] == "exact"
    assert match["value_on_page"] == "1,234"
    assert "1,234" in match["quote"]
    assert "GHG" in match["quote"]
    assert match["confidence"] >= 0.7


def test_missing_value_falls_back_to_a_context_quote_not_a_fake_number():
    pages = _pages("Greenhouse gas emissions are discussed in the sustainability chapter.")
    evidence = build_evidence(pages, {"ghg_emissions_total": 999.0})

    match = evidence["kpis"]["ghg_emissions_total"]
    assert match["match"] == "context"
    assert match["value_on_page"] is None
    assert match["confidence"] < 0.5


def test_no_keyword_means_unmatched_rather_than_a_guess():
    pages = _pages("This page is a photograph of the board.")
    evidence = build_evidence(pages, {"ghg_emissions_total": 12.0})

    assert evidence["kpis"] == {}
    assert evidence["unmatched"] == ["ghg_emissions_total"]


def test_zero_values_are_not_given_evidence():
    pages = _pages("GHG emissions were 0 tCO2e.")
    evidence = build_evidence(pages, {"ghg_emissions_total": 0.0})

    assert evidence["kpis"] == {}
    assert evidence["unmatched"] == []


def test_number_boundaries_reject_year_substrings():
    # 20 must not be matched inside "2024"; the label is present, so the
    # result is a context quote rather than a false exact citation.
    pages = _pages("In 2024 the renewable share was 21%.")
    evidence = build_evidence(pages, {"renewable_energy_pct_consumed": 20.0})

    match = evidence["kpis"]["renewable_energy_pct_consumed"]
    assert match["match"] == "context"
    assert match["value_on_page"] is None


def test_form_submissions_are_explicitly_not_captured():
    evidence = build_evidence([], {"training_hours_total": 500.0}, source="form")

    assert evidence_is_captured(evidence) is False
    assert "form" in evidence["reason"].lower()
    assert evidence["unmatched"] == ["training_hours_total"]


def test_scanned_pdf_without_text_is_honest_about_it():
    evidence = build_evidence([], {"training_hours_total": 500.0}, source="pdf")

    assert evidence["captured"] is False
    assert "no extractable text" in evidence["reason"].lower()


def test_pdf_extraction_preserves_page_boundaries_without_changing_the_flat_text():
    import pymupdf as fitz

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Page one emissions")
    page = doc.new_page()
    page.insert_text((72, 72), "Page two training")
    pdf = doc.tobytes()
    doc.close()

    pages = extract_pdf_pages(pdf)

    assert [p["page"] for p in pages] == [1, 2]
    assert "Page one" in pages[0]["text"] and "Page two" in pages[1]["text"]
    assert pages[0]["start"] == 0
    assert pages[1]["start"] == len(pages[0]["text"])
    assert extract_pdf_text(pdf) == "".join(p["text"] for p in pages)
