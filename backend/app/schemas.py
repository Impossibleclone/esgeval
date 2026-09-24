"""Pydantic request/response schemas.

ESGMetrics / FormMetrics are generated from the KPI registry
(app.services.kpi_registry) so the LLM extraction schema, the structured form
schema and the scoring engine can never drift apart.

ESGMetrics (LLM): all fields required — the model must emit a value for every
KPI. FormMetrics (structured API): every field optional, defaulting to 0 — a
payload may omit metrics it does not track (missing == 0, exactly like the
scoring engine treats absent keys).
"""

from pydantic import BaseModel, Field, create_model

from app.services.kpi_registry import KPIS, kpis_by_pillar


def _metric_fields(required: bool) -> dict:
    fields = {}
    for k in KPIS:
        constraints = {"ge": 0, "description": k["description"]}
        if k["value_type"] == "pct":
            constraints["le"] = 100
        if not required:
            constraints["default"] = 0.0
        fields[k["key"]] = (float, Field(**constraints))
    return fields


def _pillar_metric_fields(pillar: str) -> dict:
    """Fields for a single pillar — used by the deep extraction passes."""
    fields = {}
    for k in kpis_by_pillar(pillar):
        constraints = {"ge": 0, "description": k["description"]}
        if k["value_type"] == "pct":
            constraints["le"] = 100
        fields[k["key"]] = (float, Field(**constraints))
    return fields


ESGMetrics = create_model("ESGMetrics", **_metric_fields(required=True))  # type: ignore[call-overload]
FormMetrics = create_model("FormMetrics", **_metric_fields(required=False))  # type: ignore[call-overload]

ESGMetricsE = create_model("ESGMetricsE", **_pillar_metric_fields("E"))  # type: ignore[call-overload]
ESGMetricsS = create_model("ESGMetricsS", **_pillar_metric_fields("S"))  # type: ignore[call-overload]
ESGMetricsG = create_model("ESGMetricsG", **_pillar_metric_fields("G"))  # type: ignore[call-overload]


class AuditApproval(BaseModel):
    """Payload submitted by the auditor after signing with MetaMask."""

    report_id: int
    auditor_address: str
    signature: str


class FormSubmission(BaseModel):
    """Structured ESG data entered on the platform (no PDF required)."""

    company_id: str = Field(min_length=1, max_length=64, description="Company identifier (e.g. NOVA)")
    metrics: FormMetrics
    reporting_period: str | None = Field(default=None, max_length=32, description="Optional reporting period, e.g. FY2024")