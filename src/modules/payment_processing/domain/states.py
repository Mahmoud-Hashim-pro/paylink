"""Pattern #1: State Pattern enforcing exact Section 2.5 Payment Lifecycle Finite State Machine."""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import StrEnum
from typing import TYPE_CHECKING

from src.core.exceptions import InvalidPaymentStateTransitionError

if TYPE_CHECKING:
    from src.modules.payment_processing.domain.payment import Payment


class PaymentStatus(StrEnum):
    INITIATED = "Initiated"
    FUNDS_HELD = "FundsHeld"
    REJECTED = "Rejected"
    SENT_TO_BILLER = "SentToBiller"
    COMPLETED = "Completed"
    FAILED = "Failed"
    UNKNOWN = "Unknown"
    REFUNDED = "Refunded"


class IPaymentState(ABC):
    """Abstract payment lifecycle state prohibiting all undeclared transitions."""

    @abstractmethod
    def state_name(self) -> PaymentStatus:
        """Return canonical Section 2.5 state name."""

    def is_final(self) -> bool:
        return False

    def hold_funds(self, payment: Payment) -> None:
        raise InvalidPaymentStateTransitionError(self.state_name(), PaymentStatus.FUNDS_HELD)

    def reject(self, payment: Payment, reason: str) -> None:
        raise InvalidPaymentStateTransitionError(self.state_name(), PaymentStatus.REJECTED)

    def send_to_biller(self, payment: Payment) -> None:
        raise InvalidPaymentStateTransitionError(self.state_name(), PaymentStatus.SENT_TO_BILLER)

    def confirm(self, payment: Payment, biller_ref: str) -> None:
        raise InvalidPaymentStateTransitionError(self.state_name(), PaymentStatus.COMPLETED)

    def fail(self, payment: Payment, reason: str) -> None:
        raise InvalidPaymentStateTransitionError(self.state_name(), PaymentStatus.FAILED)

    def timeout(self, payment: Payment) -> None:
        raise InvalidPaymentStateTransitionError(self.state_name(), PaymentStatus.UNKNOWN)

    def refund(self, payment: Payment) -> None:
        raise InvalidPaymentStateTransitionError(self.state_name(), PaymentStatus.REFUNDED)


class InitiatedState(IPaymentState):
    def state_name(self) -> PaymentStatus:
        return PaymentStatus.INITIATED

    def hold_funds(self, payment: Payment) -> None:
        payment._transition_to(FundsHeldState())

    def reject(self, payment: Payment, reason: str) -> None:
        payment.failure_reason = reason
        payment._transition_to(RejectedState())


class FundsHeldState(IPaymentState):
    def state_name(self) -> PaymentStatus:
        return PaymentStatus.FUNDS_HELD

    def send_to_biller(self, payment: Payment) -> None:
        payment._transition_to(SentToBillerState())


class SentToBillerState(IPaymentState):
    def state_name(self) -> PaymentStatus:
        return PaymentStatus.SENT_TO_BILLER

    def confirm(self, payment: Payment, biller_ref: str) -> None:
        payment.biller_reference = biller_ref
        payment._transition_to(CompletedState())

    def fail(self, payment: Payment, reason: str) -> None:
        payment.failure_reason = reason
        payment._transition_to(FailedState())

    def timeout(self, payment: Payment) -> None:
        payment._transition_to(UnknownState())


class UnknownState(IPaymentState):
    """CRITICAL RULE (Section 2.5): Unknown can NEVER transition directly to Refunded."""

    def state_name(self) -> PaymentStatus:
        return PaymentStatus.UNKNOWN

    def confirm(self, payment: Payment, biller_ref: str) -> None:
        payment.biller_reference = biller_ref
        payment._transition_to(CompletedState())

    def fail(self, payment: Payment, reason: str) -> None:
        payment.failure_reason = reason
        payment._transition_to(FailedState())


class FailedState(IPaymentState):
    def state_name(self) -> PaymentStatus:
        return PaymentStatus.FAILED

    def refund(self, payment: Payment) -> None:
        payment._transition_to(RefundedState())


class CompletedState(IPaymentState):
    def state_name(self) -> PaymentStatus:
        return PaymentStatus.COMPLETED

    def is_final(self) -> bool:
        return True


class RejectedState(IPaymentState):
    def state_name(self) -> PaymentStatus:
        return PaymentStatus.REJECTED

    def is_final(self) -> bool:
        return True


class RefundedState(IPaymentState):
    def state_name(self) -> PaymentStatus:
        return PaymentStatus.REFUNDED

    def is_final(self) -> bool:
        return True


_STATE_MAP: dict[PaymentStatus, type[IPaymentState]] = {
    PaymentStatus.INITIATED: InitiatedState,
    PaymentStatus.FUNDS_HELD: FundsHeldState,
    PaymentStatus.REJECTED: RejectedState,
    PaymentStatus.SENT_TO_BILLER: SentToBillerState,
    PaymentStatus.COMPLETED: CompletedState,
    PaymentStatus.FAILED: FailedState,
    PaymentStatus.UNKNOWN: UnknownState,
    PaymentStatus.REFUNDED: RefundedState,
}


def state_from_status(status: str | PaymentStatus) -> IPaymentState:
    """Rehydrate a concrete IPaymentState instance from persisted status."""
    key = status if isinstance(status, PaymentStatus) else PaymentStatus(status)
    return _STATE_MAP[key]()
