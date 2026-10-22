"""Application configuration, sourced from environment variables.

Values are read from the process environment (set by docker-compose `env_file`,
or by the shell) and overlaid on top of a best-effort load of ``backend/.env``
for local development. Every value has a sensible default so the app boots even
when a capability is not yet configured (the affected feature degrades
gracefully).
"""

import os
from functools import lru_cache
from pathlib import Path


def _load_dotenv_best_effort() -> None:
    """Load backend/.env for local runs; docker env_file takes precedence."""
    try:
        from dotenv import load_dotenv

        env_path = Path(__file__).resolve().parent.parent / ".env"
        if env_path.exists():
            load_dotenv(env_path, override=False)
    except Exception:  # pragma: no cover - best effort only
        pass


_load_dotenv_best_effort()


class Settings:
    """Runtime settings for the whole application."""

    def __init__(self) -> None:
        # --- Phase 1: IPFS / Pinata ---
        self.pinata_api_key: str = os.getenv("PINATA_API_KEY", "")
        self.pinata_secret_api_key: str = os.getenv("PINATA_SECRET_API_KEY", "")
        # Gateway used to serve pinned files. Exposed via /ipfs/{cid} so the
        # frontend never hardcodes a gateway.
        self.pinata_gateway_url: str = os.getenv(
            "PINATA_GATEWAY_URL", "https://gateway.pinata.cloud/ipfs"
        ).rstrip("/")
        # Pin publicly (offered on the public IPFS network, fetchable from any
        # gateway). False = Pinata's private network only.
        self.pinata_public_pin: bool = os.getenv(
            "PINATA_PUBLIC_PIN", "true"
        ).strip().lower() in ("1", "true", "yes", "on")

        # --- Phase 2: Groq AI extraction ---
        self.groq_api_key: str = os.getenv("GROQ_API_KEY", "")
        # Llama3-70B was decommissioned by Groq; default to the current 70B+ open model.
        self.groq_model: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

        # --- Database ---
        self.database_url: str = os.getenv(
            "DATABASE_URL",
            # psycopg2 pinned explicitly so the dialect survives SQLAlchemy's
            # default-driver drift (newer versions default to psycopg v3).
            "postgresql+psycopg2://esg_user:esg_password@db:5432/esg_eval_db",
        )

        # --- Phase 6: RBAC / MetaMask authentication ---
        # JWT secret signs the session tokens minted after a wallet passes the
        # EIP-191 nonce challenge. Override in production (any secure random).
        self.jwt_secret: str = os.getenv("JWT_SECRET", "dev-secret-change-me")
        self.jwt_ttl_hours: int = int(os.getenv("JWT_TTL_HOURS", "12"))
        # Comma-separated wallet addresses that bootstrap as admins (they are
        # the only role that can manage the auditor allowlist). Lowercased.
        self.admin_addresses: list[str] = [
            a.strip().lower()
            for a in os.getenv("ADMIN_ADDRESSES", "").split(",")
            if a.strip()
        ]

        # --- Username + password accounts (non-signing identities) ---
        # Master switch for the password login path. Turn it off to run a
        # wallet-only deployment.
        self.password_auth_enabled: bool = os.getenv(
            "PASSWORD_AUTH_ENABLED", "true"
        ).strip().lower() in ("1", "true", "yes", "on")
        # Self-service sign-up. Disable for closed deployments — an admin then
        # creates every account from Users & Roles.
        self.registration_enabled: bool = os.getenv(
            "REGISTRATION_ENABLED", "true"
        ).strip().lower() in ("1", "true", "yes", "on")
        self.password_min_length: int = int(os.getenv("PASSWORD_MIN_LENGTH", "10"))
        # Brute-force protection: N consecutive failures lock the account.
        self.login_max_attempts: int = int(os.getenv("LOGIN_MAX_ATTEMPTS", "5"))
        self.login_lockout_minutes: int = int(os.getenv("LOGIN_LOCKOUT_MINUTES", "15"))
        # Browser origins allowed to call the API. "*" keeps the permissive
        # dev default; set an explicit list (and serve over HTTPS) in production.
        self.trusted_origins: list[str] = [
            o.strip()
            for o in os.getenv("TRUSTED_ORIGINS", "*").split(",")
            if o.strip()
        ]

        # --- Benchmark workbook (esg.xlsx copy, read by the scoring engine) ---
        self.benchmark_xlsx: str = os.getenv("BENCHMARK_XLSX", "/app/esg_benchmarks.xlsx")

        # --- Upload limits ---
        # Maximum accepted report size in megabytes (enforced server-side;
        # the frontend mirrors the same number for an early, friendly error).
        self.max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "50"))

        # --- Phase 4/5: Web3 / Polygon Amoy ---
        self.alchemy_rpc_url: str = os.getenv("ALCHEMY_RPC_URL", "")
        self.contract_address: str = os.getenv("CONTRACT_ADDRESS", "")
        self.chain_private_key: str = os.getenv("CHAIN_PRIVATE_KEY", "")

    # Convenience capability flags (used by /health).
    @property
    def pinata_configured(self) -> bool:
        return bool(self.pinata_api_key and self.pinata_secret_api_key)

    @property
    def groq_configured(self) -> bool:
        return bool(self.groq_api_key)

    @property
    def chain_configured(self) -> bool:
        return bool(self.alchemy_rpc_url and self.contract_address)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()