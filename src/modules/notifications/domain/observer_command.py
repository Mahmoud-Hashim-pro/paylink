"""Pattern #7: Observer (Domain Events + Bilingual Templates) & Command (Retry Policies)."""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum

from src.core.decimal_utils import format_egp
from src.core.patterns import ICommand


class NotificationChannel(StrEnum):
    SMS = "SMS"
    PUSH = "PUSH"
    EMAIL = "EMAIL"


class DeliveryStatus(StrEnum):
    PENDING = "PENDING"
    SENT = "SENT"
    RETRYING = "RETRYING"
    UNDELIVERED = "UNDELIVERED"


@dataclass(frozen=True)
class DomainEvent:
    event_type: str
    correlation_id: str
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True)
class PaymentCompletedEvent(DomainEvent):
    payment_id: uuid.UUID = field(default_factory=uuid.uuid4)
    user_id: uuid.UUID = field(default_factory=uuid.uuid4)
    recipient_phone: str = ""
    reference_number: str = ""
    biller_name: str = ""
    bill_amount: Decimal = Decimal("0.00")
    service_fee: Decimal = Decimal("0.00")
    total_amount: Decimal = Decimal("0.00")
    biller_reference: str = ""
    locale: str = "en-US"


@dataclass(frozen=True)
class PaymentFailedAndRefundedEvent(DomainEvent):
    payment_id: uuid.UUID = field(default_factory=uuid.uuid4)
    user_id: uuid.UUID = field(default_factory=uuid.uuid4)
    recipient_phone: str = ""
    reference_number: str = ""
    biller_name: str = ""
    total_amount: Decimal = Decimal("0.00")
    reason: str = ""
    locale: str = "en-US"


class IPaymentEventObserver(ABC):
    @abstractmethod
    def on_event(self, event: DomainEvent) -> None:
        """Handle a published domain event without blocking or rolling back payment settlement."""


class IDomainEventBus(ABC):
    @abstractmethod
    def subscribe(self, observer: IPaymentEventObserver) -> None:
        """Register an observer for domain events."""

    @abstractmethod
    def publish(self, event: DomainEvent) -> None:
        """Broadcast an event to all registered observers or external message broker."""


@dataclass(frozen=True)
class RetryOutcome:
    succeeded: bool
    attempts_used: int
    final_status: DeliveryStatus
    last_error: str | None = None


class IRetryCommand(ICommand[RetryOutcome], ABC):
    @abstractmethod
    def execute(self) -> RetryOutcome:
        """Run initial attempt + up to max_retries retry attempts."""

    @abstractmethod
    def max_attempts(self) -> int:
        """Maximum total attempts (1 initial + N retries)."""


class RetryNotificationCommand(IRetryCommand):
    """Command Pattern: retries failed SMS/Push/Email up to 3 times (4 total attempts) -> UNDELIVERED."""

    def __init__(
        self,
        *,
        notification_id: uuid.UUID,
        send_fn: Callable[[], None],
        max_retries: int = 3,
    ) -> None:
        self.notification_id = notification_id
        self._send_fn = send_fn
        self._max_retries = max_retries

    def max_attempts(self) -> int:
        return 1 + self._max_retries

    def execute(self) -> RetryOutcome:
        last_err: str | None = None
        for attempt in range(1, self.max_attempts() + 1):
            try:
                self._send_fn()
                return RetryOutcome(
                    succeeded=True,
                    attempts_used=attempt,
                    final_status=DeliveryStatus.SENT,
                    last_error=None,
                )
            except Exception as exc:
                last_err = str(exc)
        return RetryOutcome(
            succeeded=False,
            attempts_used=self.max_attempts(),
            final_status=DeliveryStatus.UNDELIVERED,
            last_error=last_err,
        )


class BilingualTemplateRenderer:
    """FR-40 bilingual notification template renderer (English + Egyptian Arabic ar-EG)."""

    @staticmethod
    def render_completed(
        *,
        locale: str,
        biller_name: str,
        bill_amount: Decimal,
        total_amount: Decimal,
        reference_number: str,
    ) -> str:
        amt = format_egp(bill_amount)
        tot = format_egp(total_amount)
        if locale.lower().startswith("ar"):
            return (
                f"تم سداد فاتورة {biller_name} بنجاح بمبلغ {amt} جنيه "
                f"(الإجمالي {tot} جنيه). رقم المرجع: {reference_number}."
            )
        return (
            f"PayLink receipt: Paid {amt} EGP to {biller_name} "
            f"(Total {tot} EGP). Ref: {reference_number}."
        )

    @staticmethod
    def render_failed_refunded(
        *,
        locale: str,
        biller_name: str,
        total_amount: Decimal,
        reference_number: str,
        reason: str,
    ) -> str:
        tot = format_egp(total_amount)
        if locale.lower().startswith("ar"):
            return (
                f"تعذر سداد فاتورة {biller_name} ({reason}). "
                f"تم رد مبلغ {tot} جنيه إلى رصيدك المتاح. المرجع: {reference_number}."
            )
        return (
            f"PayLink alert: Payment to {biller_name} failed ({reason}). "
            f"{tot} EGP hold released back to your available balance. Ref: {reference_number}."
        )
