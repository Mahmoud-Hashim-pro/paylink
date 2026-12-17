"""Unit & Hexagonal Boundary Tests for Enhanced GoF Patterns & DIP Ports."""

from __future__ import annotations

import ast
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from src.core.exceptions import ValidationDomainError
from src.core.patterns import CommandInvoker, ICommand
from src.modules.biller_integration.application.factory import (
    BillerAdapterFactory,
    RequeryUnknownPaymentCommand,
)
from src.modules.biller_integration.domain.dtos import (
    BillerOutcome,
    BillerPaymentRequest,
    BillerPaymentResponse,
)
from src.modules.biller_integration.ports.biller_ports import (
    IBillerPaymentPort,
    IBillerSettlementPort,
    IBillerWebhookPort,
)
from src.modules.fees_commissions.domain.strategies import (
    FeeCapDecorator,
    FeeContext,
    FeeDecorator,
    PercentageWithMinFeeStrategy,
    PromotionalZeroFeeDecorator,
)
from src.modules.notifications.domain.observer_command import (
    DeliveryStatus,
    RetryNotificationCommand,
)


def test_fee_decorator_hierarchy_and_stacking() -> None:
    now = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
    base = PercentageWithMinFeeStrategy(rate=Decimal("0.015"), min_fee=Decimal("1.00"))
    capped = FeeCapDecorator(wrapped=base, max_fee=Decimal("10.00"))
    promo_stacked = PromotionalZeroFeeDecorator(
        wrapped=capped,
        promo_biller_code="ELECTROCO",
        valid_from=now - timedelta(hours=1),
        valid_until=now + timedelta(hours=1),
    )

    assert isinstance(capped, FeeDecorator)
    assert isinstance(promo_stacked, FeeDecorator)
    assert promo_stacked.wrapped is capped

    # Non-promo biller hits the 10.00 EGP cap instead of 15.00 EGP (1.5% of 1000)
    topup_ctx = FeeContext(biller_code="TOPUPNET", category="MOBILE", now=now)
    assert promo_stacked.calculate(Decimal("1000.00"), topup_ctx) == Decimal("10.00")

    # Promo biller overrides stacked fee to 0.00 EGP
    promo_ctx = FeeContext(biller_code="ELECTROCO", category="ELECTRICITY", now=now)
    assert promo_stacked.calculate(Decimal("1000.00"), promo_ctx) == Decimal("0.00")


def test_fee_cap_decorator_rejects_float_and_negative() -> None:
    base = PercentageWithMinFeeStrategy(rate=Decimal("0.015"), min_fee=Decimal("1.00"))
    with pytest.raises(TypeError):
        FeeCapDecorator(wrapped=base, max_fee=10.0)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        FeeCapDecorator(wrapped=base, max_fee=Decimal("-1.00"))


class _FakeBillerAdapter(IBillerPaymentPort):
    def pay_bill(self, request: BillerPaymentRequest) -> BillerPaymentResponse:
        return BillerPaymentResponse(outcome=BillerOutcome.CONFIRMED, biller_reference="REF-1")

    def query_status(self, payment_reference: str) -> BillerPaymentResponse:
        return BillerPaymentResponse(
            outcome=BillerOutcome.CONFIRMED, biller_reference=f"OK-{payment_reference}"
        )


def test_unified_icommand_and_command_invoker() -> None:
    invoker = CommandInvoker()

    retry_cmd = RetryNotificationCommand(
        notification_id=uuid.uuid4(),
        send_fn=lambda: None,
        max_retries=2,
    )
    requery_cmd = RequeryUnknownPaymentCommand(
        payment_reference="PAY-TEST-001",
        adapter=_FakeBillerAdapter(),
    )

    assert isinstance(retry_cmd, ICommand)
    assert isinstance(requery_cmd, ICommand)

    retry_out = invoker.dispatch(retry_cmd)
    requery_out = invoker.dispatch(requery_cmd)

    assert retry_out.final_status == DeliveryStatus.SENT
    assert requery_out.outcome == BillerOutcome.CONFIRMED
    assert requery_out.biller_reference == "OK-PAY-TEST-001"
    assert invoker.executed_count == 2


def test_factory_returns_segregated_webhook_and_settlement_ports() -> None:
    factory = BillerAdapterFactory()

    webhook_adapter = factory.get_webhook_adapter(biller_code="TOPUPNET")
    settlement_adapter = factory.get_settlement_adapter(biller_code="NETCO")

    assert isinstance(webhook_adapter, IBillerWebhookPort)
    assert isinstance(settlement_adapter, IBillerSettlementPort)

    with pytest.raises(ValidationDomainError):
        factory.get_webhook_adapter(biller_code="ELECTROCO")

    with pytest.raises(ValidationDomainError):
        factory.get_settlement_adapter(biller_code="ELECTROCO")


def test_hexagonal_dip_payment_application_never_imports_biller_infrastructure() -> None:
    repo = Path(__file__).resolve().parents[2]
    app_files = list((repo / "src" / "modules" / "payment_processing" / "application").glob("*.py"))
    assert app_files
    for py_file in app_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(
                    "src.modules.biller_integration.infrastructure"
                ), f"DIP violation in {py_file.name}: {node.module}"
