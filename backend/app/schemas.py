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

from app.services.kpi_registry import KPIS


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


ESGMetrics = create_model("ESGMetrics", **_metric_fields(required=True))  # type: ignore[call-overload]
FormMetrics = create_model("FormMetrics", **_metric_fields(required=False))  # type: ignore[call-overload]


class AuditApproval(BaseModel):
    """Payload submitted by the auditor after signing with MetaMask.

    ``manifest_cid`` is the IPFS CID of the verdict manifest returned by
    ``POST /audit/prepare/{report_id}``. It is part of the signed message, so
    the signature commits to the full verdict — values, corrections and
    scoring provenance — not only to the final number.
    """

    report_id: int
    auditor_address: str
    signature: str
    manifest_cid: str = Field(min_length=1, description="CID returned by /audit/prepare")


class AuditReject(BaseModel):
    """An auditor's rejection of a submission (internal, not on-chain)."""

    report_id: int
    reason: str = Field(min_length=5, max_length=1000)


class AuditCorrection(BaseModel):
    """A human correction to one or more AI-extracted KPI values."""

    report_id: int
    corrections: dict[str, float] = Field(description="KPI key -> corrected value")
    note: str = Field(min_length=5, max_length=1000, description="Why the values were changed")


class FormSubmission(BaseModel):
    """Structured ESG data entered on the platform (no PDF required)."""

    company_id: str = Field(min_length=1, max_length=64, description="Company identifier (e.g. NOVA)")
    metrics: FormMetrics
    reporting_period: str | None = Field(default=None, max_length=32, description="Optional reporting period, e.g. FY2024")


class ChallengeRequest(BaseModel):
    """Wallet asking for a sign-in nonce."""

    address: str = Field(min_length=2, max_length=64, description="Ethereum wallet address")


class VerifyRequest(BaseModel):
    """Wallet submitting its MetaMask signature of the challenge nonce."""

    address: str = Field(min_length=2, max_length=64, description="Ethereum wallet address")
    signature: str = Field(min_length=2, description="EIP-191 personal_sign over the nonce message")


class AuditorCreate(BaseModel):
    """Admin adds an oracle address to the auditor allowlist."""

    address: str = Field(min_length=2, max_length=64, description="Auditor wallet address")
    label: str | None = Field(default=None, max_length=64, description="Human-readable name")


class AdminCreate(BaseModel):
    """Admin grants the admin role to another wallet (runtime, no env edit)."""

    address: str = Field(min_length=2, max_length=64, description="Admin wallet address")


# --- Username + password accounts (non-signing identities) -------------------


class AccountRegister(BaseModel):
    """Self-service sign-up for a username + password account."""

    username: str = Field(min_length=3, max_length=32, description="3-32 chars: letters, digits, . _ -")
    password: str = Field(min_length=1, max_length=128, description="At least PASSWORD_MIN_LENGTH characters")
    email: str | None = Field(default=None, max_length=128, description="Optional contact address")


class AccountLogin(BaseModel):
    """Username + password sign-in."""

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class AccountCreate(BaseModel):
    """Admin creates an account (closed deployments, or delegated onboarding)."""

    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=1, max_length=128)
    email: str | None = Field(default=None, max_length=128)
    role: str = Field(default="participant", description="participant | admin")


class AccountUpdate(BaseModel):
    """Admin changes an account's role or activation state."""

    role: str | None = Field(default=None, description="participant | admin")
    is_active: bool | None = Field(default=None, description="Deactivate instead of deleting")


class PasswordReset(BaseModel):
    """Admin sets a new password for an account."""

    new_password: str = Field(min_length=1, max_length=128)