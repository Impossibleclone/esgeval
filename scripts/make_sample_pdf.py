"""Generate a sample ESG sustainability report PDF for testing the upload pipeline.

Usage:  .venv/bin/python scripts/make_sample_pdf.py
Output: sample_reports/NOVA_ESG_Report_2024.pdf

The PDF is pure extracted text (no scanning), so the Groq LLM can read the
KPI values directly. Company identifier 'NOVA' matches the demo record that
is already in the audit queue.

The report is written to cover all three ESG pillars (E/S/G) so the full
39-KPI extraction engine has substantive data to pull from rather than a
handful of zeros.
"""

import pymupdf as fitz
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "sample_reports" / "NOVA_ESG_Report_2024.pdf"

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


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    x = MARGIN
    y = 92

    # Header
    page.insert_text((x, y), "2024 Corporate Sustainability Report", fontname="hebo", fontsize=20, color=DARK)
    y += 30
    page.insert_text((x, y), "Nova Energy Corporation", fontname="hebo", fontsize=13, color=GREEN)
    y += 22
    page.insert_text((x, y), "Reporting identifier (ticker): NOVA", fontname="helv", fontsize=10, color=GRAY)
    y += 16
    page.insert_text((x, y), "Reporting period: Fiscal Year 2024  |  Audit scope: E, S, G", fontname="helv", fontsize=10, color=GRAY)
    y += 34

    # Introduction
    y = draw_paragraph(
        page, x, y,
        "Nova Energy Corporation is an integrated utility operating across generation, transmission "
        "and distribution. This report summarises the company's environmental, social and governance "
        "performance for fiscal year 2024, prepared in accordance with the GRI Sustainability "
        "Reporting Standards. All figures in this report have been independently verified by our "
        "external assurance provider."
    )
    y += 16

    # ------------------------------------------------ Environmental ----
    page.insert_text((x, y), "1. Environmental", fontname="hebo", fontsize=14, color=DARK)
    y += 24
    y = draw_paragraph(
        page, x, y,
        "Our climate strategy targets a 45% reduction in operational greenhouse gas intensity by 2030 "
        "from a 2020 baseline. During FY2024 we continued to retire coal assets and expanded our "
        "renewable generation portfolio, including two new solar farms and the repowering of the "
        "Harborview wind park."
    )
    y += 8
    y = kpi_line(page, x, y, "Total carbon emissions (Scope 1 + 2): 348,000 tCO2e")
    y = kpi_line(page, x, y, "Total energy consumption: 1,120,000 MWh")
    y = kpi_line(page, x, y, "Renewable energy produced from wind: 96,000 MWh")
    y = kpi_line(page, x, y, "Renewable energy share of production: 24%")
    y = kpi_line(page, x, y, "Renewable electricity met 61% of our own consumption")
    y = kpi_line(page, x, y, "NOx and SOx emissions totaled 2,140 tonnes")
    y = kpi_line(page, x, y, "Renewable generation investment share: 12% of total capital investment")
    y = kpi_line(page, x, y, "Total water withdrawal: 4,200,000 m3")
    y = kpi_line(page, x, y, "Water treated and reused on site: 1,080,000 m3")
    y = kpi_line(page, x, y, "Total waste produced: 96,500 tonnes")
    y = kpi_line(page, x, y, "Waste recycled rate: 62%")
    y = kpi_line(page, x, y, "Land used for operations: 3,200,000 m2")
    y = kpi_line(page, x, y, "Carbon footprint reduction versus FY2023: 18%")
    y = kpi_line(page, x, y, "Investment in sustainable technologies: $34,000,000")
    y = kpi_line(page, x, y, "Reduction in electricity consumption: 4.2%")
    y = draw_paragraph(
        page, x, y,
        "Electricity consumed in our own operations fell 4.2% year-on-year after the completion of "
        "our smart-meter rollout and LED retrofitting programme across data centres and office sites."
    )
    y += 16

    # ------------------------------------------------ Social ----
    page, y = new_page(doc)
    page.insert_text((x, y), "2. Social", fontname="hebo", fontsize=14, color=DARK)
    y += 24
    y = draw_paragraph(
        page, x, y,
        "Workforce safety remains our priority; we recorded a lost-time incident rate of 0.31 per "
        "200,000 hours worked. We invested over $12 million in community programmes, renewable "
        "energy apprenticeships and local grid-reliability projects affecting more than 40,000 "
        "households across our service territory."
    )
    y += 8
    y = kpi_line(page, x, y, "Employee training hours: 486,000 hours")
    y = kpi_line(page, x, y, "Employee satisfaction rate: 74%")
    y = kpi_line(page, x, y, "Women in leadership roles: 34%")
    y = kpi_line(page, x, y, "Community outreach programs run: 23")
    y = kpi_line(page, x, y, "Charitable donations: $12,400,000")
    y = kpi_line(page, x, y, "Recordable health and safety incidents: 17")
    y = kpi_line(page, x, y, "Employees covered by health insurance: 100%")
    y = kpi_line(page, x, y, "Employee turnover rate: 9.5%")
    y = kpi_line(page, x, y, "Discrimination complaints: 0")
    y = kpi_line(page, x, y, "Employee well-being and mental health programs: 11")
    y = kpi_line(page, x, y, "Investment in employee development: $8,200,000")
    y = kpi_line(page, x, y, "Diversity and inclusion initiatives: 15")
    y += 16

    # ------------------------------------------------ Governance ----
    page.insert_text((x, y), "3. Governance", fontname="hebo", fontsize=14, color=DARK)
    y += 24
    y = draw_paragraph(
        page, x, y,
        "Our board of directors comprises twelve members with expertise across energy markets, "
        "digital infrastructure and climate finance; eight of the twelve are independent. The "
        "nomination and governance committee oversees a diversity policy that applies to all "
        "director searches. Sustainability performance is a standing agenda item at every full "
        "board meeting."
    )
    y += 8
    y = kpi_line(page, x, y, "Board diversity (women on the board): 42%")
    y = kpi_line(page, x, y, "Independent board members: 8 of 12 (67%)")
    y = kpi_line(page, x, y, "Board members with industry expertise: 10 of 12 (83%)")
    y = kpi_line(page, x, y, "Governance training sessions attended: 14")
    y = kpi_line(page, x, y, "Reported ethical violations: 0")
    y = kpi_line(page, x, y, "Governance policies implemented: 9")
    y = kpi_line(page, x, y, "Operating segments audited for compliance: 100%")
    y = kpi_line(page, x, y, "Risk assessments conducted: 26")
    y = kpi_line(page, x, y, "Data breaches: 0")
    y = kpi_line(page, x, y, "Operations with business continuity plans: 95%")
    y = kpi_line(page, x, y, "Stakeholder engagement initiatives: 31")
    y = kpi_line(page, x, y, "Operations covered by whistleblower policies: 100%")
    y = kpi_line(page, x, y, "Conflicts of interest identified and managed: 6")

    doc.save(OUT)
    print(f"wrote {OUT}")

    # Verify text extraction round-trips the key KPI values
    check = fitz.open(OUT)
    text = "".join(p.get_text() for p in check)
    expected = ["348,000", "1,120,000", "96,000", "24%", "61%", "2,140", "12%",
                "4,200,000", "1,080,000", "96,500", "62%", "3,200,000", "18%",
                "34,000,000", "4.2%", "486,000", "74%", "34%", "23", "12,400,000",
                "17", "100%", "9.5%", "11", "8,200,000", "15", "42%", "67%",
                "83%", "14", "9", "26", "95%", "31", "6", "NOVA"]
    missing = [k for k in expected if k not in text]
    if missing:
        raise SystemExit(f"FAILED: values missing from extracted text: {missing}")
    print(f"text extraction OK — {len(expected)} expected values found")


if __name__ == "__main__":
    main()