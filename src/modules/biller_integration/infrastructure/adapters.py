"""Pattern #2 (Adapter): ElectroCo v1 (REST), AquaCo (XXE-safe SOAP), TopUpNet (Async), NetCo (CSV)."""

from __future__ import annotations

import csv
import io
import time
from decimal import Decimal
from xml.sax.saxutils import escape as xml_escape

import defusedxml.ElementTree as DefusedET
import httpx

from src.core.decimal_utils import format_egp, quantize_egp
from src.core.exceptions import AuthenticationError, BillerRefusedError, BillerTimeoutError
from src.core.security import verify_hmac_sha256
from src.modules.biller_integration.domain.dtos import (
    BillerOutcome,
    BillerPaymentRequest,
    BillerPaymentResponse,
    BillInquiryResponse,
    CallbackEvent,
    sanitize_csv_cell,
)
from src.modules.biller_integration.ports.biller_ports import (
    IBillerInquiryPort,
    IBillerPaymentPort,
    IBillerSettlementPort,
    IBillerWebhookPort,
)


class ElectroCoAdapter(IBillerPaymentPort, IBillerInquiryPort):
    """REST/JSON v1 adapter for ElectroCo electricity bills (amounts in EGP pounds)."""

    def __init__(
        self,
        *,
        base_url: str,
        timeout_sec: Decimal = Decimal("10.00"),
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = float(timeout_sec)
        self._client = client

    def _get_client(self) -> httpx.Client:
        return self._client or httpx.Client(timeout=self._timeout)

    def _should_close(self) -> bool:
        return self._client is None

    def inquire_bill(
        self, customer_inputs: dict[str, str], correlation_id: str = ""
    ) -> BillInquiryResponse:
        meter = customer_inputs["meter_number"]
        client = self._get_client()
        try:
            resp = client.get(
                f"{self._base_url}/v1/bills/{meter}",
                headers={"X-Correlation-ID": correlation_id},
                timeout=self._timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            return BillInquiryResponse(
                biller_code="ELECTROCO",
                customer_reference=meter,
                amount_due=quantize_egp(str(data["amount_due"])),
                customer_name=str(data.get("customer_name", "")),
                inquiry_reference=str(data.get("inquiry_ref", f"INQ-{meter}")),
            )
        except httpx.TimeoutException as exc:
            raise BillerTimeoutError("ELECTROCO", str(self._timeout)) from exc
        finally:
            if self._should_close():
                client.close()

    def pay_bill(self, request: BillerPaymentRequest) -> BillerPaymentResponse:
        client = self._get_client()
        try:
            resp = client.post(
                f"{self._base_url}/v1/payments",
                json={
                    "payment_reference": request.payment_reference,
                    "meter_number": request.customer_inputs.get("meter_number", ""),
                    "amount_egp": format_egp(request.bill_amount),
                },
                headers={"X-Correlation-ID": request.correlation_id},
                timeout=self._timeout,
            )
            if resp.status_code >= 500:
                return BillerPaymentResponse(
                    outcome=BillerOutcome.TIMEOUT_UNKNOWN,
                    error_code=f"HTTP_{resp.status_code}",
                    message="ElectroCo returned server error; status unknown.",
                )
            data = resp.json()
            if resp.status_code == 200 and data.get("status") == "PAID":
                return BillerPaymentResponse(
                    outcome=BillerOutcome.CONFIRMED,
                    biller_reference=str(data.get("biller_reference", "")),
                    message="Paid via ElectroCo v1",
                )
            return BillerPaymentResponse(
                outcome=BillerOutcome.REFUSED,
                error_code=str(data.get("error_code", "BILLER_REFUSED")),
                message=str(data.get("message", "ElectroCo refused payment.")),
            )
        except httpx.TimeoutException:
            return BillerPaymentResponse(
                outcome=BillerOutcome.TIMEOUT_UNKNOWN,
                error_code="BILLER_TIMEOUT",
                message="ElectroCo timed out (>10s).",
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
        client = self._get_client()
        try:
            resp = client.get(
                f"{self._base_url}/v1/payments/{payment_reference}",
                timeout=self._timeout,
            )
            if resp.status_code == 404:
                return BillerPaymentResponse(
                    outcome=BillerOutcome.TIMEOUT_UNKNOWN,
                    error_code="NOT_FOUND_YET",
                    message="Payment not yet confirmed at ElectroCo.",
                )
            data = resp.json()
            status = str(data.get("status", "")).upper()
            if status == "PAID":
                return BillerPaymentResponse(
                    outcome=BillerOutcome.CONFIRMED,
                    biller_reference=str(data.get("biller_reference", "")),
                )
            if status == "REFUSED":
                return BillerPaymentResponse(
                    outcome=BillerOutcome.REFUSED,
                    error_code=str(data.get("error_code", "BILLER_REFUSED")),
                    message=str(data.get("message", "Refused")),
                )
            return BillerPaymentResponse(
                outcome=BillerOutcome.TIMEOUT_UNKNOWN, message="Still pending"
            )
        except httpx.HTTPError as exc:
            return BillerPaymentResponse(
                outcome=BillerOutcome.TIMEOUT_UNKNOWN,
                error_code="REQUERY_ERROR",
                message=str(exc),
            )
        finally:
            if self._should_close():
                client.close()


class AquaCoSoapAdapter(IBillerPaymentPort, IBillerInquiryPort):
    """SOAP/XML adapter for AquaCo water bills using defusedxml to block XXE attacks (ST-21)."""

    def __init__(
        self,
        *,
        endpoint_url: str,
        timeout_sec: Decimal = Decimal("10.00"),
        client: httpx.Client | None = None,
    ) -> None:
        self._endpoint_url = endpoint_url.rstrip("/")
        self._timeout = float(timeout_sec)
        self._client = client

    def _get_client(self) -> httpx.Client:
        return self._client or httpx.Client(timeout=self._timeout)

    def _should_close(self) -> bool:
        return self._client is None

    @staticmethod
    def parse_soap_xml(xml_text: str) -> BillerPaymentResponse:
        """Safely parse AquaCo SOAP XML using defusedxml (blocks external entities / DTD / XXE)."""
        root = DefusedET.fromstring(xml_text)

        fault_code_el = root.find(".//faultcode")
        fault_str_el = root.find(".//faultstring")
        if fault_code_el is not None:
            return BillerPaymentResponse(
                outcome=BillerOutcome.REFUSED,
                error_code=(fault_code_el.text or "SOAP_FAULT").strip(),
                message=(fault_str_el.text or "AquaCo SOAP refusal").strip()
                if fault_str_el is not None
                else "AquaCo SOAP refusal",
            )

        status_el = root.find(".//Status")
        ref_el = root.find(".//ReceiptId")
        status_text = (status_el.text or "").strip().upper() if status_el is not None else ""
        if status_text == "PAID":
            return BillerPaymentResponse(
                outcome=BillerOutcome.CONFIRMED,
                biller_reference=(ref_el.text or "").strip() if ref_el is not None else "",
                message="Paid via AquaCo SOAP",
            )
        if status_text == "REFUSED":
            err_el = root.find(".//ErrorCode")
            msg_el = root.find(".//ErrorMessage")
            return BillerPaymentResponse(
                outcome=BillerOutcome.REFUSED,
                error_code=(err_el.text or "AQUACO_REFUSED").strip()
                if err_el is not None
                else "AQUACO_REFUSED",
                message=(msg_el.text or "AquaCo refused payment").strip()
                if msg_el is not None
                else "AquaCo refused payment",
            )
        return BillerPaymentResponse(
            outcome=BillerOutcome.TIMEOUT_UNKNOWN, message="Unknown SOAP state"
        )

    def inquire_bill(
        self, customer_inputs: dict[str, str], correlation_id: str = ""
    ) -> BillInquiryResponse:
        account_no = xml_escape(customer_inputs["account_number"])
        soap_body = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<soap:Envelope xmlns:soap='http://schemas.xmlsoap.org/soap/envelope/'>"
            "<soap:Body>"
            f"<InquireWaterBill><AccountNo>{account_no}</AccountNo></InquireWaterBill>"
            "</soap:Body></soap:Envelope>"
        )
        client = self._get_client()
        try:
            resp = client.post(
                self._endpoint_url,
                content=soap_body.encode("utf-8"),
                headers={
                    "Content-Type": "application/xml",
                    "SOAPAction": "InquireWaterBill",
                    "X-Correlation-ID": correlation_id,
                },
                timeout=self._timeout,
            )
            root = DefusedET.fromstring(resp.text)
            fault_code = root.find(".//faultcode")
            if fault_code is not None:
                fault_msg = root.find(".//faultstring")
                raise BillerRefusedError(
                    "AQUACO",
                    (fault_code.text or "SOAP_FAULT").strip(),
                    (fault_msg.text or "AquaCo inquiry failed").strip()
                    if fault_msg is not None
                    else "AquaCo inquiry failed",
                )
            due_el = root.find(".//AmountDue")
            name_el = root.find(".//SubscriberName")
            ref_el = root.find(".//InquiryId")
            return BillInquiryResponse(
                biller_code="AQUACO",
                customer_reference=customer_inputs["account_number"],
                amount_due=quantize_egp(
                    (due_el.text or "0.00").strip() if due_el is not None else "0.00"
                ),
                customer_name=(name_el.text or "").strip() if name_el is not None else "",
                inquiry_reference=(ref_el.text or "").strip() if ref_el is not None else "",
            )
        except httpx.TimeoutException as exc:
            raise BillerTimeoutError("AQUACO", str(self._timeout)) from exc
        finally:
            if self._should_close():
                client.close()

    def pay_bill(self, request: BillerPaymentRequest) -> BillerPaymentResponse:
        acct = xml_escape(request.customer_inputs.get("account_number", ""))
        ref = xml_escape(request.payment_reference)
        amt = format_egp(request.bill_amount)
        soap_body = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<soap:Envelope xmlns:soap='http://schemas.xmlsoap.org/soap/envelope/'>"
            "<soap:Body>"
            f"<PayWaterBill><ExternalRef>{ref}</ExternalRef><AccountNo>{acct}</AccountNo>"
            f"<Amount>{amt}</Amount></PayWaterBill>"
            "</soap:Body></soap:Envelope>"
        )
        client = self._get_client()
        try:
            resp = client.post(
                self._endpoint_url,
                content=soap_body.encode("utf-8"),
                headers={
                    "Content-Type": "application/xml",
                    "SOAPAction": "PayWaterBill",
                    "X-Correlation-ID": request.correlation_id,
                },
                timeout=self._timeout,
            )
            if (
                resp.status_code >= 500
                and "<soap:Fault>" not in resp.text
                and "<faultcode>" not in resp.text
            ):
                return BillerPaymentResponse(
                    outcome=BillerOutcome.TIMEOUT_UNKNOWN,
                    error_code=f"HTTP_{resp.status_code}",
                    message="AquaCo server unavailable.",
                )
            return self.parse_soap_xml(resp.text)
        except httpx.TimeoutException:
            return BillerPaymentResponse(
                outcome=BillerOutcome.TIMEOUT_UNKNOWN,
                error_code="BILLER_TIMEOUT",
                message="AquaCo SOAP timed out.",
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
        ref = xml_escape(payment_reference)
        soap_body = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<soap:Envelope xmlns:soap='http://schemas.xmlsoap.org/soap/envelope/'>"
            "<soap:Body>"
            f"<QueryWaterPayment><ExternalRef>{ref}</ExternalRef></QueryWaterPayment>"
            "</soap:Body></soap:Envelope>"
        )
        client = self._get_client()
        try:
            resp = client.post(
                self._endpoint_url,
                content=soap_body.encode("utf-8"),
                headers={"Content-Type": "application/xml", "SOAPAction": "QueryWaterPayment"},
                timeout=self._timeout,
            )
            return self.parse_soap_xml(resp.text)
        except httpx.HTTPError as exc:
            return BillerPaymentResponse(
                outcome=BillerOutcome.TIMEOUT_UNKNOWN,
                error_code="REQUERY_ERROR",
                message=str(exc),
            )
        finally:
            if self._should_close():
                client.close()


class TopUpNetAsyncAdapter(IBillerPaymentPort, IBillerInquiryPort, IBillerWebhookPort):
    """Asynchronous REST/JSON adapter for TopUpNet mobile top-ups + signed HMAC webhook parser."""

    def __init__(
        self,
        *,
        base_url: str,
        webhook_secret: str,
        replay_window_sec: int = 300,
        timeout_sec: Decimal = Decimal("10.00"),
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._webhook_secret = webhook_secret
        self._replay_window_sec = replay_window_sec
        self._timeout = float(timeout_sec)
        self._client = client

    def _get_client(self) -> httpx.Client:
        return self._client or httpx.Client(timeout=self._timeout)

    def _should_close(self) -> bool:
        return self._client is None

    def inquire_bill(
        self, customer_inputs: dict[str, str], correlation_id: str = ""
    ) -> BillInquiryResponse:
        phone = customer_inputs["phone_number"]
        client = self._get_client()
        try:
            resp = client.post(
                f"{self._base_url}/inquire",
                json={"phone_number": phone},
                headers={"X-Correlation-ID": correlation_id},
                timeout=self._timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            return BillInquiryResponse(
                biller_code="TOPUPNET",
                customer_reference=phone,
                amount_due=quantize_egp(str(data.get("suggested_amount", "50.00"))),
                customer_name=str(data.get("subscriber_name", "Mobile Subscriber")),
                inquiry_reference=str(data.get("inquiry_ref", f"TOPINQ-{phone[-4:]}")),
            )
        except httpx.TimeoutException as exc:
            raise BillerTimeoutError("TOPUPNET", str(self._timeout)) from exc
        finally:
            if self._should_close():
                client.close()

    def pay_bill(self, request: BillerPaymentRequest) -> BillerPaymentResponse:
        client = self._get_client()
        try:
            resp = client.post(
                f"{self._base_url}/topups",
                json={
                    "payment_reference": request.payment_reference,
                    "phone_number": request.customer_inputs.get("phone_number", ""),
                    "amount_egp": format_egp(request.bill_amount),
                },
                headers={"X-Correlation-ID": request.correlation_id},
                timeout=self._timeout,
            )
            if resp.status_code in (200, 202):
                data = resp.json()
                status = str(data.get("status", "accepted")).lower()
                if status == "accepted":
                    return BillerPaymentResponse(
                        outcome=BillerOutcome.ACCEPTED_ASYNC,
                        biller_reference=str(data.get("biller_reference", "")),
                        message="TopUpNet accepted async request; awaiting webhook callback.",
                    )
                if status == "success":
                    return BillerPaymentResponse(
                        outcome=BillerOutcome.CONFIRMED,
                        biller_reference=str(data.get("biller_reference", "")),
                    )
                return BillerPaymentResponse(
                    outcome=BillerOutcome.REFUSED,
                    error_code=str(data.get("error_code", "TOPUP_REFUSED")),
                    message=str(data.get("message", "TopUpNet refused.")),
                )
            return BillerPaymentResponse(
                outcome=BillerOutcome.TIMEOUT_UNKNOWN,
                error_code=f"HTTP_{resp.status_code}",
                message="Unexpected TopUpNet response.",
            )
        except httpx.TimeoutException:
            return BillerPaymentResponse(
                outcome=BillerOutcome.TIMEOUT_UNKNOWN,
                error_code="BILLER_TIMEOUT",
                message="TopUpNet timed out.",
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
        client = self._get_client()
        try:
            resp = client.get(
                f"{self._base_url}/topups/{payment_reference}",
                timeout=self._timeout,
            )
            if resp.status_code == 404:
                return BillerPaymentResponse(outcome=BillerOutcome.TIMEOUT_UNKNOWN)
            data = resp.json()
            status = str(data.get("status", "")).lower()
            if status == "success":
                return BillerPaymentResponse(
                    outcome=BillerOutcome.CONFIRMED,
                    biller_reference=str(data.get("biller_reference", "")),
                )
            if status == "failed":
                return BillerPaymentResponse(
                    outcome=BillerOutcome.REFUSED,
                    error_code=str(data.get("error_code", "TOPUP_FAILED")),
                    message=str(data.get("reason", "TopUpNet failed")),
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

    def verify_and_parse_callback(
        self,
        *,
        raw_body: bytes,
        signature: str | None,
        timestamp_header: str | None,
        payload: dict[str, str],
        now_epoch: float | None = None,
    ) -> CallbackEvent:
        """Verify HMAC-SHA256 signature and anti-replay timestamp before accepting webhook."""
        if not signature or not verify_hmac_sha256(self._webhook_secret, raw_body, signature):
            raise AuthenticationError(
                "INVALID_WEBHOOK_SIGNATURE", "Webhook HMAC signature invalid."
            )

        if timestamp_header is not None:
            try:
                ts = float(timestamp_header)
            except ValueError as exc:
                raise AuthenticationError(
                    "INVALID_WEBHOOK_TIMESTAMP", "Invalid timestamp header."
                ) from exc
            current = now_epoch if now_epoch is not None else time.time()
            if abs(current - ts) > self._replay_window_sec:
                raise AuthenticationError(
                    "STALE_WEBHOOK_TIMESTAMP",
                    "Webhook timestamp outside permitted replay window.",
                )

        return CallbackEvent(
            payment_reference=str(payload["payment_reference"]),
            biller_reference=str(payload.get("biller_reference", "")),
            status=str(payload["status"]).lower(),
            reason=str(payload.get("reason", "")),
        )


class NetCoBatchCsvAdapter(IBillerPaymentPort, IBillerSettlementPort):
    """Batch CSV adapter for NetCo internet bills (intentionally omits IBillerInquiryPort per ISP)."""

    def pay_bill(self, request: BillerPaymentRequest) -> BillerPaymentResponse:
        return BillerPaymentResponse(
            outcome=BillerOutcome.PENDING_BATCH,
            biller_reference=f"NETCO-BATCH-{request.payment_reference}",
            message="Queued for NetCo daily batch CSV export.",
        )

    def query_status(self, payment_reference: str) -> BillerPaymentResponse:
        return BillerPaymentResponse(
            outcome=BillerOutcome.TIMEOUT_UNKNOWN,
            message=f"NetCo payment {payment_reference} awaits next-morning batch result file.",
        )

    def export_daily_csv(self, payments: list[dict[str, str]]) -> str:
        """Export pending NetCo payments to CSV with OWASP formula-injection neutralization (ST-22)."""
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(["payment_reference", "subscriber_id", "amount_egp", "service_code"])
        for row in payments:
            writer.writerow(
                [
                    sanitize_csv_cell(row.get("payment_reference", "")),
                    sanitize_csv_cell(row.get("subscriber_id", "")),
                    sanitize_csv_cell(row.get("amount_egp", "0.00")),
                    sanitize_csv_cell(row.get("service_code", "NETCO_DSL")),
                ]
            )
        return buf.getvalue()
