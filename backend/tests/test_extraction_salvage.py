"""Unit tests for salvaging partially-valid LLM structured output.

Groq's strict tool-output validation can reject a response for a single missing
key while still including the full `failed_generation` JSON in the error.
_salvage_partial_metrics must keep whatever the model did extract.
"""

from app.services import extraction
from app.services.kpi_registry import KPIS


def _error_with(generation_json: str) -> str:
    return (
        "Error code: 400 - {'error': {'message': \"Tool call validation failed: "
        "tool call validation failed: parameters for tool ESGMetrics did not "
        "match schema: errors: [missing properties: 'ghg_emissions_total]'\", "
        "'type': 'invalid_request_error', 'code': 'tool_use_failed', "
        f"'failed_generation': '{generation_json}'}}"
    )


def _valid_arguments() -> str:
    """A generation JSON with all 39 keys except ghg_emissions_total."""
    keys = [k["key"] for k in KPIS if k["key"] != "ghg_emissions_total"]
    entries = ",\n".join(f'  "{k}": 0' for k in keys)
    # put one real value in so the test proves values survive salvage
    entries = entries.replace('  "employee_satisfaction_rate": 0', '  "employee_satisfaction_rate": 77')
    return f'{{"name": "ESGMetrics", "arguments": {{\n{entries}\n}}}}'


def test_salvage_recovers_partial_generation_with_zero_fill():
    metrics = extraction._salvage_partial_metrics(_error_with(_valid_arguments()))

    assert metrics is not None
    assert len(metrics) == 39                     # full registry, zero-filled
    assert metrics["ghg_emissions_total"] == 0.0  # the missing key → 0.0
    assert metrics["employee_satisfaction_rate"] == 77.0  # real value survives
    assert all(k in metrics for k in (k["key"] for k in KPIS))


def test_salvage_returns_none_without_failed_generation():
    assert extraction._salvage_partial_metrics("Error code: 500 - boom") is None


def test_salvage_returns_none_on_unparseable_json():
    bad = _error_with("{not valid json")
    assert extraction._salvage_partial_metrics(bad) is None