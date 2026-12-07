"""Pure domain Payment aggregate delegating all lifecycle rules to IPaymentState."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from src.core.decimal_utils import ZERO_EGP, quantize_egp
from src.modules.payment_processing.domain.states import (
    InitiatedState,
    IPaymentState,
    PaymentStatus,
    state_from_status,
)


@dataclass
class Payment:
    id: uuid.UUID
    reference_number: str
    idempotency_key: str
    customer_id: uuid.UUID
    biller_service_id: uuid.UUID
    bill_amount: Decimal
    service_fee: Decimal
    total_amount: Decimal
    agent_id: uuid.UUID | None = None
    agent_commission: Decimal = ZERO_EGP
    biller_reference: str | None = None
    failure_reason: str | None = None
    retry_count: int = 0
    correlation_id: str = ""
    current_state: IPaymentState = field(default_factory=InitiatedState)

    def __post_init__(self) -> None:
        self.bill_amount = quantize_egp(self.bill_amount)
        self.service_fee = quantize_egp(self.service_fee)
        self.total_amount = quantize_egp(self.total_amount)
        self.agent_commission = quantize_egp(self.agent_commission)
        if self.total_amount != quantize_egp(self.bill_amount + self.service_fee):
            raise ValueError("total_amount must equal exact bill_amount + service_fee.")

    @classmethod
    def rehydrate(
        cls,
        *,
        status: str | PaymentStatus,
        **kwargs: object,
    ) -> Payment:
        return cls(current_state=state_from_status(status), **kwargs)  # type: ignore[arg-type]

    @property
    def status(self) -> PaymentStatus:
        return self.current_state.state_name()

    def _transition_to(self, next_state: IPaymentState) -> None:
        self.current_state = next_state

    def hold_funds(self) -> None:
        self.current_state.hold_funds(self)

    def reject(self, reason: str) -> None:
        self.current_state.reject(self, reason)

    def mark_sent_to_biller(self) -> None:
        self.current_state.send_to_biller(self)

    def confirm_completed(self, biller_ref: str) -> None:
        self.current_state.confirm(self, biller_ref)

    def mark_failed(self, reason: str) -> None:
        self.current_state.fail(self, reason)

    def mark_timeout_unknown(self) -> None:
        self.current_state.timeout(self)

    def mark_refunded(self) -> None:
        self.current_state.refund(self)
