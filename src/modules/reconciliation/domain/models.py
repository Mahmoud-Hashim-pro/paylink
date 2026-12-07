"""Reconciliation pure domain models and discrepancy classification."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from src.core.decimal_utils import quantize_egp


class DiscrepancyType(StrEnum):
    PAID_AT_BILLER_FAILED_INTERNAL = "PAID_AT_BILLER_FAILED_INTERNAL"
    MISSING_AT_BILLER = "MISSING_AT_BILLER"
    AMOUNT_MISMATCH = "AMOUNT_MISMATCH"
    LATE_CALLBACK_ON_FINAL = "LATE_CALLBACK_ON_FINAL"


class ResolutionStatus(StrEnum):
    OPEN = "OPEN"
    UNDER_REVIEW = "UNDER_REVIEW"
    RESOLVED = "RESOLVED"


@dataclass(frozen=True)
class SettlementRow:
    payment_reference: str
    biller_reference: str
    amount: Decimal
    status: str = "PAID"

    def __post_init__(self) -> None:
        object.__setattr__(self, "amount", quantize_egp(self.amount))
