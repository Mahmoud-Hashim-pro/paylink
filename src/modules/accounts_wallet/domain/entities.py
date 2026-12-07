"""Accounts & Wallet pure domain entities with append-only double-entry ledger math (zero framework imports)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum

from src.core.decimal_utils import ZERO_EGP, quantize_egp
from src.core.exceptions import InsufficientFundsError


class UserRole(StrEnum):
    CUSTOMER = "CUSTOMER"
    AGENT = "AGENT"
    SUPPORT = "SUPPORT"
    ADMIN = "ADMIN"


class AccountStatus(StrEnum):
    ACTIVE = "ACTIVE"
    BLOCKED = "BLOCKED"


class VerificationLevel(StrEnum):
    BASIC = "BASIC"
    VERIFIED = "VERIFIED"


class LedgerBucket(StrEnum):
    AVAILABLE = "AVAILABLE"
    HELD = "HELD"
    REVENUE = "REVENUE"


class LedgerEntryType(StrEnum):
    TOPUP = "TOPUP"
    HOLD_DEBIT = "HOLD_DEBIT"
    HOLD_CREDIT = "HOLD_CREDIT"
    CAPTURE_HOLD = "CAPTURE_HOLD"
    RELEASE_HOLD_DEBIT = "RELEASE_HOLD_DEBIT"
    RELEASE_HOLD_CREDIT = "RELEASE_HOLD_CREDIT"
    FEE_INCOME = "FEE_INCOME"
    COMMISSION = "COMMISSION"
    DISPUTE_REFUND = "DISPUTE_REFUND"


class HoldStatus(StrEnum):
    ACTIVE = "ACTIVE"
    CAPTURED = "CAPTURED"
    RELEASED = "RELEASED"


@dataclass
class User:
    id: uuid.UUID
    national_id: str
    full_name: str
    phone_number: str
    role: UserRole = UserRole.CUSTOMER
    status: AccountStatus = AccountStatus.ACTIVE
    verification_level: VerificationLevel = VerificationLevel.BASIC
    blocked_until: datetime | None = None

    def is_blocked(self, now: datetime) -> bool:
        if self.status == AccountStatus.BLOCKED:
            return True
        if self.blocked_until is not None:
            now_utc = now.replace(tzinfo=UTC) if now.tzinfo is None else now.astimezone(UTC)
            until_utc = (
                self.blocked_until.replace(tzinfo=UTC)
                if self.blocked_until.tzinfo is None
                else self.blocked_until.astimezone(UTC)
            )
            return now_utc < until_utc
        return False

    def daily_limit(self, basic_limit: Decimal, verified_limit: Decimal) -> Decimal:
        return (
            quantize_egp(verified_limit)
            if self.verification_level == VerificationLevel.VERIFIED
            else quantize_egp(basic_limit)
        )


@dataclass(frozen=True)
class AgentProfile:
    user_id: uuid.UUID
    terminal_id: str
    shop_name: str
    is_active: bool = True


@dataclass(frozen=True)
class LedgerEntry:
    id: uuid.UUID
    wallet_id: uuid.UUID
    bucket: LedgerBucket
    entry_type: LedgerEntryType
    amount: Decimal
    reference_id: str
    correlation_id: str
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        object.__setattr__(self, "amount", quantize_egp(self.amount))


@dataclass
class PaymentHold:
    id: uuid.UUID
    wallet_id: uuid.UUID
    payment_id: uuid.UUID
    amount: Decimal
    status: HoldStatus = HoldStatus.ACTIVE
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    resolved_at: datetime | None = None

    def __post_init__(self) -> None:
        self.amount = quantize_egp(self.amount)
        if self.amount <= ZERO_EGP:
            raise ValueError("Hold amount must be strictly positive.")


@dataclass
class Wallet:
    id: uuid.UUID
    user_id: uuid.UUID
    currency: str = "EGP"
    lock_version: int = 1

    def compute_available_balance(self, entries: list[LedgerEntry]) -> Decimal:
        total = ZERO_EGP
        for entry in entries:
            if entry.wallet_id == self.id and entry.bucket == LedgerBucket.AVAILABLE:
                total += entry.amount
        return quantize_egp(total)

    def compute_held_balance(self, entries: list[LedgerEntry]) -> Decimal:
        total = ZERO_EGP
        for entry in entries:
            if entry.wallet_id == self.id and entry.bucket == LedgerBucket.HELD:
                total += entry.amount
        return quantize_egp(total)

    def place_hold(
        self,
        *,
        existing_entries: list[LedgerEntry],
        amount: Decimal,
        payment_id: uuid.UUID,
        reference_id: str,
        correlation_id: str,
    ) -> tuple[PaymentHold, list[LedgerEntry]]:
        req_amount = quantize_egp(amount)
        if req_amount <= ZERO_EGP:
            raise ValueError("Hold amount must be positive.")

        available = self.compute_available_balance(existing_entries)
        if available < req_amount:
            raise InsufficientFundsError(
                f"Available balance {available:.2f} EGP is below required total {req_amount:.2f} EGP."
            )

        hold = PaymentHold(
            id=uuid.uuid4(),
            wallet_id=self.id,
            payment_id=payment_id,
            amount=req_amount,
            status=HoldStatus.ACTIVE,
        )
        paired_entries = [
            LedgerEntry(
                id=uuid.uuid4(),
                wallet_id=self.id,
                bucket=LedgerBucket.AVAILABLE,
                entry_type=LedgerEntryType.HOLD_DEBIT,
                amount=-req_amount,
                reference_id=reference_id,
                correlation_id=correlation_id,
            ),
            LedgerEntry(
                id=uuid.uuid4(),
                wallet_id=self.id,
                bucket=LedgerBucket.HELD,
                entry_type=LedgerEntryType.HOLD_CREDIT,
                amount=req_amount,
                reference_id=reference_id,
                correlation_id=correlation_id,
            ),
        ]
        return hold, paired_entries

    def capture_hold(
        self,
        *,
        hold: PaymentHold,
        reference_id: str,
        correlation_id: str,
    ) -> LedgerEntry:
        if hold.status != HoldStatus.ACTIVE:
            raise ValueError(f"Cannot capture hold in status {hold.status}.")
        hold.status = HoldStatus.CAPTURED
        hold.resolved_at = datetime.now(UTC)
        return LedgerEntry(
            id=uuid.uuid4(),
            wallet_id=self.id,
            bucket=LedgerBucket.HELD,
            entry_type=LedgerEntryType.CAPTURE_HOLD,
            amount=-hold.amount,
            reference_id=reference_id,
            correlation_id=correlation_id,
        )

    def release_hold(
        self,
        *,
        hold: PaymentHold,
        reference_id: str,
        correlation_id: str,
    ) -> list[LedgerEntry]:
        if hold.status != HoldStatus.ACTIVE:
            raise ValueError(f"Cannot release hold in status {hold.status}.")
        hold.status = HoldStatus.RELEASED
        hold.resolved_at = datetime.now(UTC)
        return [
            LedgerEntry(
                id=uuid.uuid4(),
                wallet_id=self.id,
                bucket=LedgerBucket.HELD,
                entry_type=LedgerEntryType.RELEASE_HOLD_DEBIT,
                amount=-hold.amount,
                reference_id=reference_id,
                correlation_id=correlation_id,
            ),
            LedgerEntry(
                id=uuid.uuid4(),
                wallet_id=self.id,
                bucket=LedgerBucket.AVAILABLE,
                entry_type=LedgerEntryType.RELEASE_HOLD_CREDIT,
                amount=hold.amount,
                reference_id=reference_id,
                correlation_id=correlation_id,
            ),
        ]
