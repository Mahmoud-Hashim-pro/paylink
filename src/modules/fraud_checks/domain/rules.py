"""Pattern #6: Chain of Responsibility — Fraud & Transaction Limit Risk Pipeline."""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from src.core.decimal_utils import quantize_egp
from src.modules.accounts_wallet.domain.entities import AccountStatus, VerificationLevel


@dataclass(frozen=True)
class FraudCheckContext:
    user_id: uuid.UUID
    account_status: AccountStatus
    verification_level: VerificationLevel
    blocked_until: datetime | None
    bill_amount: Decimal
    daily_used_egp: Decimal
    attempts_in_window: int
    now: datetime
    single_min_egp: Decimal = Decimal("5.00")
    single_max_egp: Decimal = Decimal("10000.00")
    basic_daily_limit_egp: Decimal = Decimal("5000.00")
    verified_daily_limit_egp: Decimal = Decimal("30000.00")
    velocity_max_count: int = 5
    velocity_block_minutes: int = 10


@dataclass(frozen=True)
class FraudCheckResult:
    passed: bool
    code: str = "OK"
    reason: str = ""
    http_status: int = 200
    should_freeze_account: bool = False
    freeze_until: datetime | None = None


class FraudCheckHandler(ABC):
    """Abstract chain node evaluating one independent fraud/risk rule."""

    def __init__(self) -> None:
        self._next: FraudCheckHandler | None = None

    def set_next(self, handler: FraudCheckHandler) -> FraudCheckHandler:
        self._next = handler
        return handler

    def handle(self, context: FraudCheckContext) -> FraudCheckResult:
        result = self._evaluate(context)
        if not result.passed:
            return result
        if self._next is not None:
            return self._next.handle(context)
        return result

    @abstractmethod
    def _evaluate(self, context: FraudCheckContext) -> FraudCheckResult:
        """Evaluate single rule and return pass/fail decision."""


class BlockedAccountRule(FraudCheckHandler):
    def _evaluate(self, context: FraudCheckContext) -> FraudCheckResult:
        if context.account_status == AccountStatus.BLOCKED:
            return FraudCheckResult(
                passed=False,
                code="ACCOUNT_BLOCKED",
                reason="Account is blocked by support.",
                http_status=403,
            )
        if context.blocked_until is not None:
            now_utc = _ensure_utc(context.now)
            until_utc = _ensure_utc(context.blocked_until)
            if now_utc < until_utc:
                return FraudCheckResult(
                    passed=False,
                    code="ACCOUNT_BLOCKED",
                    reason=f"Account is temporarily frozen until {until_utc.isoformat()}.",
                    http_status=403,
                )
        return FraudCheckResult(passed=True)


class SingleLimitRule(FraudCheckHandler):
    def _evaluate(self, context: FraudCheckContext) -> FraudCheckResult:
        amount = quantize_egp(context.bill_amount)
        min_amt = quantize_egp(context.single_min_egp)
        max_amt = quantize_egp(context.single_max_egp)
        if amount < min_amt:
            return FraudCheckResult(
                passed=False,
                code="BELOW_MINIMUM_AMOUNT",
                reason=f"Bill amount {amount:.2f} EGP is below minimum {min_amt:.2f} EGP.",
                http_status=422,
            )
        if amount > max_amt:
            return FraudCheckResult(
                passed=False,
                code="ABOVE_MAXIMUM_AMOUNT",
                reason=f"Bill amount {amount:.2f} EGP exceeds maximum {max_amt:.2f} EGP.",
                http_status=422,
            )
        return FraudCheckResult(passed=True)


class DailyLimitRule(FraudCheckHandler):
    def _evaluate(self, context: FraudCheckContext) -> FraudCheckResult:
        limit = (
            quantize_egp(context.verified_daily_limit_egp)
            if context.verification_level == VerificationLevel.VERIFIED
            else quantize_egp(context.basic_daily_limit_egp)
        )
        projected = quantize_egp(context.daily_used_egp) + quantize_egp(context.bill_amount)
        if projected > limit:
            return FraudCheckResult(
                passed=False,
                code="DAILY_LIMIT_EXCEEDED",
                reason=(
                    f"Projected daily total {projected:.2f} EGP exceeds "
                    f"{context.verification_level.value} daily limit of {limit:.2f} EGP."
                ),
                http_status=422,
            )
        return FraudCheckResult(passed=True)


class VelocityWindowRule(FraudCheckHandler):
    def _evaluate(self, context: FraudCheckContext) -> FraudCheckResult:
        if context.attempts_in_window >= context.velocity_max_count:
            now_utc = _ensure_utc(context.now)
            freeze_until = now_utc + timedelta(minutes=context.velocity_block_minutes)
            return FraudCheckResult(
                passed=False,
                code="VELOCITY_LIMIT_EXCEEDED",
                reason=(
                    f"Exceeded {context.velocity_max_count} payments in rolling window; "
                    f"account blocked for {context.velocity_block_minutes} minutes."
                ),
                http_status=429,
                should_freeze_account=True,
                freeze_until=freeze_until,
            )
        return FraudCheckResult(passed=True)


def build_default_fraud_chain() -> FraudCheckHandler:
    """Assemble standard risk chain: Blocked -> SingleLimit -> DailyLimit -> Velocity."""
    blocked = BlockedAccountRule()
    single = SingleLimitRule()
    daily = DailyLimitRule()
    velocity = VelocityWindowRule()
    blocked.set_next(single).set_next(daily).set_next(velocity)
    return blocked


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
