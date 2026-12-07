"""Suite 1 (Part B): Unit Tests UT-30 to UT-44 — Fraud Chain of Responsibility & Append-Only Wallet/Ledger."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from src.core.exceptions import InsufficientFundsError
from src.modules.accounts_wallet.domain.entities import (
    AccountStatus,
    LedgerBucket,
    LedgerEntry,
    LedgerEntryType,
    UserRole,
    VerificationLevel,
    Wallet,
)
from src.modules.fraud_checks.domain.rules import (
    BlockedAccountRule,
    DailyLimitRule,
    FraudCheckContext,
    SingleLimitRule,
    VelocityWindowRule,
    build_default_fraud_chain,
)


def _fraud_ctx(**overrides: object) -> FraudCheckContext:
    now = datetime.now(UTC)
    defaults: dict[str, object] = {
        "user_id": uuid.uuid4(),
        "account_status": AccountStatus.ACTIVE,
        "verification_level": VerificationLevel.BASIC,
        "blocked_until": None,
        "bill_amount": Decimal("350.00"),
        "daily_used_egp": Decimal("0.00"),
        "attempts_in_window": 0,
        "now": now,
        "single_min_egp": Decimal("5.00"),
        "single_max_egp": Decimal("10000.00"),
        "basic_daily_limit_egp": Decimal("5000.00"),
        "verified_daily_limit_egp": Decimal("30000.00"),
        "velocity_max_count": 5,
        "velocity_block_minutes": 10,
    }
    defaults.update(overrides)
    return FraudCheckContext(**defaults)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# UT-30 .. UT-39: Chain of Responsibility (Fraud Checks)
# ---------------------------------------------------------------------------


def test_ut30_blocked_account_rule_rejects_permanently_blocked() -> None:
    chain = build_default_fraud_chain()
    result = chain.handle(_fraud_ctx(account_status=AccountStatus.BLOCKED))
    assert not result.passed
    assert result.code == "ACCOUNT_BLOCKED"


def test_ut31_blocked_account_rule_rejects_active_10m_velocity_freeze() -> None:
    now = datetime.now(UTC)
    chain = build_default_fraud_chain()
    result = chain.handle(_fraud_ctx(now=now, blocked_until=now + timedelta(minutes=8)))
    assert not result.passed
    assert result.code == "ACCOUNT_BLOCKED"


def test_ut32_blocked_account_rule_allows_expired_velocity_freeze() -> None:
    now = datetime.now(UTC)
    chain = BlockedAccountRule()
    result = chain.handle(_fraud_ctx(now=now, blocked_until=now - timedelta(seconds=1)))
    assert result.passed


def test_ut33_single_limit_rejects_4_99_below_min() -> None:
    chain = SingleLimitRule()
    result = chain.handle(_fraud_ctx(bill_amount=Decimal("4.99")))
    assert not result.passed
    assert result.code == "BELOW_MINIMUM_AMOUNT"


def test_ut34_single_limit_accepts_exact_boundaries_5_and_10000() -> None:
    chain = SingleLimitRule()
    assert chain.handle(_fraud_ctx(bill_amount=Decimal("5.00"))).passed
    assert chain.handle(_fraud_ctx(bill_amount=Decimal("10000.00"))).passed


def test_ut35_single_limit_rejects_10000_01_above_max() -> None:
    chain = SingleLimitRule()
    result = chain.handle(_fraud_ctx(bill_amount=Decimal("10000.01")))
    assert not result.passed
    assert result.code == "ABOVE_MAXIMUM_AMOUNT"


def test_ut36_daily_limit_rejects_basic_user_exceeding_5000_with_active_holds() -> None:
    chain = DailyLimitRule()
    result = chain.handle(
        _fraud_ctx(
            verification_level=VerificationLevel.BASIC,
            daily_used_egp=Decimal("4500.00"),
            bill_amount=Decimal("600.00"),
        )
    )
    assert not result.passed
    assert result.code == "DAILY_LIMIT_EXCEEDED"


def test_ut37_daily_limit_allows_verified_user_up_to_30000() -> None:
    chain = DailyLimitRule()
    result = chain.handle(
        _fraud_ctx(
            verification_level=VerificationLevel.VERIFIED,
            daily_used_egp=Decimal("20000.00"),
            bill_amount=Decimal("10000.00"),
        )
    )
    assert result.passed


def test_ut38_velocity_rule_allows_5th_payment_within_60s() -> None:
    chain = VelocityWindowRule()
    # 4 prior attempts + current attempt = 5th attempt (allowed)
    result = chain.handle(_fraud_ctx(attempts_in_window=4))
    assert result.passed


def test_ut39_velocity_rule_rejects_6th_payment_and_triggers_10m_block() -> None:
    now = datetime.now(UTC)
    chain = VelocityWindowRule()
    # 5 prior attempts + current attempt = 6th attempt -> triggers 10-minute freeze
    result = chain.handle(_fraud_ctx(attempts_in_window=5, now=now))
    assert not result.passed
    assert result.code == "VELOCITY_LIMIT_EXCEEDED"
    assert result.should_freeze_account is True
    assert result.freeze_until == now + timedelta(minutes=10)


# ---------------------------------------------------------------------------
# UT-40 .. UT-44: Wallet & Append-Only Ledger Accounting
# ---------------------------------------------------------------------------


def _wallet_with_topup(amount: Decimal) -> tuple[Wallet, list[LedgerEntry]]:
    wallet_id = uuid.uuid4()
    wallet = Wallet(id=wallet_id, user_id=uuid.uuid4())
    entries = [
        LedgerEntry(
            id=uuid.uuid4(),
            wallet_id=wallet_id,
            bucket=LedgerBucket.AVAILABLE,
            entry_type=LedgerEntryType.TOPUP,
            amount=amount,
            reference_id="TOPUP-001",
            correlation_id="corr-1",
        )
    ]
    return wallet, entries


def test_ut40_wallet_compute_available_balance_exact_decimal() -> None:
    wallet, entries = _wallet_with_topup(Decimal("1000.00"))
    entries.append(
        LedgerEntry(
            id=uuid.uuid4(),
            wallet_id=wallet.id,
            bucket=LedgerBucket.AVAILABLE,
            entry_type=LedgerEntryType.HOLD_DEBIT,
            amount=Decimal("-352.50"),
            reference_id="PAY-1",
            correlation_id="corr-2",
        )
    )
    bal = wallet.compute_available_balance(entries)
    assert isinstance(bal, Decimal)
    assert bal == Decimal("647.50")


def test_ut41_wallet_compute_held_balance_exact_decimal() -> None:
    wallet, entries = _wallet_with_topup(Decimal("1000.00"))
    entries.append(
        LedgerEntry(
            id=uuid.uuid4(),
            wallet_id=wallet.id,
            bucket=LedgerBucket.HELD,
            entry_type=LedgerEntryType.HOLD_CREDIT,
            amount=Decimal("352.50"),
            reference_id="PAY-1",
            correlation_id="corr-2",
        )
    )
    held = wallet.compute_held_balance(entries)
    assert isinstance(held, Decimal)
    assert held == Decimal("352.50")


def test_ut42_wallet_place_hold_generates_balanced_entries() -> None:
    wallet, entries = _wallet_with_topup(Decimal("1000.00"))
    pay_id = uuid.uuid4()
    hold, new_entries = wallet.place_hold(
        existing_entries=entries,
        amount=Decimal("352.50"),
        payment_id=pay_id,
        reference_id="PAY-1",
        correlation_id="corr-3",
    )
    all_entries = entries + new_entries
    assert hold.amount == Decimal("352.50")
    assert len(new_entries) == 2
    assert wallet.compute_available_balance(all_entries) == Decimal("647.50")
    assert wallet.compute_held_balance(all_entries) == Decimal("352.50")


def test_ut43_wallet_release_hold_generates_balanced_entries() -> None:
    wallet, entries = _wallet_with_topup(Decimal("1000.00"))
    pay_id = uuid.uuid4()
    hold, hold_entries = wallet.place_hold(
        existing_entries=entries,
        amount=Decimal("352.50"),
        payment_id=pay_id,
        reference_id="PAY-1",
        correlation_id="corr-3",
    )
    entries.extend(hold_entries)
    release_entries = wallet.release_hold(
        hold=hold,
        reference_id="PAY-1",
        correlation_id="corr-4",
    )
    entries.extend(release_entries)
    assert len(release_entries) == 2
    assert wallet.compute_available_balance(entries) == Decimal("1000.00")
    assert wallet.compute_held_balance(entries) == Decimal("0.00")


def test_ut44_wallet_place_hold_rejects_insufficient_available_balance() -> None:
    wallet, entries = _wallet_with_topup(Decimal("352.49"))
    assert UserRole.CUSTOMER == "CUSTOMER"
    with pytest.raises(InsufficientFundsError):
        wallet.place_hold(
            existing_entries=entries,
            amount=Decimal("352.50"),
            payment_id=uuid.uuid4(),
            reference_id="PAY-FAIL",
            correlation_id="corr-5",
        )
