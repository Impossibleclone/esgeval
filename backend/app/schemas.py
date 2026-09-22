"""Pydantic request/response schemas."""

from pydantic import BaseModel, Field


class ESGMetrics(BaseModel):
    """Structured output requested from the Groq LLM during extraction."""

    carbon_emissions: float = Field(description="Total carbon emissions in metric tons CO2e")
    energy_consumption: float = Field(description="Total energy consumption in MWh")
    water_usage: float = Field(description="Total water usage in cubic meters")
    board_diversity_percentage: float = Field(description="Percentage of diverse board members (0-100)")


class AuditApproval(BaseModel):
    """Payload submitted by the auditor after signing with MetaMask."""

    report_id: int
    auditor_address: str
    signature: str


class FormMetrics(BaseModel):
    """Validated KPI values for the structured (non-PDF) submission path."""

    carbon_emissions: float = Field(ge=0, description="Total carbon emissions in metric tons CO2e")
    energy_consumption: float = Field(ge=0, description="Total energy consumption in MWh")
    water_usage: float = Field(ge=0, description="Total water usage in cubic meters")
    board_diversity_percentage: float = Field(ge=0, le=100, description="Percentage of diverse board members (0-100)")


class FormSubmission(BaseModel):
    """Structured ESG data entered on the platform (no PDF required)."""

    company_id: str = Field(min_length=1, max_length=64, description="Company identifier (e.g. NOVA)")
    metrics: FormMetrics
    reporting_period: str | None = Field(default=None, max_length=32, description="Optional reporting period, e.g. FY2024")