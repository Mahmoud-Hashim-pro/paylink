"""Biller Integration pure DTOs and CSV formula-injection sanitizer (zero framework imports)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from src.core.decimal_utils import quantize_egp


class BillerOutcome(StrEnum):
    CONFIRMED = "CONFIRMED"
    REFUSED = "REFUSED"
    ACCEPTED_ASYNC = "ACCEPTED_ASYNC"
    PENDING_BATCH = "PENDING_BATCH"
    TIMEOUT_UNKNOWN = "TIMEOUT_UNKNOWN"


@dataclass(frozen=True)
class BillInquiryResponse:
    biller_code: str
    customer_reference: str
    amount_due: Decimal
    customer_name: str = ""
    inquiry_reference: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "amount_due", quantize_egp(self.amount_due))


@dataclass(frozen=True)
class BillerPaymentRequest:
    payment_reference: str
    biller_code: str
    service_code: str
    bill_amount: Decimal
    customer_inputs: dict[str, str] = field(default_factory=dict)
    correlation_id: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "bill_amount", quantize_egp(self.bill_amount))


@dataclass(frozen=True)
class BillerPaymentResponse:
    outcome: BillerOutcome
    biller_reference: str | None = None
    error_code: str | None = None
    message: str = ""


@dataclass(frozen=True)
class CallbackEvent:
    payment_reference: str
    biller_reference: str
    status: str
    reason: str = ""


_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: object) -> str:
    """Neutralize CSV formula injection (OWASP: prefix leading =, +, -, @ with apostrophe)."""
    text = str(value).replace("\r", " ").replace("\n", " ")
    if text.startswith(_CSV_FORMULA_PREFIXES):
        return f"'{text}"
    return text
