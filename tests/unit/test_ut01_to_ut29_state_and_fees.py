"""Suite 1 (Part A): Unit Tests UT-01 to UT-29 — Payment State Machine, Fee Strategies, Promo Decorator & Commissions."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
import uuid

import pytest

from src.core.exceptions import InvalidPaymentStateTransitionError
from src.modules.fees_commissions.domain.strategies import (
    CommissionCalculator,
    FeeContext,
    FixedFeeStrategy,
    PercentageWithMinFeeStrategy,
    PromotionalZeroFeeDecorator,
    TieredFeeStrategy,
)
from src.modules.payment_processing.domain.payment import Payment
from src.modules.payment_processing.domain.states import PaymentStatus


def _new_payment() -> Payment:
    return Payment(
        id=uuid.uuid4(),
        reference_number="PAY-20261207-0001",
        idempotency_key="idem-001",
        customer_id=uuid.uuid4(),
        biller_service_id=uuid.uuid4(),
        bill_amount=Decimal("350.00"),
        service_fee=Decimal("2.50"),
        total_amount=Decimal("352.50"),
    )


# ---------------------------------------------------------------------------
# UT-01 .. UT-14: State Pattern (Section 2.5 Exact Finite State Machine)
# ---------------------------------------------------------------------------


def test_ut01_initiated_to_funds_held_allowed() -> None:
    p = _new_payment()
    assert p.status == PaymentStatus.INITIATED
    p.hold_funds()
    assert p.status == PaymentStatus.FUNDS_HELD
    assert not p.current_state.is_final()


def test_ut02_initiated_to_rejected_allowed() -> None:
    p = _new_payment()
    p.reject("INSUFFICIENT_FUNDS")
    assert p.status == PaymentStatus.REJECTED
    assert p.failure_reason == "INSUFFICIENT_FUNDS"
    assert p.current_state.is_final()


def test_ut03_funds_held_to_sent_to_biller_allowed() -> None:
    p = _new_payment()
    p.hold_funds()
    p.mark_sent_to_biller()
    assert p.status == PaymentStatus.SENT_TO_BILLER


def test_ut04_sent_to_biller_to_completed_allowed() -> None:
    p = _new_payment()
    p.hold_funds()
    p.mark_sent_to_biller()
    p.confirm_completed("ELEC-99421")
    assert p.status == PaymentStatus.COMPLETED
    assert p.biller_reference == "ELEC-99421"
    assert p.current_state.is_final()


def test_ut05_sent_to_biller_to_failed_allowed() -> None:
    p = _new_payment()
    p.hold_funds()
    p.mark_sent_to_biller()
    p.mark_failed("ERR_AMOUNT_EXCEEDS_BILL")
    assert p.status == PaymentStatus.FAILED
    assert p.failure_reason == "ERR_AMOUNT_EXCEEDS_BILL"


def test_ut06_sent_to_biller_to_unknown_allowed() -> None:
    p = _new_payment()
    p.hold_funds()
    p.mark_sent_to_biller()
    p.mark_timeout_unknown()
    assert p.status == PaymentStatus.UNKNOWN
    assert not p.current_state.is_final()


def test_ut07_unknown_to_completed_allowed() -> None:
    p = _new_payment()
    p.hold_funds()
    p.mark_sent_to_biller()
    p.mark_timeout_unknown()
    p.confirm_completed("ELEC-LATE-01")
    assert p.status == PaymentStatus.COMPLETED
    assert p.biller_reference == "ELEC-LATE-01"


def test_ut08_unknown_to_failed_allowed() -> None:
    p = _new_payment()
    p.hold_funds()
    p.mark_sent_to_biller()
    p.mark_timeout_unknown()
    p.mark_failed("NOT_IN_SETTLEMENT_FILE")
    assert p.status == PaymentStatus.FAILED


def test_ut09_failed_to_refunded_allowed() -> None:
    p = _new_payment()
    p.hold_funds()
    p.mark_sent_to_biller()
    p.mark_failed("BILLER_REFUSED")
    p.mark_refunded()
    assert p.status == PaymentStatus.REFUNDED
    assert p.current_state.is_final()


def test_ut10_unknown_to_refunded_strictly_forbidden() -> None:
    p = _new_payment()
    p.hold_funds()
    p.mark_sent_to_biller()
    p.mark_timeout_unknown()
    with pytest.raises(InvalidPaymentStateTransitionError):
        p.mark_refunded()
    assert p.status == PaymentStatus.UNKNOWN


def test_ut11_completed_is_final_cannot_fail_or_refund() -> None:
    p = _new_payment()
    p.hold_funds()
    p.mark_sent_to_biller()
    p.confirm_completed("ELEC-1")
    with pytest.raises(InvalidPaymentStateTransitionError):
        p.mark_failed("LATE_ERROR")
    with pytest.raises(InvalidPaymentStateTransitionError):
        p.mark_refunded()
    assert p.status == PaymentStatus.COMPLETED


def test_ut12_rejected_is_final_cannot_hold_or_complete() -> None:
    p = _new_payment()
    p.reject("DAILY_LIMIT_EXCEEDED")
    with pytest.raises(InvalidPaymentStateTransitionError):
        p.hold_funds()
    with pytest.raises(InvalidPaymentStateTransitionError):
        p.confirm_completed("X")
    assert p.status == PaymentStatus.REJECTED


def test_ut13_refunded_is_final_cannot_complete() -> None:
    p = _new_payment()
    p.hold_funds()
    p.mark_sent_to_biller()
    p.mark_failed("ERR")
    p.mark_refunded()
    with pytest.raises(InvalidPaymentStateTransitionError):
        p.confirm_completed("LATE-CB")
    assert p.status == PaymentStatus.REFUNDED


def test_ut14_initiated_to_completed_direct_skip_forbidden() -> None:
    p = _new_payment()
    with pytest.raises(InvalidPaymentStateTransitionError):
        p.confirm_completed("SKIP-REF")
    assert p.status == PaymentStatus.INITIATED


# ---------------------------------------------------------------------------
# UT-15 .. UT-29: Strategy Pattern, Promo Decorator & Commission Calculator
# ---------------------------------------------------------------------------


def test_ut15_fixed_fee_strategy_electricity() -> None:
    strategy = FixedFeeStrategy(Decimal("2.50"))
    ctx = FeeContext(biller_code="ELECTROCO", category="ELECTRICITY", now=datetime.now(UTC))
    assert strategy.calculate(Decimal("350.00"), ctx) == Decimal("2.50")


def test_ut16_fixed_fee_strategy_water() -> None:
    strategy = FixedFeeStrategy(Decimal("2.50"))
    ctx = FeeContext(biller_code="AQUACO", category="WATER", now=datetime.now(UTC))
    assert strategy.calculate(Decimal("120.00"), ctx) == Decimal("2.50")


def test_ut17_percentage_with_min_enforces_minimum_one_egp() -> None:
    strategy = PercentageWithMinFeeStrategy(rate=Decimal("0.015"), min_fee=Decimal("1.00"))
    ctx = FeeContext(biller_code="TOPUPNET", category="MOBILE", now=datetime.now(UTC))
    assert strategy.calculate(Decimal("50.00"), ctx) == Decimal("1.00")


def test_ut18_percentage_with_min_computes_exact_1_5_percent() -> None:
    strategy = PercentageWithMinFeeStrategy(rate=Decimal("0.015"), min_fee=Decimal("1.00"))
    ctx = FeeContext(biller_code="TOPUPNET", category="MOBILE", now=datetime.now(UTC))
    assert strategy.calculate(Decimal("200.00"), ctx) == Decimal("3.00")


def test_ut19_percentage_with_min_round_half_up() -> None:
    strategy = PercentageWithMinFeeStrategy(rate=Decimal("0.015"), min_fee=Decimal("0.00"))
    ctx = FeeContext(biller_code="TOPUPNET", category="MOBILE", now=datetime.now(UTC))
    # 33.33 * 0.015 = 0.49995 -> ROUND_HALF_UP -> 0.50
    assert strategy.calculate(Decimal("33.33"), ctx) == Decimal("0.50")


def test_ut20_tiered_fee_strategy_below_threshold() -> None:
    strategy = TieredFeeStrategy(
        threshold=Decimal("200.00"), low_fee=Decimal("2.00"), high_fee=Decimal("4.00")
    )
    ctx = FeeContext(biller_code="NETCO", category="INTERNET", now=datetime.now(UTC))
    assert strategy.calculate(Decimal("199.99"), ctx) == Decimal("2.00")


def test_ut21_tiered_fee_strategy_exact_inclusive_boundary_200() -> None:
    strategy = TieredFeeStrategy(
        threshold=Decimal("200.00"), low_fee=Decimal("2.00"), high_fee=Decimal("4.00")
    )
    ctx = FeeContext(biller_code="NETCO", category="INTERNET", now=datetime.now(UTC))
    assert strategy.calculate(Decimal("200.00"), ctx) == Decimal("2.00")


def test_ut22_tiered_fee_strategy_above_threshold_200_01() -> None:
    strategy = TieredFeeStrategy(
        threshold=Decimal("200.00"), low_fee=Decimal("2.00"), high_fee=Decimal("4.00")
    )
    ctx = FeeContext(biller_code="NETCO", category="INTERNET", now=datetime.now(UTC))
    assert strategy.calculate(Decimal("200.01"), ctx) == Decimal("4.00")


def test_ut23_promo_decorator_zero_fee_inside_window() -> None:
    now = datetime.now(UTC)
    wrapped = FixedFeeStrategy(Decimal("2.50"))
    promo = PromotionalZeroFeeDecorator(
        wrapped=wrapped,
        promo_biller_code="ELECTROCO",
        valid_from=now - timedelta(hours=1),
        valid_until=now + timedelta(hours=1),
    )
    ctx = FeeContext(biller_code="ELECTROCO", category="ELECTRICITY", now=now)
    assert promo.calculate(Decimal("350.00"), ctx) == Decimal("0.00")


def test_ut24_promo_decorator_delegates_before_valid_from() -> None:
    now = datetime.now(UTC)
    wrapped = FixedFeeStrategy(Decimal("2.50"))
    promo = PromotionalZeroFeeDecorator(
        wrapped=wrapped,
        promo_biller_code="ELECTROCO",
        valid_from=now + timedelta(hours=1),
        valid_until=now + timedelta(days=2),
    )
    ctx = FeeContext(biller_code="ELECTROCO", category="ELECTRICITY", now=now)
    assert promo.calculate(Decimal("350.00"), ctx) == Decimal("2.50")


def test_ut25_promo_decorator_delegates_after_valid_until() -> None:
    now = datetime.now(UTC)
    wrapped = FixedFeeStrategy(Decimal("2.50"))
    promo = PromotionalZeroFeeDecorator(
        wrapped=wrapped,
        promo_biller_code="ELECTROCO",
        valid_from=now - timedelta(days=2),
        valid_until=now - timedelta(minutes=1),
    )
    ctx = FeeContext(biller_code="ELECTROCO", category="ELECTRICITY", now=now)
    assert promo.calculate(Decimal("350.00"), ctx) == Decimal("2.50")


def test_ut26_promo_decorator_ignores_other_billers() -> None:
    now = datetime.now(UTC)
    wrapped = FixedFeeStrategy(Decimal("2.50"))
    promo = PromotionalZeroFeeDecorator(
        wrapped=wrapped,
        promo_biller_code="ELECTROCO",
        valid_from=now - timedelta(hours=1),
        valid_until=now + timedelta(hours=1),
    )
    ctx = FeeContext(biller_code="AQUACO", category="WATER", now=now)
    assert promo.calculate(Decimal("350.00"), ctx) == Decimal("2.50")


def test_ut27_commission_calculator_40_percent_of_2_50() -> None:
    calc = CommissionCalculator(Decimal("0.40"))
    assert calc.calculate_agent_commission(Decimal("2.50")) == Decimal("1.00")


def test_ut28_commission_calculator_40_percent_of_promo_zero() -> None:
    calc = CommissionCalculator(Decimal("0.40"))
    assert calc.calculate_agent_commission(Decimal("0.00")) == Decimal("0.00")


def test_ut29_commission_calculator_40_percent_of_3_00() -> None:
    calc = CommissionCalculator(Decimal("0.40"))
    assert calc.calculate_agent_commission(Decimal("3.00")) == Decimal("1.20")
