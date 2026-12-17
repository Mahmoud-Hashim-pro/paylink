"""ISP-segregated Biller Integration Ports (Dependency Inversion Principle)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.modules.biller_integration.domain.dtos import (
    BillerPaymentRequest,
    BillerPaymentResponse,
    BillInquiryResponse,
    CallbackEvent,
)


class IBillerPaymentPort(ABC):
    """Port implemented by all biller adapters (live REST, SOAP, Async, and Batch CSV)."""

    @abstractmethod
    def pay_bill(self, request: BillerPaymentRequest) -> BillerPaymentResponse:
        """Dispatch a bill payment using the biller's native protocol."""

    @abstractmethod
    def query_status(self, payment_reference: str) -> BillerPaymentResponse:
        """Re-query payment status for Unknown recovery retries (1m/5m/15m)."""


class IBillerInquiryPort(ABC):
    """Segregated inquiry port: omitted by batch-only billers like NetCo (ISP)."""

    @abstractmethod
    def inquire_bill(
        self, customer_inputs: dict[str, str], correlation_id: str = ""
    ) -> BillInquiryResponse:
        """Query live amount due before payment authorization."""


class IBillerSettlementPort(ABC):
    """Port for batch-based billers exporting daily CSV payment batches."""

    @abstractmethod
    def export_daily_csv(self, payments: list[dict[str, str]]) -> str:
        """Generate sanitized CSV batch file for daily settlement upload."""


class IBillerWebhookPort(ABC):
    """Segregated port for async billers verifying signed webhook callbacks (DIP/ISP)."""

    @abstractmethod
    def verify_and_parse_callback(
        self,
        *,
        raw_body: bytes,
        signature: str | None,
        timestamp_header: str | None,
        payload: dict[str, str],
        now_epoch: float | None = None,
    ) -> CallbackEvent:
        """Verify HMAC signature and anti-replay timestamp before accepting webhook."""
