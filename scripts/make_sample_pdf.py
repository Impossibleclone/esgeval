"""Generate a sample ESG sustainability report PDF for testing the upload pipeline.

Usage:  .venv/bin/python scripts/make_sample_pdf.py
Output: sample_reports/NOVA_ESG_Report_2024.pdf

The PDF is pure extracted text (no scanning), so the Groq LLM can read the
KPI values directly. Company identifier 'NOVA' matches the demo record that
is already in the audit queue.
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

    # Environmental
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
    page.insert_text((x, y), "Total carbon emissions (Scope 1 + 2): 348,000 tCO2e", fontname="hebo", fontsize=11, color=GREEN)
    y += 20
    page.insert_text((x, y), "Total energy consumption: 1,120,000 MWh", fontname="hebo", fontsize=11, color=GREEN)
    y += 20
    y = draw_paragraph(
        page, x, y,
        "Electricity consumed in our own operations fell 4.2% year-on-year after the completion of "
        "our smart-meter rollout and LED retrofitting programme across data centres and office sites."
    )
    y += 16

    # Social
    page.insert_text((x, y), "2. Social", fontname="hebo", fontsize=14, color=DARK)
    y += 24
    y = draw_paragraph(
        page, x, y,
        "Workforce safety remains our priority; we recorded a lost-time incident rate of 0.31 per "
        "200,000 hours worked. We invested over $12 million in community programmes, renewable "
        "energy apprenticeships and local grid-reliability projects affecting more than 40,000 "
        "households across our service territory."
    )
    y += 16

    # Governance
    page.insert_text((x, y), "3. Governance", fontname="hebo", fontsize=14, color=DARK)
    y += 24
    y = draw_paragraph(
        page, x, y,
        "Our board of directors comprises twelve members with expertise across energy markets, "
        "digital infrastructure and climate finance. The nomination and governance committee "
        "oversees a diversity policy that applies to all director searches. Sustainability "
        "performance is a standing agenda item at every full board meeting."
    )
    y += 8
    page.insert_text((x, y), "Board diversity (women on the board): 42%", fontname="hebo", fontsize=11, color=GREEN)
    y += 20
    page.insert_text((x, y), "Water usage (total withdrawal): 4,200,000 m3", fontname="hebo", fontsize=11, color=GREEN)

    doc.save(OUT)
    print(f"wrote {OUT}")

    # Verify text extraction round-trips
    check = fitz.open(OUT)
    text = "".join(p.get_text() for p in check)
    for k in ["348,000", "1,120,000", "4,200,000", "42%", "NOVA"]:
        assert k in text, f"missing {k} in extracted text"
    print("text extraction OK:", [k for k in ("NOVA", "348,000 tCO2e", "42%", "4,200,000 m3") if k in text])


if __name__ == "__main__":
    main()