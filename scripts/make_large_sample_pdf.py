"""Generate a LARGE synthetic ESG report PDF to exercise the RAG extraction path.

Usage:  .venv/bin/python scripts/make_large_sample_pdf.py
Output: sample_reports/HELIOS_ESG_Report_2024_Large.pdf

The upload pipeline skips RAG for documents under ``rag.SINGLE_PASS_CHARS``
(18k characters) and sends them as a single LLM request. This report is built
well above that threshold (~60 pages of narrative + tables) with the KPI
values deliberately buried in later pages — exactly the situation that broke
the old ``text[:15000]`` truncation on the 77-page Infosys report.

Unlike the old Infosys-specific windows, the KPI phrasing here matches the
KPI registry the same way a real report would (label keywords + values), and
it is generic: the retrieval queries come from the registry, not from this
file. Re-run it any time to regenerate a fresh stress asset.
"""

import pymupdf as fitz
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "sample_reports" / "HELIOS_ESG_Report_2024_Large.pdf"

DARK = (0.11, 0.15, 0.19)
GRAY = (0.38, 0.42, 0.47)
GREEN = (0.02, 0.48, 0.36)
LINE_GAP = 16.5

PAGE_W, PAGE_H = 612, 792  # US Letter
MARGIN = 60
MAX_WIDTH = PAGE_W - 2 * MARGIN


def draw_paragraph(page, x, y, text, size=11, font="helv", color=DARK):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if fitz.get_text_length(trial, fontname=font, fontsize=size) <= MAX_WIDTH:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    for ln in lines:
        page.insert_text((x, y), ln, fontname=font, fontsize=size, color=color)
        y += LINE_GAP
    return y


def kpi_line(page, x, y, text):
    page.insert_text((x, y), text, fontname="hebo", fontsize=11, color=GREEN)
    return y + 20


def new_page(doc, y=92):
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    return page, y


def filler_page(doc, section, n):
    """Dense narrative page with no KPI data — pure retrieval noise."""
    page, y = new_page(doc)
    page.insert_text((x := MARGIN, y), f"{section} — continued ({n})", fontname="hebo",
                     fontsize=14, color=DARK)
    y += 26
    y = draw_paragraph(
        page, x, y,
        "This section provides additional background and market context. Our operating "
        "footprint continues to evolve as we align capital allocation with the long-term "
        "energy transition. Management believes that disciplined execution across our "
        "generation, transmission and distribution businesses positions the group to "
        "deliver resilient returns while meeting the expectations of regulators, "
        "investors and the communities we serve."
    )
    y += 10
    y = draw_paragraph(
        page, x, y,
        "Across the reporting period we engaged with a broad range of stakeholders, "
        "including local authorities, environmental non-governmental organisations, "
        "suppliers, and customer representative bodies. Feedback collected through "
        "these engagements informs our strategy, risk framework and future investment "
        "decisions, and is reviewed by the board quarterly."
    )
    y += 10
    y = draw_paragraph(
        page, x, y,
        "Financial performance in the period was in line with the guidance issued at "
        "the start of the year. Revenues grew modestly, supported by tariff "
        "adjustments and higher renewable output, while operating expenses were kept "
        "tight through continued efficiency programmes. The company reiterates its "
        "commitment to transparent disclosure and will continue to publish detailed "
        "metrics on the environmental, social and governance areas described in the "
        "remainder of this report."
    )
    y += 10
    y = draw_paragraph(
        page, x, y,
        "Looking ahead, the group expects growth in demand for low-carbon electricity "
        "as industrial customers electrify heat and transport. To meet that demand we "
        "are progressing a pipeline of onshore wind, solar and battery-storage "
        "projects, subject to planning consent and grid connection availability. "
        "Detailed engineering studies and environmental impact assessments are "
        "underway for each project."
    )
    return page


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    x = MARGIN
    y = 92

    # Header
    page.insert_text((x, y), "2024 Corporate Sustainability Report", fontname="hebo", fontsize=20, color=DARK)
    y += 30
    page.insert_text((x, y), "Helios Power Group", fontname="hebo", fontsize=13, color=GREEN)
    y += 22
    page.insert_text((x, y), "Reporting identifier (ticker): HELIOS", fontname="helv", fontsize=10, color=GRAY)
    y += 16
    page.insert_text((x, y), "Reporting period: Fiscal Year 2024  |  Audit scope: E, S, G", fontname="helv", fontsize=10, color=GRAY)
    y += 34

    # Introduction
    y = draw_paragraph(
        page, x, y,
        "Helios Power Group is an integrated utility operating across generation, transmission "
        "and distribution. This report summarises the company's environmental, social and "
        "governance performance for fiscal year 2024, prepared in accordance with the GRI "
        "Sustainability Reporting Standards. All figures in this report have been independently "
        "verified by our external assurance provider. The structure follows the recommended "
        "pillar-based disclosure format."
    )
    y += 16

    # ~60 pages of retrieval noise so the document is far above SINGLE_PASS_CHARS.
    for section in ("1. Environmental narrative", "2. Social narrative", "3. Governance narrative"):
        page.insert_text((x, y), section, fontname="hebo", fontsize=14, color=DARK)
        y += 24
        y = draw_paragraph(page, x, y,
                           f"Introductory commentary for {section}. Detailed developments are "
                           "described on the following pages together with the associated "
                           "performance data and management's assessment of progress against "
                           "targets set in previous years.")
        y += 16
        for n in range(1, 21):
            page = filler_page(doc, section, n)
            y = 92 if n == 20 else y  # keep current page after last filler

    # ------------------------------------------------ Environmental ----
    page, y = new_page(doc)
    page.insert_text((x, y), "9. Environmental Performance", fontname="hebo", fontsize=14, color=DARK)
    y += 24
    y = draw_paragraph(
        page, x, y,
        "Our climate strategy targets a 45% reduction in operational greenhouse gas intensity "
        "by 2030 from a 2020 baseline. During FY2024 we continued to retire coal assets and "
        "expanded our renewable generation portfolio, including two new solar farms and the "
        "repowering of the Harborview wind park."
    )
    y += 8
    y = kpi_line(page, x, y, "Total carbon emissions (Scope 1 + 2): 412,000 tCO2e")
    y = kpi_line(page, x, y, "Total energy consumption: 1,340,000 MWh")
    y = kpi_line(page, x, y, "Renewable energy produced from wind: 118,000 MWh")
    y = kpi_line(page, x, y, "Renewable energy share of production: 27%")
    y = kpi_line(page, x, y, "Renewable electricity met 58% of our own consumption")
    y = kpi_line(page, x, y, "NOx and SOx emissions totaled 1,890 tonnes")
    y = kpi_line(page, x, y, "Renewable generation investment share: 15% of total capital investment")
    y = kpi_line(page, x, y, "Total water withdrawal: 5,100,000 m3")
    y = kpi_line(page, x, y, "Water treated and reused on site: 1,420,000 m3")
    y = kpi_line(page, x, y, "Total waste produced: 88,200 tonnes")
    y = kpi_line(page, x, y, "Waste recycled rate: 58%")
    y = kpi_line(page, x, y, "Land used for operations: 2,900,000 m2")
    y = kpi_line(page, x, y, "Carbon footprint reduction versus FY2023: 21%")
    y = kpi_line(page, x, y, "Investment in sustainable technologies: $41,000,000")
    y = kpi_line(page, x, y, "Reduction in electricity consumption: 3.8%")

    # ------------------------------------------------ Social ----
    page, y = new_page(doc)
    page.insert_text((x, y), "10. Social Performance", fontname="hebo", fontsize=14, color=DARK)
    y += 24
    y = draw_paragraph(
        page, x, y,
        "Workforce safety remains our priority; we recorded a lost-time incident rate of 0.24 "
        "per 200,000 hours worked. We invested over $13 million in community programmes, "
        "renewable energy apprenticeships and local grid-reliability projects affecting more "
        "than 48,000 households across our service territory."
    )
    y += 8
    y = kpi_line(page, x, y, "Employee training hours: 512,000 hours")
    y = kpi_line(page, x, y, "Employee satisfaction rate: 78%")
    y = kpi_line(page, x, y, "Women in leadership roles: 38%")
    y = kpi_line(page, x, y, "Community outreach programs run: 27")
    y = kpi_line(page, x, y, "Charitable donations: $13,200,000")
    y = kpi_line(page, x, y, "Recordable health and safety incidents: 14")
    y = kpi_line(page, x, y, "Employees covered by health insurance: 100%")
    y = kpi_line(page, x, y, "Employee turnover rate: 8.7%")
    y = kpi_line(page, x, y, "Discrimination complaints: 0")
    y = kpi_line(page, x, y, "Employee well-being and mental health programs: 13")
    y = kpi_line(page, x, y, "Investment in employee development: $9,400,000")
    y = kpi_line(page, x, y, "Diversity and inclusion initiatives: 17")

    # ------------------------------------------------ Governance ----
    page, y = new_page(doc)
    page.insert_text((x, y), "11. Governance Performance", fontname="hebo", fontsize=14, color=DARK)
    y += 24
    y = draw_paragraph(
        page, x, y,
        "Our board of directors comprises twelve members with expertise across energy markets, "
        "digital infrastructure and climate finance; nine of the twelve are independent. The "
        "nomination and governance committee oversees a diversity policy that applies to all "
        "director searches. Sustainability performance is a standing agenda item at every full "
        "board meeting."
    )
    y += 8
    y = kpi_line(page, x, y, "Board diversity (women on the board): 44%")
    y = kpi_line(page, x, y, "Independent board members: 9 of 12 (75%)")
    y = kpi_line(page, x, y, "Board members with industry expertise: 11 of 12 (92%)")
    y = kpi_line(page, x, y, "Governance training sessions attended: 16")
    y = kpi_line(page, x, y, "Reported ethical violations: 0")
    y = kpi_line(page, x, y, "Governance policies implemented: 11")
    y = kpi_line(page, x, y, "Operating segments audited for compliance: 100%")
    y = kpi_line(page, x, y, "Risk assessments conducted: 31")
    y = kpi_line(page, x, y, "Data breaches: 0")
    y = kpi_line(page, x, y, "Operations with business continuity plans: 96%")
    y = kpi_line(page, x, y, "Stakeholder engagement initiatives: 35")
    y = kpi_line(page, x, y, "Operations covered by whistleblower policies: 100%")
    y = kpi_line(page, x, y, "Conflicts of interest identified and managed: 5")

    doc.save(OUT)
    print(f"wrote {OUT}")

    # Verify the stress asset is genuinely large and text extraction round-trips.
    check = fitz.open(OUT)
    text = "".join(p.get_text() for p in check)
    expected = ["412,000", "1,340,000", "118,000", "27%", "58%", "1,890", "15%",
                "5,100,000", "1,420,000", "88,200", "58%", "2,900,000", "21%",
                "41,000,000", "3.8%", "512,000", "78%", "38%", "27", "13,200,000",
                "14", "100%", "8.7%", "13", "9,400,000", "17", "44%", "75%",
                "92%", "16", "11", "31", "96%", "35", "5", "HELIOS"]
    missing = [k for k in expected if k not in text]
    if missing:
        raise SystemExit(f"FAILED: values missing from extracted text: {missing}")
    print(f"text extraction OK — {len(expected)} expected values found")
    print(f"total chars: {len(text)} (RAG threshold: 18,000) -> {'RAG PATH' if len(text) > 18_000 else 'single-pass'}\n")


if __name__ == "__main__":
    main()