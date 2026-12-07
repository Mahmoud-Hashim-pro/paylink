"""Typed domain and application exception hierarchy (zero framework imports)."""

from __future__ import annotations

from typing import Any


class PayLinkError(Exception):
    """Base error with machine-readable code and HTTP status mapping."""

    def __init__(
        self,
        code: str,
        message: str,
        http_status: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.details = details or {}


class InvalidPaymentStateTransitionError(PayLinkError):
    """Raised whenever an illegal Section 2.5 FSM transition is attempted."""

    def __init__(self, from_state: str, to_state: str, message: str | None = None) -> None:
        super().__init__(
            code="INVALID_STATE_TRANSITION",
            message=message or f"Illegal payment state transition: {from_state} -> {to_state}",
            http_status=409,
            details={"from_state": from_state, "to_state": to_state},
        )


class InsufficientFundsError(PayLinkError):
    """Raised when wallet available balance is below total_amount."""

    def __init__(self, message: str = "Insufficient available wallet balance.") -> None:
        super().__init__(code="INSUFFICIENT_FUNDS", message=message, http_status=422)


class FraudCheckRejectedError(PayLinkError):
    """Raised when a FraudCheckHandler rejects a payment request."""

    def __init__(
        self,
        code: str,
        message: str,
        http_status: int = 422,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code=code, message=message, http_status=http_status, details=details)


class DuplicateResourceError(PayLinkError):
    def __init__(
        self, code: str = "ACCOUNT_ALREADY_EXISTS", message: str = "Resource already exists."
    ) -> None:
        super().__init__(code=code, message=message, http_status=409)


class IdempotencyConflictError(PayLinkError):
    def __init__(
        self,
        code: str = "IDEMPOTENCY_KEY_PAYLOAD_MISMATCH",
        message: str = "Idempotency-Key was previously used with a different request payload.",
    ) -> None:
        super().__init__(code=code, message=message, http_status=409)


class BillerDisabledError(PayLinkError):
    def __init__(self, biller_code: str) -> None:
        super().__init__(
            code="BILLER_DISABLED",
            message=f"Biller '{biller_code}' is currently disabled.",
            http_status=422,
            details={"biller_code": biller_code},
        )


class BillerNotFoundError(PayLinkError):
    def __init__(self, biller_code: str) -> None:
        super().__init__(
            code="BILLER_NOT_FOUND",
            message=f"Biller '{biller_code}' was not found.",
            http_status=404,
            details={"biller_code": biller_code},
        )


class BillerInquiryNotSupportedError(PayLinkError):
    def __init__(self, biller_code: str) -> None:
        super().__init__(
            code="LIVE_INQUIRY_NOT_SUPPORTED",
            message=f"Biller '{biller_code}' operates in batch CSV mode and does not support live inquiry.",
            http_status=422,
            details={"biller_code": biller_code},
        )


class BillerTimeoutError(PayLinkError):
    def __init__(self, biller_code: str, timeout_sec: str = "10.00") -> None:
        super().__init__(
            code="BILLER_TIMEOUT",
            message=f"Biller '{biller_code}' did not respond within {timeout_sec}s.",
            http_status=504,
            details={"biller_code": biller_code},
        )


class BillerRefusedError(PayLinkError):
    def __init__(self, biller_code: str, error_code: str, reason: str) -> None:
        super().__init__(
            code=error_code,
            message=reason,
            http_status=422,
            details={"biller_code": biller_code, "biller_error_code": error_code},
        )


class AuthenticationError(PayLinkError):
    def __init__(
        self, code: str = "UNAUTHORIZED", message: str = "Authentication required."
    ) -> None:
        super().__init__(code=code, message=message, http_status=401)


class AuthorizationError(PayLinkError):
    def __init__(self, code: str = "FORBIDDEN", message: str = "Insufficient permissions.") -> None:
        super().__init__(code=code, message=message, http_status=403)


class NotFoundError(PayLinkError):
    def __init__(
        self, code: str = "NOT_FOUND", message: str = "Requested resource not found."
    ) -> None:
        super().__init__(code=code, message=message, http_status=404)


class ValidationDomainError(PayLinkError):
    def __init__(self, code: str = "VALIDATION_ERROR", message: str = "Invalid input.") -> None:
        super().__init__(code=code, message=message, http_status=422)
