"""Patterns #4 (Strategy) & #5 (Decorator): Exact-Decimal Service Fees & Agent Commission."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from src.core.decimal_utils import ZERO_EGP, quantize_egp


@dataclass(frozen=True)
class FeeContext:
    biller_code: str
    category: str
    now: datetime


class IFeeStrategy(ABC):
    """Strategy interface for server-side exact-decimal fee computation."""

    @abstractmethod
    def calculate(self, bill_amount: Decimal, context: FeeContext) -> Decimal:
        """Compute authoritative service fee as exact 2-decimal EGP Decimal."""


class FixedFeeStrategy(IFeeStrategy):
    """Electricity & Water fixed service fee (Section 2.6: default 2.50 EGP)."""

    def __init__(self, fixed_fee: Decimal) -> None:
        self._fixed_fee = quantize_egp(fixed_fee)
        if self._fixed_fee < ZERO_EGP:
            raise ValueError("Fixed fee cannot be negative.")

    def calculate(self, bill_amount: Decimal, context: FeeContext) -> Decimal:
        _ = quantize_egp(bill_amount)
        return self._fixed_fee


class PercentageWithMinFeeStrategy(IFeeStrategy):
    """Mobile top-up fee: percentage of amount with floor minimum (Section 2.6: 1.5%, min 1.00 EGP)."""

    def __init__(self, rate: Decimal, min_fee: Decimal) -> None:
        if isinstance(rate, float) or isinstance(min_fee, float):
            raise TypeError("Rate and min_fee must be Decimal, never float.")
        self._rate = Decimal(str(rate))
        self._min_fee = quantize_egp(min_fee)
        if self._rate < ZERO_EGP or self._min_fee < ZERO_EGP:
            raise ValueError("Percentage rate and min_fee cannot be negative.")

    def calculate(self, bill_amount: Decimal, context: FeeContext) -> Decimal:
        amount = quantize_egp(bill_amount)
        computed = quantize_egp(amount * self._rate)
        return max(self._min_fee, computed)


class TieredFeeStrategy(IFeeStrategy):
    """Internet tiered fee (Section 2.6: 2.00 EGP up to 200.00 EGP inclusive, 4.00 EGP above)."""

    def __init__(self, threshold: Decimal, low_fee: Decimal, high_fee: Decimal) -> None:
        self._threshold = quantize_egp(threshold)
        self._low_fee = quantize_egp(low_fee)
        self._high_fee = quantize_egp(high_fee)

    def calculate(self, bill_amount: Decimal, context: FeeContext) -> Decimal:
        amount = quantize_egp(bill_amount)
        return self._low_fee if amount <= self._threshold else self._high_fee


class FeeDecorator(IFeeStrategy, ABC):
    """Abstract GoF Decorator wrapping an IFeeStrategy for composable fee rules."""

    def __init__(self, wrapped: IFeeStrategy) -> None:
        self._wrapped = wrapped

    @property
    def wrapped(self) -> IFeeStrategy:
        return self._wrapped

    def calculate(self, bill_amount: Decimal, context: FeeContext) -> Decimal:
        return self._wrapped.calculate(bill_amount, context)


class FeeCapDecorator(FeeDecorator):
    """Decorator Pattern: caps any wrapped strategy's computed fee at a maximum EGP ceiling."""

    def __init__(self, *, wrapped: IFeeStrategy, max_fee: Decimal) -> None:
        if isinstance(max_fee, float):
            raise TypeError("max_fee must be Decimal, never float.")
        super().__init__(wrapped)
        self._max_fee = quantize_egp(max_fee)
        if self._max_fee < ZERO_EGP:
            raise ValueError("max_fee cannot be negative.")

    def calculate(self, bill_amount: Decimal, context: FeeContext) -> Decimal:
        base_fee = self._wrapped.calculate(bill_amount, context)
        return min(base_fee, self._max_fee)


class PromotionalZeroFeeDecorator(FeeDecorator):
    """Decorator Pattern: waives fee to 0.00 EGP for one configured biller inside [valid_from, valid_until]."""

    def __init__(
        self,
        *,
        wrapped: IFeeStrategy,
        promo_biller_code: str,
        valid_from: datetime,
        valid_until: datetime,
    ) -> None:
        super().__init__(wrapped)
        self._promo_biller_code = promo_biller_code.upper().strip()
        self._valid_from = _ensure_utc(valid_from)
        self._valid_until = _ensure_utc(valid_until)

    def calculate(self, bill_amount: Decimal, context: FeeContext) -> Decimal:
        now_utc = _ensure_utc(context.now)
        if (
            context.biller_code.upper().strip() == self._promo_biller_code
            and self._valid_from <= now_utc <= self._valid_until
        ):
            return ZERO_EGP
        return self._wrapped.calculate(bill_amount, context)


class CommissionCalculator:
    """Computes retail agent commission strictly as exact percentage of actual service fee (default 40%)."""

    def __init__(self, commission_rate: Decimal = Decimal("0.40")) -> None:
        if isinstance(commission_rate, float):
            raise TypeError("commission_rate must be Decimal, never float.")
        self._rate = Decimal(str(commission_rate))
        if self._rate < ZERO_EGP or self._rate > Decimal("1"):
            raise ValueError("commission_rate must be between 0 and 1.")

    def calculate_agent_commission(self, actual_service_fee: Decimal) -> Decimal:
        fee = quantize_egp(actual_service_fee)
        return quantize_egp(fee * self._rate)


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def build_fee_strategy(
    *,
    category: str,
    config_values: dict[str, str],
) -> IFeeStrategy:
    """Compose the active IFeeStrategy + optional PromotionalZeroFeeDecorator from runtime config."""
    normalized = category.upper().strip()
    if normalized in {"ELECTRICITY", "WATER"}:
        base: IFeeStrategy = FixedFeeStrategy(
            Decimal(config_values.get("fee_utility_fixed_egp", "2.50"))
        )
    elif normalized == "MOBILE":
        base = PercentageWithMinFeeStrategy(
            rate=Decimal(config_values.get("fee_mobile_pct", "0.015")),
            min_fee=Decimal(config_values.get("fee_mobile_min_egp", "1.00")),
        )
    elif normalized == "INTERNET":
        base = TieredFeeStrategy(
            threshold=Decimal(config_values.get("fee_internet_threshold_egp", "200.00")),
            low_fee=Decimal(config_values.get("fee_internet_low_egp", "2.00")),
            high_fee=Decimal(config_values.get("fee_internet_high_egp", "4.00")),
        )
    else:
        base = FixedFeeStrategy(Decimal(config_values.get("fee_utility_fixed_egp", "2.50")))

    promo_biller = config_values.get("promo_biller_code", "").strip()
    promo_from = config_values.get("promo_valid_from", "").strip()
    promo_until = config_values.get("promo_valid_until", "").strip()
    if promo_biller and promo_from and promo_until:
        return PromotionalZeroFeeDecorator(
            wrapped=base,
            promo_biller_code=promo_biller,
            valid_from=datetime.fromisoformat(promo_from),
            valid_until=datetime.fromisoformat(promo_until),
        )
    return base
