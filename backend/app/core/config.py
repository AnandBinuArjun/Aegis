"""Application configuration with hard safety-critical deployment guards."""

from __future__ import annotations

import base64
import secrets
from functools import lru_cache
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: Literal["local", "test", "staging", "pilot", "production"] = "local"
    debug: bool = False
    app_name: str = "AEGIS HUMAN API"
    app_version: str = "0.1.0"
    api_prefix: str = "/api/v1"

    # Database
    database_url: str = "sqlite+aiosqlite:///./aegis_human_dev.db"
    redis_url: str = "redis://localhost:6379/0"

    # Cryptography & Tokens (ephemeral defaults allowed ONLY in local/test)
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    evidence_master_key_b64: str = ""
    webhook_signing_secret: str = ""
    partner_callback_secret: str = ""
    secret_manager_backend: Literal["env", "aws_secrets_manager"] = "env"

    # Database schema policy (NEVER auto-create schema in pilot/production)
    auto_create_schema: bool = False

    # Mandatory Safety Guards — default OFF in dev/test/staging
    live_emergency_integrations_enabled: bool = False
    live_emergency_approval_token: str = ""
    india_activation_enabled: bool = False
    ai_features_enabled: bool = False
    ble_relay_experimental_enabled: bool = False
    simulation_mode: bool = True

    # Evidence Storage
    evidence_storage_backend: Literal["local", "s3"] = "local"
    evidence_local_dir: str = "./data/evidence_store"
    evidence_max_bytes: int = 25 * 1024 * 1024  # 25 MiB

    # Queue / Notifications / Monitoring Partner
    queue_backend: Literal["in_memory_outbox", "sqs"] = "in_memory_outbox"
    monitoring_partner_mode: Literal["simulated", "partner_webhook"] = "simulated"
    monitoring_partner_simulate_timeout: bool = False
    notification_provider_mode: Literal["simulated", "live"] = "simulated"
    partner_replay_window_seconds: int = 300

    # Billing (decoupled from emergency path)
    stripe_enabled: bool = False
    stripe_webhook_secret: str = ""

    # CORS
    cors_allowed_origins: str = "http://localhost:3000,http://localhost:3001,http://localhost:8000"

    # Country Defaults
    default_country_code: Literal["GB", "IN"] = "GB"

    # Rate Limiting (emergency endpoints have isolated higher budget)
    rate_limit_default_per_minute: int = 120
    rate_limit_emergency_per_minute: int = 60

    @field_validator("evidence_master_key_b64")
    @classmethod
    def validate_master_key(cls, value: str) -> str:
        if not value or value.startswith("CHANGE_ME"):
            return value
        try:
            raw = base64.b64decode(value)
        except Exception as exc:
            raise ValueError("EVIDENCE_MASTER_KEY_B64 must be valid base64") from exc
        if len(raw) != 32:
            raise ValueError("EVIDENCE_MASTER_KEY_B64 must decode to exactly 32 bytes (AES-256)")
        return value

    @model_validator(mode="after")
    def enforce_safety_guards(self) -> Settings:
        is_restricted_env = self.environment in ("pilot", "production")

        if self.live_emergency_integrations_enabled:
            if self.environment in ("local", "test", "staging"):
                raise ValueError(
                    "SAFETY GUARD: LIVE_EMERGENCY_INTEGRATIONS_ENABLED cannot be true "
                    f"in environment='{self.environment}'. Use simulated adapters."
                )
            if not self.live_emergency_approval_token:
                raise ValueError(
                    "SAFETY GUARD: LIVE_EMERGENCY_APPROVAL_TOKEN is required to enable "
                    "live emergency integrations."
                )

        if is_restricted_env:
            # Fail closed on missing, placeholder, short, or reused secrets.
            required = {
                "JWT_SECRET_KEY": self.jwt_secret_key,
                "EVIDENCE_MASTER_KEY_B64": self.evidence_master_key_b64,
                "WEBHOOK_SIGNING_SECRET": self.webhook_signing_secret,
                "PARTNER_CALLBACK_SECRET": self.partner_callback_secret,
            }
            for name, val in required.items():
                if not val or val.startswith("CHANGE_ME"):
                    raise ValueError(
                        f"SECRET GUARD: {name} must be explicitly configured (persistent, non-placeholder) "
                        f"in environment='{self.environment}'."
                    )
            for name in ("JWT_SECRET_KEY", "WEBHOOK_SIGNING_SECRET", "PARTNER_CALLBACK_SECRET"):
                if len(required[name]) < 32:
                    raise ValueError(
                        f"SECRET GUARD: {name} must be at least 32 characters in environment='{self.environment}'."
                    )
            if len(set(required.values())) != len(required):
                raise ValueError(
                    "SECRET GUARD: Signing and encryption secrets must be distinct (key separation)."
                )
            if self.auto_create_schema:
                raise ValueError(
                    "SCHEMA GUARD: AUTO_CREATE_SCHEMA must be false in pilot/production. "
                    "Use explicit Alembic migrations."
                )
        else:
            # Convenient ephemeral dev/test defaults (never silently regenerates in pilot/prod).
            if not self.jwt_secret_key or self.jwt_secret_key.startswith("CHANGE_ME"):
                self.jwt_secret_key = secrets.token_urlsafe(48)
            if not self.evidence_master_key_b64 or self.evidence_master_key_b64.startswith("CHANGE_ME"):
                self.evidence_master_key_b64 = base64.b64encode(secrets.token_bytes(32)).decode("ascii")
            if not self.webhook_signing_secret or self.webhook_signing_secret.startswith("CHANGE_ME"):
                self.webhook_signing_secret = secrets.token_urlsafe(32)
            if not self.partner_callback_secret or self.partner_callback_secret.startswith("CHANGE_ME"):
                self.partner_callback_secret = secrets.token_urlsafe(32)
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def evidence_master_key(self) -> bytes:
        return base64.b64decode(self.evidence_master_key_b64)


@lru_cache
def get_settings() -> Settings:
    return Settings()
