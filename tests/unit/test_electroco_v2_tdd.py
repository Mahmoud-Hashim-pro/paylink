"""TDD Feature 3: ElectroCo API v2 Change Request (Renamed Fields, Integer Piasters & HMAC-SHA256 Signing)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from src.core.security import verify_hmac_sha256
from src.modules.biller_integration.application.factory import BillerAdapterFactory
from src.modules.biller_integration.infrastructure.electroco_v2_adapter import (
    ElectroCoV2Adapter,
    egp_to_piasters,
    piasters_to_egp,
)


def test_electroco_v2_factory_resolves_v2_adapter_from_version() -> None:
    factory = BillerAdapterFactory()
    adapter = factory.get_payment_adapter(biller_code="ELECTROCO", api_version="v2")
    assert isinstance(adapter, ElectroCoV2Adapter)


def test_electroco_v2_converts_egp_to_exact_integer_piasters() -> None:
    assert egp_to_piasters(Decimal("350.00")) == 35000
    assert egp_to_piasters(Decimal("12.75")) == 1275
    assert piasters_to_egp(35000) == Decimal("350.00")
    assert piasters_to_egp(105) == Decimal("1.05")
    with pytest.raises(TypeError):
        egp_to_piasters(350.0)  # type: ignore[arg-type]


def test_electroco_v2_builds_renamed_payload_and_valid_hmac_signature() -> None:
    adapter = ElectroCoV2Adapter(
        base_url="http://mock-billers:8001/electroco",
        hmac_secret="electroco-v2-dev-hmac-secret",
    )
    raw_body, headers = adapter.build_signed_payment_payload(
        payment_reference="PAY-V2-001",
        meter_number="123456789",
        bill_amount=Decimal("350.00"),
        correlation_id="corr-v2",
    )
    assert b'"amount_piasters": 35000' in raw_body or b'"amount_piasters":35000' in raw_body
    assert b'"meter_id"' in raw_body
    assert b'"external_tx_id"' in raw_body
    assert "X-Signature" in headers
    assert verify_hmac_sha256("electroco-v2-dev-hmac-secret", raw_body, headers["X-Signature"])
