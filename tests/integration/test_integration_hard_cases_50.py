"""Suite 3: All 50 Integration, Concurrency & 8 Hard-Cases Tests (IT-01 to IT-50)."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from src.core.security import compute_hmac_sha256
from src.infrastructure.database import get_session_factory
from src.infrastructure.models import (
    AuditLogModel,
    LedgerEntryModel,
    NotificationModel,
    PaymentHoldModel,
    PaymentModel,
    PaymentStateTransitionModel,
    ReconciliationDiscrepancyModel,
    UserModel,
)
from src.modules.biller_integration.application.factory import BillerAdapterFactory
from src.modules.biller_integration.domain.dtos import (
    BillerOutcome,
    BillerPaymentRequest,
    BillerPaymentResponse,
)
from src.modules.biller_integration.ports.biller_ports import IBillerPaymentPort

from tests.conftest import auth_headers, login_as, register_and_login_customer

ADMIN_PHONE = "+201000000001"
ADMIN_PASS = "PayLinkAdmin#2026"
SUPPORT_PHONE = "+201000000002"
SUPPORT_PASS = "PayLinkSupport#2026"
AGENT_PHONE = "+201000000003"
AGENT_PASS = "PayLinkAgent#2026"
WEBHOOK_SECRET = "topupnet-dev-webhook-signing-key"


def _signed_topup_callback(
    client: TestClient, ref: str, status: str = "success", bref: str = "TOP-CB-1"
) -> httpx.Response:
    payload = {
        "payment_reference": ref,
        "biller_reference": bref,
        "status": status,
        "reason": "provider failed" if status != "success" else "",
    }
    raw = json.dumps(payload).encode("utf-8")
    sig = compute_hmac_sha256(WEBHOOK_SECRET, raw)
    return client.post(
        "/api/v1/callbacks/topupnet",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Signature": sig,
            "X-Timestamp": str(int(time.time())),
        },
    )


def _trigger_unknown_payment(
    client: TestClient, mock_billers_url: str, sara: dict, idem_key: str
) -> dict:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    client.put(
        "/api/v1/admin/config/business-rules",
        headers=auth_headers(admin["access_token"]),
        json={"rules": {"live_biller_timeout_sec": "0.35"}, "reason": "Fast timeout test"},
    )
    httpx.post(f"{mock_billers_url}/mock/faults", json={"electroco_delay_sec": 1.0}, timeout=2.0)
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": idem_key}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    httpx.post(f"{mock_billers_url}/mock/faults", json={"electroco_delay_sec": 0.0}, timeout=2.0)
    assert resp.status_code == 202
    assert resp.json()["status"] == "Unknown"
    return resp.json()


# ---------------------------------------------------------------------------
# Hard Case #1: Idempotency (IT-01..IT-02)
# ---------------------------------------------------------------------------


def test_it01_hard_case_1_duplicate_idempotency_single_charge(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="1000.00")
    hdr = auth_headers(sara["access_token"], **{"Idempotency-Key": "hc1-dup"})
    body = {
        "biller_code": "ELECTROCO",
        "bill_amount": "350.00",
        "customer_inputs": {"meter_number": "123456789"},
    }
    r1 = client.post("/api/v1/payments", headers=hdr, json=body)
    r2 = client.post("/api/v1/payments", headers=hdr, json=body)
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["reference_number"] == r2.json()["reference_number"]
    w = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}", headers=auth_headers(sara["access_token"])
    ).json()
    assert w["available_balance"] == "647.50"


def test_it02_hard_case_1_10_concurrent_threads_same_idempotency_key(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="1000.00")
    hdr = auth_headers(sara["access_token"], **{"Idempotency-Key": "hc1-10-threads"})
    body = {
        "biller_code": "ELECTROCO",
        "bill_amount": "100.00",
        "customer_inputs": {"meter_number": "123456789"},
    }

    def call_once(_i: int) -> int:
        return client.post("/api/v1/payments", headers=hdr, json=body).status_code

    with ThreadPoolExecutor(max_workers=10) as ex:
        codes = list(ex.map(call_once, range(10)))
    assert all(c in (200, 409) for c in codes)
    with get_session_factory()() as db:
        count = db.scalar(
            select(func.count(PaymentModel.id)).where(
                PaymentModel.idempotency_key == "hc1-10-threads"
            )
        )
        assert count == 1
    w = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}", headers=auth_headers(sara["access_token"])
    ).json()
    assert w["available_balance"] == "897.50"


# ---------------------------------------------------------------------------
# Hard Case #2: Biller Timeout -> Unknown -> Retries (IT-03..IT-06)
# ---------------------------------------------------------------------------


def test_it03_hard_case_2_electroco_timeout_unknown_funds_stay_held(
    client: TestClient, mock_billers_url: str
) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = _trigger_unknown_payment(client, mock_billers_url, sara, "hc2-timeout")
    assert p["wallet_available_balance"] == "147.50"
    assert p["wallet_held_balance"] == "352.50"


def test_it04_hard_case_2_requery_resolves_unknown_to_completed(
    client: TestClient, mock_billers_url: str
) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    p = _trigger_unknown_payment(client, mock_billers_url, sara, "hc2-retry-ok")
    time.sleep(0.8)  # Mock ElectroCo finished recording PAID after its 1.0s delay
    rq = client.post(
        f"/api/v1/admin/payments/{p['reference_number']}/requery",
        headers=auth_headers(admin["access_token"]),
    )
    assert rq.status_code == 200
    assert rq.json()["status"] == "Completed"
    assert rq.json()["retry_count"] == 1
    w = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}", headers=auth_headers(sara["access_token"])
    ).json()
    assert w["held_balance"] == "0.00" and w["available_balance"] == "147.50"


def test_it05_hard_case_2_requery_learns_refusal_releases_hold(
    client: TestClient, mock_billers_url: str
) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    client.put(
        "/api/v1/admin/config/business-rules",
        headers=auth_headers(admin["access_token"]),
        json={"rules": {"live_biller_timeout_sec": "0.35"}},
    )
    httpx.post(
        f"{mock_billers_url}/mock/faults",
        json={"electroco_delay_sec": 0.9, "electroco_refuse": True},
        timeout=2.0,
    )
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "hc2-retry-refuse"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    assert p["status"] == "Unknown"
    time.sleep(0.8)
    httpx.post(f"{mock_billers_url}/mock/faults", json={"electroco_delay_sec": 0.0}, timeout=2.0)
    rq = client.post(
        f"/api/v1/admin/payments/{p['reference_number']}/requery",
        headers=auth_headers(admin["access_token"]),
    )
    assert rq.json()["status"] == "Refunded"
    w = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}", headers=auth_headers(sara["access_token"])
    ).json()
    assert w["available_balance"] == "500.00" and w["held_balance"] == "0.00"


def test_it06_hard_case_2_3_retries_exhausted_remains_unknown(
    client: TestClient, mock_billers_url: str
) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    p = _trigger_unknown_payment(client, mock_billers_url, sara, "hc2-3-retries")
    httpx.post(f"{mock_billers_url}/mock/faults", json={"electroco_down": True}, timeout=2.0)
    for expected in (1, 2, 3, 3):
        rq = client.post(
            f"/api/v1/admin/payments/{p['reference_number']}/requery",
            headers=auth_headers(admin["access_token"]),
        ).json()
        assert rq["status"] == "Unknown"
        assert rq["retry_count"] == expected


# ---------------------------------------------------------------------------
# Hard Case #3: AquaCo SOAP Refusal & Notifications (IT-07..IT-08)
# ---------------------------------------------------------------------------


def test_it07_hard_case_3_aquaco_soap_overpayment_fault_refunds_hold(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "hc3-aqua"}),
        json={
            "biller_code": "AQUACO",
            "bill_amount": "350.00",
            "customer_inputs": {"account_number": "WATER-001"},
        },
    )
    assert resp.status_code == 422
    assert resp.json()["status"] == "Refunded"
    assert "exceeds" in resp.json()["failure_reason"].lower()
    assert resp.json()["wallet_available_balance"] == "500.00"
    assert resp.json()["wallet_held_balance"] == "0.00"


def test_it08_hard_case_3_aquaco_refusal_sends_sms_and_push_with_reason(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "hc3-notif"}),
        json={
            "biller_code": "AQUACO",
            "bill_amount": "350.00",
            "customer_inputs": {"account_number": "WATER-001"},
        },
    ).json()
    with get_session_factory()() as db:
        notifs = list(
            db.scalars(
                select(NotificationModel).where(
                    NotificationModel.payment_id == uuid.UUID(p["payment_id"])
                )
            )
        )
    channels = {n.channel for n in notifs}
    assert {"SMS", "PUSH"}.issubset(channels)
    assert all("exceeds" in n.rendered_message.lower() for n in notifs)


# ---------------------------------------------------------------------------
# Hard Case #4: Concurrency & Double-Spend Prevention (IT-09..IT-10)
# ---------------------------------------------------------------------------


def test_it09_hard_case_4_two_simultaneous_payments_only_one_succeeds(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="400.00")

    def fire(idx: int) -> int:
        return client.post(
            "/api/v1/payments",
            headers=auth_headers(sara["access_token"], **{"Idempotency-Key": f"hc4-two-{idx}"}),
            json={
                "biller_code": "ELECTROCO",
                "bill_amount": "350.00",
                "customer_inputs": {"meter_number": "123456789"},
            },
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as ex:
        codes = sorted(ex.map(fire, [1, 2]))
    assert codes == [200, 422]
    w = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}", headers=auth_headers(sara["access_token"])
    ).json()
    assert w["available_balance"] == "47.50"


def test_it10_hard_case_4_100_thread_race_zero_negative_balance(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    # Raise velocity cap so all 100 threads genuinely contest the wallet lock & balance invariant!
    client.put(
        "/api/v1/admin/config/business-rules",
        headers=auth_headers(admin["access_token"]),
        json={"rules": {"velocity_max_count": "200"}},
    )
    sara = register_and_login_customer(client, topup_amount="400.00")

    def fire(idx: int) -> int:
        return client.post(
            "/api/v1/payments",
            headers=auth_headers(sara["access_token"], **{"Idempotency-Key": f"hc4-race-{idx}"}),
            json={
                "biller_code": "ELECTROCO",
                "bill_amount": "350.00",
                "customer_inputs": {"meter_number": "123456789"},
            },
        ).status_code

    with ThreadPoolExecutor(max_workers=20) as ex:
        codes = list(ex.map(fire, range(100)))
    assert codes.count(200) == 1
    assert codes.count(422) == 99
    w = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}", headers=auth_headers(sara["access_token"])
    ).json()
    assert Decimal(w["available_balance"]) == Decimal("47.50")


# ---------------------------------------------------------------------------
# Hard Case #5: SMS Outage Isolation & 3 Retries (IT-11..IT-13)
# ---------------------------------------------------------------------------


def test_it11_hard_case_5_sms_503_payment_still_completes(
    client: TestClient, mock_billers_url: str
) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    httpx.post(f"{mock_billers_url}/mock/faults", json={"sms_down": True}, timeout=2.0)
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "hc5-sms-down"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "Completed"


def test_it12_hard_case_5_sms_retried_3_times_marked_undelivered(
    client: TestClient, mock_billers_url: str
) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    httpx.post(f"{mock_billers_url}/mock/faults", json={"sms_down": True}, timeout=2.0)
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "hc5-retry"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    with get_session_factory()() as db:
        sms = db.scalar(
            select(NotificationModel).where(
                NotificationModel.payment_id == uuid.UUID(p["payment_id"]),
                NotificationModel.channel == "SMS",
            )
        )
    assert sms is not None
    assert sms.attempt_count == 4
    assert sms.delivery_status == "UNDELIVERED"


def test_it13_hard_case_5_sms_outage_does_not_block_push(
    client: TestClient, mock_billers_url: str
) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    httpx.post(
        f"{mock_billers_url}/mock/faults", json={"sms_down": True, "push_down": False}, timeout=2.0
    )
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "hc5-push-ok"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    with get_session_factory()() as db:
        push = db.scalar(
            select(NotificationModel).where(
                NotificationModel.payment_id == uuid.UUID(p["payment_id"]),
                NotificationModel.channel == "PUSH",
            )
        )
    assert push is not None and push.delivery_status == "SENT"


# ---------------------------------------------------------------------------
# Hard Case #6: TopUpNet Duplicate/Concurrent/Failed Webhooks (IT-14..IT-16)
# ---------------------------------------------------------------------------


def test_it14_hard_case_6_duplicate_topupnet_callback_ignored_and_logged(
    client: TestClient,
) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "hc6-dup"}),
        json={
            "biller_code": "TOPUPNET",
            "bill_amount": "100.00",
            "customer_inputs": {"phone_number": "+201012345678"},
        },
    ).json()
    r1 = _signed_topup_callback(client, p["reference_number"], "success")
    r2 = _signed_topup_callback(client, p["reference_number"], "success")
    assert r1.json()["status"] == "PROCESSED"
    assert r2.json()["status"] == "IGNORED_DUPLICATE"
    w = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}", headers=auth_headers(sara["access_token"])
    ).json()
    assert w["available_balance"] == "398.50" and w["held_balance"] == "0.00"


def test_it15_hard_case_6_5_concurrent_topupnet_webhooks_single_capture(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "hc6-conc"}),
        json={
            "biller_code": "TOPUPNET",
            "bill_amount": "100.00",
            "customer_inputs": {"phone_number": "+201012345678"},
        },
    ).json()
    with ThreadPoolExecutor(max_workers=5) as ex:
        resps = list(
            ex.map(
                lambda _i: _signed_topup_callback(
                    client, p["reference_number"], "success"
                ).status_code,
                range(5),
            )
        )
    assert all(c == 200 for c in resps)
    with get_session_factory()() as db:
        caps = db.scalar(
            select(func.count(LedgerEntryModel.id)).where(
                LedgerEntryModel.reference_id == p["reference_number"],
                LedgerEntryModel.entry_type == "CAPTURE_HOLD",
            )
        )
        assert caps == 1


def test_it16_hard_case_6_topupnet_failed_callback_refunds_hold(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "hc6-fail"}),
        json={
            "biller_code": "TOPUPNET",
            "bill_amount": "100.00",
            "customer_inputs": {"phone_number": "+201012345678"},
        },
    ).json()
    cb = _signed_topup_callback(client, p["reference_number"], "failed")
    assert cb.json()["payment_status"] == "Refunded"
    w = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}", headers=auth_headers(sara["access_token"])
    ).json()
    assert w["available_balance"] == "500.00" and w["held_balance"] == "0.00"


# ---------------------------------------------------------------------------
# Hard Case #7: Reconciliation & Discrepancies (IT-17..IT-22)
# ---------------------------------------------------------------------------


def test_it17_hard_case_7_csv_paid_internal_failed_flagged(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "hc7-fail"}),
        json={
            "biller_code": "AQUACO",
            "bill_amount": "350.00",
            "customer_inputs": {"account_number": "WATER-001"},
        },
    ).json()
    csv_body = (
        f"payment_reference,biller_reference,amount\n{p['reference_number']},AQUA-PAID-9,350.00\n"
    )
    rec = client.post(
        "/api/v1/admin/reconciliation/run",
        headers=auth_headers(admin["access_token"]),
        json={"biller_code": "AQUACO", "file_name": "aqua-hc7.csv", "csv_content": csv_body},
    ).json()
    assert rec["discrepancy_count"] == 1
    assert rec["discrepancies"][0]["discrepancy_type"] == "PAID_AT_BILLER_FAILED_INTERNAL"


def test_it18_hard_case_7_unknown_present_in_csv_completes_and_captures(
    client: TestClient, mock_billers_url: str
) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = _trigger_unknown_payment(client, mock_billers_url, sara, "hc7-unk-ok")
    csv_body = f"payment_reference,biller_reference,amount\n{p['reference_number']},ELEC-SETTLED-1,350.00\n"
    rec = client.post(
        "/api/v1/admin/reconciliation/run",
        headers=auth_headers(admin["access_token"]),
        json={"biller_code": "ELECTROCO", "file_name": "elec-unk-ok.csv", "csv_content": csv_body},
    ).json()
    assert rec["resolved_unknown_completed"] == 1
    w = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}", headers=auth_headers(sara["access_token"])
    ).json()
    assert w["held_balance"] == "0.00" and w["available_balance"] == "147.50"


def test_it19_hard_case_7_unknown_absent_from_csv_refunds_hold(
    client: TestClient, mock_billers_url: str
) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client, topup_amount="500.00")
    _trigger_unknown_payment(client, mock_billers_url, sara, "hc7-unk-absent")
    csv_body = "payment_reference,biller_reference,amount\n"
    rec = client.post(
        "/api/v1/admin/reconciliation/run",
        headers=auth_headers(admin["access_token"]),
        json={"biller_code": "ELECTROCO", "file_name": "elec-empty.csv", "csv_content": csv_body},
    ).json()
    assert rec["resolved_unknown_refunded"] == 1
    w = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}", headers=auth_headers(sara["access_token"])
    ).json()
    assert w["available_balance"] == "500.00" and w["held_balance"] == "0.00"


def test_it20_hard_case_7_amount_mismatch_flagged(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "hc7-amt"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    csv_body = f"payment_reference,biller_reference,amount\n{p['reference_number']},ELEC-1,360.00\n"
    rec = client.post(
        "/api/v1/admin/reconciliation/run",
        headers=auth_headers(admin["access_token"]),
        json={"biller_code": "ELECTROCO", "file_name": "elec-amt.csv", "csv_content": csv_body},
    ).json()
    assert rec["discrepancies"][0]["discrepancy_type"] == "AMOUNT_MISMATCH"


def test_it21_hard_case_7_late_callback_after_refunded_flagged_without_mutating_final(
    client: TestClient,
) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "hc7-late-cb"}),
        json={
            "biller_code": "TOPUPNET",
            "bill_amount": "100.00",
            "customer_inputs": {"phone_number": "+201012345678"},
        },
    ).json()
    _signed_topup_callback(client, p["reference_number"], "failed")
    late = _signed_topup_callback(client, p["reference_number"], "success")
    assert late.json()["status"] == "FLAGGED_LATE_CALLBACK"
    assert late.json()["payment_status"] == "Refunded"
    with get_session_factory()() as db:
        disc = db.scalar(
            select(ReconciliationDiscrepancyModel).where(
                ReconciliationDiscrepancyModel.discrepancy_type == "LATE_CALLBACK_ON_FINAL"
            )
        )
        assert disc is not None


def test_it22_hard_case_7_duplicate_csv_sha256_rejected_409(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    csv_body = "payment_reference,biller_reference,amount\n"
    r1 = client.post(
        "/api/v1/admin/reconciliation/run",
        headers=auth_headers(admin["access_token"]),
        json={"biller_code": "ELECTROCO", "file_name": "dup.csv", "csv_content": csv_body},
    )
    r2 = client.post(
        "/api/v1/admin/reconciliation/run",
        headers=auth_headers(admin["access_token"]),
        json={"biller_code": "ELECTROCO", "file_name": "dup.csv", "csv_content": csv_body},
    )
    assert r1.status_code == 200 and r2.status_code == 409


# ---------------------------------------------------------------------------
# Hard Case #8 & Fault Isolation (IT-23..IT-26)
# ---------------------------------------------------------------------------


def test_it23_hard_case_8_add_gasco_biller_ocp_zero_core_edits(client: TestClient) -> None:
    class GasCoAdapter(IBillerPaymentPort):
        def pay_bill(self, request: BillerPaymentRequest) -> BillerPaymentResponse:
            return BillerPaymentResponse(
                outcome=BillerOutcome.CONFIRMED, biller_reference="GAS-777"
            )

        def query_status(self, payment_reference: str) -> BillerPaymentResponse:
            return BillerPaymentResponse(
                outcome=BillerOutcome.CONFIRMED, biller_reference="GAS-777"
            )

    BillerAdapterFactory.register_adapter("GASCO", "v1", lambda *_args: GasCoAdapter())
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    client.post(
        "/api/v1/admin/billers",
        headers=auth_headers(admin["access_token"]),
        json={
            "code": "GASCO",
            "name": "GasCo Natural Gas",
            "category": "ELECTRICITY",
            "protocol_type": "REST_JSON",
            "endpoint_url": "http://mock-billers:8001/gasco",
            "service_code": "GASCO_BILL",
            "service_display_name": "GasCo Monthly",
            "required_input_fields": {"gas_meter": {"regex": r"^\d{6,10}$"}},
        },
    )
    sara = register_and_login_customer(client, topup_amount="500.00")
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "hc8-gasco"}),
        json={
            "biller_code": "GASCO",
            "bill_amount": "150.00",
            "customer_inputs": {"gas_meter": "1234567"},
        },
    )
    assert resp.status_code == 200
    assert resp.json()["biller_reference"] == "GAS-777"


def test_it24_electroco_v2_signed_piaster_change_request_end_to_end(client: TestClient) -> None:
    """Phase 2 Change Request: switch ElectroCo to v2 (piasters + renamed fields + HMAC-SHA256) with 0 core module edits."""
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    patch = client.patch(
        "/api/v1/admin/billers/ELECTROCO",
        headers=auth_headers(admin["access_token"]),
        json={"active_api_version": "v2"},
    )
    assert patch.status_code == 200
    assert patch.json()["active_api_version"] == "v2"

    sara = register_and_login_customer(client, topup_amount="500.00")
    inq = client.post(
        "/api/v1/bills/inquire",
        headers=auth_headers(sara["access_token"]),
        json={"biller_code": "ELECTROCO", "customer_inputs": {"meter_number": "123456789"}},
    )
    assert inq.status_code == 200
    assert inq.json()["bill_amount"] == "350.00"
    assert inq.json()["inquiry_reference"].startswith("ELEC-V2-INQ-")

    pay = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it24-v2-pay"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert pay.status_code == 200
    assert pay.json()["status"] == "Completed"
    assert pay.json()["biller_reference"].startswith("ELECV2-")
    assert pay.json()["wallet_available_balance"] == "147.50"


def test_it25_biller_outage_isolation_aquaco_down_electroco_succeeds(
    client: TestClient, mock_billers_url: str
) -> None:
    httpx.post(f"{mock_billers_url}/mock/faults", json={"aquaco_down": True}, timeout=2.0)
    sara = register_and_login_customer(client, topup_amount="500.00")
    r = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "nfr3-iso-1"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r.status_code == 200 and r.json()["status"] == "Completed"


def test_it26_electroco_slow_does_not_slow_topupnet(
    client: TestClient, mock_billers_url: str
) -> None:
    httpx.post(f"{mock_billers_url}/mock/faults", json={"electroco_delay_sec": 3.0}, timeout=2.0)
    sara = register_and_login_customer(client, topup_amount="500.00")
    t0 = time.perf_counter()
    r = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "nfr3-iso-2"}),
        json={
            "biller_code": "TOPUPNET",
            "bill_amount": "50.00",
            "customer_inputs": {"phone_number": "+201012345678"},
        },
    )
    assert r.status_code == 202
    assert (time.perf_counter() - t0) < 1.0


# ---------------------------------------------------------------------------
# Ledger Integrity, Agent Flow, Limits, Velocity, Config, Batch, Audits (IT-27..IT-50)
# ---------------------------------------------------------------------------


def test_it27_ledger_integrity_mixed_completed_and_refunded(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client, topup_amount="2000.00")
    for i in range(3):
        client.post(
            "/api/v1/payments",
            headers=auth_headers(sara["access_token"], **{"Idempotency-Key": f"it27-ok-{i}"}),
            json={
                "biller_code": "ELECTROCO",
                "bill_amount": "100.00",
                "customer_inputs": {"meter_number": "123456789"},
            },
        )
    for i in range(2):
        client.post(
            "/api/v1/payments",
            headers=auth_headers(sara["access_token"], **{"Idempotency-Key": f"it27-ref-{i}"}),
            json={
                "biller_code": "AQUACO",
                "bill_amount": "350.00",
                "customer_inputs": {"account_number": "WATER-001"},
            },
        )
    w = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}", headers=auth_headers(sara["access_token"])
    ).json()
    assert w["available_balance"] == "1692.50"  # 2000 - 3 * 102.50
    integ = client.get(
        "/api/v1/admin/audit/ledger-integrity", headers=auth_headers(admin["access_token"])
    ).json()
    assert integ["status"] == "VERIFIED" and integ["total_drift_egp"] == "0.00"


def test_it28_active_holds_match_held_ledger_entries_sum(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it28-hold"}),
        json={
            "biller_code": "TOPUPNET",
            "bill_amount": "100.00",
            "customer_inputs": {"phone_number": "+201012345678"},
        },
    )
    with get_session_factory()() as db:
        active_sum = db.scalar(
            select(func.sum(PaymentHoldModel.amount)).where(PaymentHoldModel.status == "ACTIVE")
        )
        held_sum = db.scalar(
            select(func.sum(LedgerEntryModel.amount)).where(
                LedgerEntryModel.ledger_bucket == "HELD"
            )
        )
        assert active_sum == held_sum == Decimal("101.50")


def test_it29_agent_assisted_payment_credits_40_pct_commission(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    agent = login_as(client, AGENT_PHONE, AGENT_PASS)
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(agent["access_token"], **{"Idempotency-Key": "it29-agent"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "customer_inputs": {"meter_number": "123456789"},
            "customer_id": sara["user_id"],
        },
    )
    assert resp.status_code == 200
    assert resp.json()["agent_commission"] == "1.00"
    comms = client.get(
        f"/api/v1/agents/{agent['user_id']}/commissions",
        headers=auth_headers(agent["access_token"]),
    ).json()
    assert comms["total_commissions_egp"] == "1.00"


def test_it30_agent_promo_payment_logs_zero_commission(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    now = datetime.now(UTC)
    client.put(
        "/api/v1/admin/config/business-rules",
        headers=auth_headers(admin["access_token"]),
        json={
            "rules": {
                "promo_biller_code": "ELECTROCO",
                "promo_valid_from": (now - timedelta(hours=1)).isoformat(),
                "promo_valid_until": (now + timedelta(hours=1)).isoformat(),
            }
        },
    )
    sara = register_and_login_customer(client, topup_amount="500.00")
    agent = login_as(client, AGENT_PHONE, AGENT_PASS)
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(agent["access_token"], **{"Idempotency-Key": "it30-promo"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "customer_inputs": {"meter_number": "123456789"},
            "customer_id": sara["user_id"],
        },
    )
    assert resp.status_code == 200
    assert resp.json()["service_fee"] == "0.00"
    assert resp.json()["agent_commission"] == "0.00"


def test_it31_agent_failed_aquaco_payment_zero_commission(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    agent = login_as(client, AGENT_PHONE, AGENT_PASS)
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(agent["access_token"], **{"Idempotency-Key": "it31-fail"}),
        json={
            "biller_code": "AQUACO",
            "bill_amount": "350.00",
            "customer_inputs": {"account_number": "WATER-001"},
            "customer_id": sara["user_id"],
        },
    )
    assert resp.status_code == 422
    comms = client.get(
        f"/api/v1/agents/{agent['user_id']}/commissions",
        headers=auth_headers(agent["access_token"]),
    ).json()
    assert comms["total_commissions_egp"] == "0.00"


def test_it32_daily_limit_counts_active_held_payments(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="10000.00")
    r1 = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it32-hold"}),
        json={
            "biller_code": "TOPUPNET",
            "bill_amount": "4500.00",
            "customer_inputs": {"phone_number": "+201012345678"},
        },
    )
    assert r1.status_code == 202
    r2 = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it32-over"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "600.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r2.status_code == 422 and r2.json()["error"]["code"] == "DAILY_LIMIT_EXCEEDED"


def test_it33_failed_refunded_payment_restores_daily_quota(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="10000.00")
    # Overpay AquaCo 3000 -> fails & refunds -> should NOT consume basic daily quota
    r1 = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it33-fail"}),
        json={
            "biller_code": "AQUACO",
            "bill_amount": "3000.00",
            "customer_inputs": {"account_number": "WATER-001"},
        },
    )
    assert r1.status_code == 422
    r2 = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it33-ok"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "3000.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r2.status_code == 200


def test_it34_kyc_upgrade_immediately_unlocks_6000_egp_payment(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="10000.00")
    support = login_as(client, SUPPORT_PHONE, SUPPORT_PASS)
    client.patch(
        f"/api/v1/accounts/{sara['user_id']}/verify",
        headers=auth_headers(support["access_token"]),
        json={"reason": "KYC approved"},
    )
    r = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it34-6k"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "6000.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r.status_code == 200


def test_it35_velocity_auto_block_on_6th_payment_in_60s(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="2000.00")
    for i in range(5):
        r = client.post(
            "/api/v1/payments",
            headers=auth_headers(sara["access_token"], **{"Idempotency-Key": f"it35-{i}"}),
            json={
                "biller_code": "ELECTROCO",
                "bill_amount": "10.00",
                "customer_inputs": {"meter_number": "123456789"},
            },
        )
        assert r.status_code == 200
    r6 = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it35-6"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "10.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r6.status_code == 429
    assert r6.json()["error"]["code"] == "VELOCITY_LIMIT_EXCEEDED"


def test_it36_velocity_auto_unblocks_after_10m_expiry(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="2000.00")
    with get_session_factory()() as db:
        u = db.get(UserModel, uuid.UUID(sara["user_id"]))
        assert u is not None
        u.blocked_until = datetime.now(UTC) - timedelta(seconds=5)
        db.commit()
    r = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it36-ok"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "10.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r.status_code == 200


def test_it37_support_unblocks_velocity_frozen_account(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="2000.00")
    support = login_as(client, SUPPORT_PHONE, SUPPORT_PASS)
    with get_session_factory()() as db:
        u = db.get(UserModel, uuid.UUID(sara["user_id"]))
        assert u is not None
        u.blocked_until = datetime.now(UTC) + timedelta(minutes=10)
        db.commit()
    client.post(
        f"/api/v1/support/accounts/{sara['user_id']}/unblock",
        headers=auth_headers(support["access_token"]),
        json={"reason": "Confirmed legitimate customer"},
    )
    r = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it37-ok"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "10.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r.status_code == 200


def test_it38_runtime_config_edit_takes_effect_immediately(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client, topup_amount="500.00")
    client.put(
        "/api/v1/admin/config/business-rules",
        headers=auth_headers(admin["access_token"]),
        json={"rules": {"fee_utility_fixed_egp": "3.25"}},
    )
    r = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it38-cfg"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r.json()["service_fee"] == "3.25"


def test_it39_promo_window_lifecycle_zero_then_normal_fee(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client, topup_amount="500.00")
    now = datetime.now(UTC)
    client.put(
        "/api/v1/admin/config/business-rules",
        headers=auth_headers(admin["access_token"]),
        json={
            "rules": {
                "promo_biller_code": "ELECTROCO",
                "promo_valid_from": (now - timedelta(hours=1)).isoformat(),
                "promo_valid_until": (now + timedelta(hours=1)).isoformat(),
            }
        },
    )
    q1 = client.post(
        "/api/v1/bills/inquire",
        headers=auth_headers(sara["access_token"]),
        json={"biller_code": "ELECTROCO", "customer_inputs": {"meter_number": "123456789"}},
    ).json()
    assert q1["service_fee"] == "0.00"
    client.put(
        "/api/v1/admin/config/business-rules",
        headers=auth_headers(admin["access_token"]),
        json={"rules": {"promo_valid_until": (now - timedelta(seconds=1)).isoformat()}},
    )
    q2 = client.post(
        "/api/v1/bills/inquire",
        headers=auth_headers(sara["access_token"]),
        json={"biller_code": "ELECTROCO", "customer_inputs": {"meter_number": "123456789"}},
    ).json()
    assert q2["service_fee"] == "2.50"


def test_it40_netco_daily_batch_export_and_morning_ingest(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client, topup_amount="1000.00")
    p1 = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it40-1"}),
        json={
            "biller_code": "NETCO",
            "bill_amount": "200.00",
            "customer_inputs": {"subscriber_id": "SUB-001"},
        },
    ).json()
    p2 = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it40-2"}),
        json={
            "biller_code": "NETCO",
            "bill_amount": "250.00",
            "customer_inputs": {"subscriber_id": "SUB-002"},
        },
    ).json()
    exp = client.post(
        "/api/v1/admin/batch/netco/export", headers=auth_headers(admin["access_token"])
    ).json()
    assert exp["exported_count"] == 2 and p1["reference_number"] in exp["csv_content"]
    result_csv = (
        "payment_reference,status,biller_reference\n"
        f"{p1['reference_number']},PAID,NET-OK-1\n"
        f"{p2['reference_number']},FAILED,\n"
    )
    ing = client.post(
        "/api/v1/admin/batch/netco/ingest",
        headers=auth_headers(admin["access_token"]),
        json={"csv_content": result_csv},
    ).json()
    assert ing["completed_count"] == 1 and ing["refunded_count"] == 1


def test_it41_post_completion_dispute_refund_credits_wallet(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    support = login_as(client, SUPPORT_PHONE, SUPPORT_PASS)
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it41-disp"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    req = client.post(
        f"/api/v1/payments/{p['payment_id']}/refund-requests",
        headers=auth_headers(sara["access_token"]),
        json={"reason": "Wrong meter"},
    ).json()
    res = client.post(
        f"/api/v1/support/refund-requests/{req['refund_request_id']}/approve",
        headers=auth_headers(support["access_token"]),
    ).json()
    assert res["payment_status"] == "Completed"
    assert res["wallet_available_balance"] == "500.00"


def test_it42_state_transitions_persist_ordered_with_latency(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it42-trans"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    with get_session_factory()() as db:
        rows = list(
            db.scalars(
                select(PaymentStateTransitionModel)
                .where(PaymentStateTransitionModel.payment_id == uuid.UUID(p["payment_id"]))
                .order_by(PaymentStateTransitionModel.transitioned_at)
            )
        )
    states = [r.to_state for r in rows]
    assert states == ["Initiated", "FundsHeld", "SentToBiller", "Completed"]


def test_it43_correlation_id_propagates_across_all_layers(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    cid = "11111111-2222-3333-4444-555555555555"
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(
            sara["access_token"], **{"Idempotency-Key": "it43-cid", "X-Correlation-ID": cid}
        ),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert resp.headers["X-Correlation-ID"] == cid
    with get_session_factory()() as db:
        pay = db.scalar(
            select(PaymentModel).where(
                PaymentModel.reference_number == resp.json()["reference_number"]
            )
        )
        audits = list(db.scalars(select(AuditLogModel).where(AuditLogModel.correlation_id == cid)))
    assert pay is not None and pay.correlation_id == cid
    assert len(audits) >= 2


def test_it44_audit_coverage_invariant_on_financial_actions(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it44-aud"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    with get_session_factory()() as db:
        actions = set(db.scalars(select(AuditLogModel.action_type)))
    assert {"REGISTER_ACCOUNT", "TOPUP", "HOLD", "CAPTURE"}.issubset(actions)


def test_it45_biller_disabled_mid_flight_existing_callback_still_settles(
    client: TestClient,
) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it45-mid"}),
        json={
            "biller_code": "TOPUPNET",
            "bill_amount": "50.00",
            "customer_inputs": {"phone_number": "+201012345678"},
        },
    ).json()
    client.patch(
        "/api/v1/admin/billers/TOPUPNET",
        headers=auth_headers(admin["access_token"]),
        json={"is_active": False},
    )
    cb = _signed_topup_callback(client, p["reference_number"], "success")
    assert cb.status_code == 200 and cb.json()["payment_status"] == "Completed"


def test_it46_alembic_upgrade_downgrade_upgrade_clean(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_roundtrip.db"
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_file}"
    root = Path(__file__).resolve().parents[2]
    for cmd in (["upgrade", "head"], ["downgrade", "-1"], ["upgrade", "head"]):
        proc = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "alembic", *cmd],
            cwd=str(root),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr


def test_it47_daily_totals_match_ledger_aggregations(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client, topup_amount="2000.00")
    agent = login_as(client, AGENT_PHONE, AGENT_PASS)
    client.post(
        "/api/v1/payments",
        headers=auth_headers(agent["access_token"], **{"Idempotency-Key": "it47-1"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "customer_inputs": {"meter_number": "123456789"},
            "customer_id": sara["user_id"],
        },
    )
    totals = client.get(
        "/api/v1/admin/reports/daily-totals", headers=auth_headers(admin["access_token"])
    ).json()
    assert totals["total_volume_egp"] == "350.00"
    assert totals["total_fees_earned_egp"] == "2.50"
    assert totals["total_commissions_paid_egp"] == "1.00"


def test_it48_bilingual_arabic_ar_eg_notification_persisted(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00", locale="ar-EG")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "it48-ar"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    with get_session_factory()() as db:
        notif = db.scalar(
            select(NotificationModel).where(
                NotificationModel.payment_id == uuid.UUID(p["payment_id"]),
                NotificationModel.channel == "SMS",
            )
        )
    assert notif is not None
    assert "تم سداد فاتورة" in notif.rendered_message
    assert "350.00" in notif.rendered_message


def test_it49_deep_health_reports_connected_database_and_billers(client: TestClient) -> None:
    h = client.get("/health").json()
    assert h["app"] == "healthy" and h["database"] == "connected"
    hb = client.get("/health/billers").json()
    assert hb["billers"]["NETCO"] == "batch_ready"


def test_it50_ast_architecture_boundary_zero_framework_imports_in_domain() -> None:
    """Clean Architecture invariant: Domain layer imports ZERO FastAPI/SQLAlchemy/httpx/Redis modules."""
    forbidden = {"fastapi", "sqlalchemy", "httpx", "starlette", "redis", "alembic", "uvicorn"}
    root = Path(__file__).resolve().parents[2] / "src" / "modules"
    domain_files = list(root.glob("*/domain/*.py"))
    assert len(domain_files) >= 5
    for py_file in domain_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top not in forbidden, f"{py_file} illegally imports {top}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                assert top not in forbidden, f"{py_file} illegally imports {top}"
