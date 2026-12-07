"""Phase 2 Change Request: ElectroCo API v2 Adapter (Renamed Fields, Integer Piasters & HMAC-SHA256)."""

from __future__ import annotations

import json
from decimal import Decimal

import httpx

from src.core.decimal_utils import quantize_egp
from src.core.exceptions import BillerTimeoutError
from src.core.security import compute_hmac_sha256
from src.modules.biller_integration.domain.dtos import (
    BillerOutcome,
    BillerPaymentRequest,
    BillerPaymentResponse,
    BillInquiryResponse,
)
from src.modules.biller_integration.ports.biller_ports import (
    IBillerInquiryPort,
    IBillerPaymentPort,
)

PIASTERS_PER_EGP = Decimal("100")


def egp_to_piasters(amount_egp: Decimal) -> int:
    """Convert exact Decimal EGP pounds to integer piasters without floating-point arithmetic."""
    quantized = quantize_egp(amount_egp)
    return int((quantized * PIASTERS_PER_EGP).to_integral_exact())


def piasters_to_egp(amount_piasters: int) -> Decimal:
    """Convert integer piasters back to exact 2-decimal EGP Decimal."""
    return quantize_egp(Decimal(amount_piasters) / PIASTERS_PER_EGP)


class ElectroCoV2Adapter(IBillerPaymentPort, IBillerInquiryPort):
    """ElectroCo API v2 adapter isolating renamed JSON keys, piaster integers, and HMAC-SHA256 signatures."""

    def __init__(
        self,
        *,
        base_url: str,
        hmac_secret: str,
        timeout_sec: Decimal = Decimal("10.00"),
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._hmac_secret = hmac_secret
        self._timeout = float(timeout_sec)
        self._client = client

    def _get_client(self) -> httpx.Client:
        return self._client or httpx.Client(timeout=self._timeout)

    def _should_close(self) -> bool:
        return self._client is None

    def _sign_headers(self, payload_bytes: bytes, correlation_id: str = "") -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "X-Signature": compute_hmac_sha256(self._hmac_secret, payload_bytes),
            "X-Correlation-ID": correlation_id,
            "X-API-Version": "v2",
        }

    def build_signed_payment_payload(
        self,
        *,
        payment_reference: str,
        meter_number: str,
        bill_amount: Decimal,
        correlation_id: str = "",
    ) -> tuple[bytes, dict[str, str]]:
        body = {
            "external_tx_id": payment_reference,
            "meter_id": meter_number,
            "amount_piasters": egp_to_piasters(bill_amount),
        }
        raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return raw, self._sign_headers(raw, correlation_id=correlation_id)

    def inquire_bill(
        self, customer_inputs: dict[str, str], correlation_id: str = ""
    ) -> BillInquiryResponse:
        meter_id = customer_inputs["meter_number"]
        sig_payload = f"GET:/v2/inquiries/{meter_id}".encode()
        client = self._get_client()
        try:
            resp = client.get(
                f"{self._base_url}/v2/inquiries/{meter_id}",
                headers=self._sign_headers(sig_payload, correlation_id=correlation_id),
                timeout=self._timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            return BillInquiryResponse(
                biller_code="ELECTROCO",
                customer_reference=str(data.get("meter_id", meter_id)),
                amount_due=piasters_to_egp(int(data["balance_due_piasters"])),
                customer_name=str(data.get("account_holder", "")),
                inquiry_reference=str(data.get("quote_id", f"V2-INQ-{meter_id}")),
            )
        except httpx.TimeoutException as exc:
            raise BillerTimeoutError("ELECTROCO", str(self._timeout)) from exc
        finally:
            if self._should_close():
                client.close()

    def pay_bill(self, request: BillerPaymentRequest) -> BillerPaymentResponse:
        raw_body, headers = self.build_signed_payment_payload(
            payment_reference=request.payment_reference,
            meter_number=request.customer_inputs.get("meter_number", ""),
            bill_amount=request.bill_amount,
            correlation_id=request.correlation_id,
        )
        client = self._get_client()
        try:
            resp = client.post(
                f"{self._base_url}/v2/settlements",
                content=raw_body,
                headers=headers,
                timeout=self._timeout,
            )
            if resp.status_code >= 500:
                return BillerPaymentResponse(
                    outcome=BillerOutcome.TIMEOUT_UNKNOWN,
                    error_code=f"HTTP_{resp.status_code}",
                    message="ElectroCo v2 server error; status unknown.",
                )
            data = resp.json()
            if (
                resp.status_code == 200
                and str(data.get("settlement_state", "")).upper() == "SETTLED"
            ):
                return BillerPaymentResponse(
                    outcome=BillerOutcome.CONFIRMED,
                    biller_reference=str(data.get("receipt_code", "")),
                    message="Paid via ElectroCo API v2 (signed piasters)",
                )
            return BillerPaymentResponse(
                outcome=BillerOutcome.REFUSED,
                error_code=str(data.get("rejection_code", "ELECTROCO_V2_REFUSED")),
                message=str(data.get("rejection_message", "ElectroCo v2 refused payment.")),
            )
        except httpx.TimeoutException:
            return BillerPaymentResponse(
                outcome=BillerOutcome.TIMEOUT_UNKNOWN,
                error_code="BILLER_TIMEOUT",
                message="ElectroCo v2 timed out.",
            )
        except httpx.HTTPError as exc:
            return BillerPaymentResponse(
                outcome=BillerOutcome.TIMEOUT_UNKNOWN,
                error_code="BILLER_UNREACHABLE",
                message=str(exc),
            )
        finally:
            if self._should_close():
                client.close()

    def query_status(self, payment_reference: str) -> BillerPaymentResponse:
        sig_payload = f"GET:/v2/settlements/{payment_reference}".encode()
        client = self._get_client()
        try:
            resp = client.get(
                f"{self._base_url}/v2/settlements/{payment_reference}",
                headers=self._sign_headers(sig_payload),
                timeout=self._timeout,
            )
            if resp.status_code == 404:
                return BillerPaymentResponse(outcome=BillerOutcome.TIMEOUT_UNKNOWN)
            data = resp.json()
            state = str(data.get("settlement_state", "")).upper()
            if state == "SETTLED":
                return BillerPaymentResponse(
                    outcome=BillerOutcome.CONFIRMED,
                    biller_reference=str(data.get("receipt_code", "")),
                )
            if state == "REJECTED":
                return BillerPaymentResponse(
                    outcome=BillerOutcome.REFUSED,
                    error_code=str(data.get("rejection_code", "ELECTROCO_V2_REFUSED")),
                    message=str(data.get("rejection_message", "Refused")),
                )
            return BillerPaymentResponse(outcome=BillerOutcome.TIMEOUT_UNKNOWN)
        except httpx.HTTPError as exc:
            return BillerPaymentResponse(
                outcome=BillerOutcome.TIMEOUT_UNKNOWN,
                error_code="REQUERY_ERROR",
                message=str(exc),
            )
        finally:
            if self._should_close():
                client.close()
