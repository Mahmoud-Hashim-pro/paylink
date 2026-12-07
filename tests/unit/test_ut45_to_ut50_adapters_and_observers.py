"""Suite 1 (Part C): Unit Tests UT-45 to UT-50 — Biller Adapters, Factory, ISP, SOAP, CSV & Retry Command."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from defusedxml.common import EntitiesForbidden
from src.core.exceptions import BillerInquiryNotSupportedError
from src.core.security import compute_hmac_sha256, verify_hmac_sha256
from src.modules.biller_integration.application.factory import BillerAdapterFactory
from src.modules.biller_integration.domain.dtos import BillerOutcome
from src.modules.biller_integration.infrastructure.adapters import (
    AquaCoSoapAdapter,
    ElectroCoAdapter,
    NetCoBatchCsvAdapter,
)
from src.modules.biller_integration.ports.biller_ports import IBillerInquiryPort, IBillerPaymentPort
from src.modules.notifications.domain.observer_command import (
    BilingualTemplateRenderer,
    DeliveryStatus,
    RetryNotificationCommand,
)


def test_ut45_biller_adapter_factory_resolves_configured_adapters() -> None:
    factory = BillerAdapterFactory()
    electro = factory.get_payment_adapter(biller_code="ELECTROCO", api_version="v1")
    aqua = factory.get_payment_adapter(biller_code="AQUACO")
    netco = factory.get_payment_adapter(biller_code="NETCO")
    assert isinstance(electro, ElectroCoAdapter)
    assert isinstance(aqua, AquaCoSoapAdapter)
    assert isinstance(netco, NetCoBatchCsvAdapter)


def test_ut46_hmac_sha256_constant_time_signing_and_tamper_detection() -> None:
    payload = b'{"meter":"123456789","amount_piasters":35000}'
    sig = compute_hmac_sha256("test-secret-key", payload)
    assert verify_hmac_sha256("test-secret-key", payload, sig) is True
    tampered = b'{"meter":"123456789","amount_piasters":35001}'
    assert verify_hmac_sha256("test-secret-key", tampered, sig) is False


def test_ut47_aquaco_soap_adapter_blocks_xxe_attack() -> None:
    xxe_payload = (
        '<?xml version="1.0"?>'
        '<!DOCTYPE foo [ <!ENTITY xxe SYSTEM "file:///etc/passwd"> ]>'
        "<soap:Envelope><soap:Body><Status>&xxe;</Status></soap:Body></soap:Envelope>"
    )
    with pytest.raises(EntitiesForbidden):
        AquaCoSoapAdapter.parse_soap_xml(xxe_payload)


def test_ut48_aquaco_soap_adapter_parses_overpayment_fault_to_refused() -> None:
    fault_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<soap:Envelope xmlns:soap='http://schemas.xmlsoap.org/soap/envelope/'>"
        "<soap:Body><soap:Fault>"
        "<faultcode>ERR_AMOUNT_EXCEEDS_BILL</faultcode>"
        "<faultstring>Paid 400.00 exceeds due 350.00</faultstring>"
        "</soap:Fault></soap:Body></soap:Envelope>"
    )
    resp = AquaCoSoapAdapter.parse_soap_xml(fault_xml)
    assert resp.outcome == BillerOutcome.REFUSED
    assert resp.error_code == "ERR_AMOUNT_EXCEEDS_BILL"
    assert "exceeds" in resp.message


def test_ut49_netco_omits_inquiry_port_isp_and_sanitizes_csv_formulas() -> None:
    adapter = NetCoBatchCsvAdapter()
    assert isinstance(adapter, IBillerPaymentPort)
    assert not isinstance(adapter, IBillerInquiryPort)

    factory = BillerAdapterFactory()
    with pytest.raises(BillerInquiryNotSupportedError):
        factory.get_inquiry_adapter(biller_code="NETCO")

    csv_text = adapter.export_daily_csv(
        [
            {
                "payment_reference": "PAY-001",
                "subscriber_id": "=CMD|' /C calc'!A0",
                "amount_egp": "250.00",
                "service_code": "NETCO_DSL",
            }
        ]
    )
    assert "'=CMD" in csv_text


def test_ut50_retry_notification_command_stops_after_3_retries_undelivered() -> None:
    calls: list[int] = []

    def always_fail() -> None:
        calls.append(1)
        raise RuntimeError("SMS Gateway HTTP 503")

    cmd = RetryNotificationCommand(
        notification_id=uuid.uuid4(),
        send_fn=always_fail,
        max_retries=3,
    )
    assert cmd.max_attempts() == 4
    outcome = cmd.execute()
    assert not outcome.succeeded
    assert outcome.attempts_used == 4
    assert len(calls) == 4
    assert outcome.final_status == DeliveryStatus.UNDELIVERED
    assert "503" in (outcome.last_error or "")

    # Also verify bilingual Arabic template rendering exact decimal
    ar_msg = BilingualTemplateRenderer.render_completed(
        locale="ar-EG",
        biller_name="ElectroCo",
        bill_amount=Decimal("350.00"),
        total_amount=Decimal("352.50"),
        reference_number="PAY-2026-001",
    )
    assert "350.00" in ar_msg and "PAY-2026-001" in ar_msg
