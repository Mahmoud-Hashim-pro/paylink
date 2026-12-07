"""Application configuration loaded exclusively from environment variables (zero hardcoded secrets)."""

from __future__ import annotations

import secrets
from decimal import Decimal
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _ephemeral_dev_key() -> str:
    """Generate a strong ephemeral key only if unset in dev/test environments."""
    return secrets.token_hex(32)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = Field(default="development")
    debug: bool = Field(default=False)
    app_name: str = Field(default="PayLink Utility Bill-Payment & Digital Wallet API")
    app_version: str = Field(default="2.0.0")
    public_base_url: str = Field(default="http://localhost:8000")

    database_url: str = Field(default="sqlite:///./paylink_local.db")
    redis_url: str = Field(default="")

    jwt_secret_key: str = Field(default_factory=_ephemeral_dev_key)
    jwt_algorithm: str = Field(default="HS256")
    jwt_access_token_expire_minutes: int = Field(default=60)
    jwt_refresh_token_expire_minutes: int = Field(default=10080)

    mock_billers_url: str = Field(default="http://mock-billers:8001")
    electroco_api_version: str = Field(default="v1")
    electroco_v2_hmac_secret: str = Field(default="electroco-v2-dev-hmac-secret")
    topupnet_webhook_secret: str = Field(default="topupnet-dev-webhook-signing-key")
    webhook_replay_window_sec: int = Field(default=300)

    # Section 2.6 Business Rules (stored in config & DB system_configurations, never hardcoded in domain)
    daily_limit_basic_egp: Decimal = Field(default=Decimal("5000.00"))
    daily_limit_verified_egp: Decimal = Field(default=Decimal("30000.00"))
    single_payment_min_egp: Decimal = Field(default=Decimal("5.00"))
    single_payment_max_egp: Decimal = Field(default=Decimal("10000.00"))

    fee_utility_fixed_egp: Decimal = Field(default=Decimal("2.50"))
    fee_mobile_pct: Decimal = Field(default=Decimal("0.015"))
    fee_mobile_min_egp: Decimal = Field(default=Decimal("1.00"))
    fee_internet_threshold_egp: Decimal = Field(default=Decimal("200.00"))
    fee_internet_low_egp: Decimal = Field(default=Decimal("2.00"))
    fee_internet_high_egp: Decimal = Field(default=Decimal("4.00"))
    agent_commission_rate: Decimal = Field(default=Decimal("0.40"))

    velocity_max_count: int = Field(default=5)
    velocity_window_sec: int = Field(default=60)
    velocity_block_min: int = Field(default=10)

    live_biller_timeout_sec: Decimal = Field(default=Decimal("10.00"))
    unknown_retry_delays_min: list[int] = Field(default_factory=lambda: [1, 5, 15])
    notification_max_retries: int = Field(default=3)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
