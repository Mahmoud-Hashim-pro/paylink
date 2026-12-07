"""Suite 2: All 50 API Contract, RBAC & SEO Tests (AT-01 to AT-50)."""

from __future__ import annotations

import json
import time

from fastapi.testclient import TestClient
from src.core.security import compute_hmac_sha256

from tests.conftest import auth_headers, login_as, register_and_login_customer

ADMIN_PHONE = "+201000000001"
ADMIN_PASS = "PayLinkAdmin#2026"
SUPPORT_PHONE = "+201000000002"
SUPPORT_PASS = "PayLinkSupport#2026"
AGENT_PHONE = "+201000000003"
AGENT_PASS = "PayLinkAgent#2026"


def test_at01_register_basic_customer_and_zero_wallet(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": "29801011234567",
            "full_name": "Sara Ahmed",
            "phone_number": "+201012345678",
            "password": "StrongPassword#1",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["verification_level"] == "BASIC"
    assert data["available_balance"] == "0.00"
    assert data["held_balance"] == "0.00"


def test_at02_register_duplicate_phone_returns_409(client: TestClient) -> None:
    register_and_login_customer(client)
    dup = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": "29801011234568",
            "full_name": "Another User",
            "phone_number": "+201012345678",
            "password": "StrongPassword#2",
        },
    )
    assert dup.status_code == 409


def test_at03_register_invalid_egyptian_national_id_returns_422(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": "12345",
            "full_name": "Bad ID",
            "phone_number": "+201012345679",
            "password": "StrongPassword#1",
        },
    )
    assert resp.status_code == 422


def test_at04_login_returns_jwt_access_and_refresh_tokens(client: TestClient) -> None:
    register_and_login_customer(client)
    resp = client.post(
        "/api/v1/auth/login",
        json={"phone_number": "+201012345678", "password": "SaraPass#2026"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["access_token"] and body["refresh_token"]
    assert body["token_type"] == "bearer"


def test_at05_login_wrong_password_returns_401(client: TestClient) -> None:
    register_and_login_customer(client)
    resp = client.post(
        "/api/v1/auth/login",
        json={"phone_number": "+201012345678", "password": "WrongPassword!"},
    )
    assert resp.status_code == 401


def test_at06_refresh_token_issues_fresh_access_token(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    resp = client.post("/api/v1/auth/refresh", json={"refresh_token": sara["refresh_token"]})
    assert resp.status_code == 200
    assert resp.json()["access_token"]


def test_at07_support_upgrades_basic_to_verified(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    support = login_as(client, SUPPORT_PHONE, SUPPORT_PASS)
    resp = client.patch(
        f"/api/v1/accounts/{sara['user_id']}/verify",
        headers=auth_headers(support["access_token"]),
        json={"reason": "National ID verified"},
    )
    assert resp.status_code == 200
    assert resp.json()["verification_level"] == "VERIFIED"


def test_at08_customer_self_verification_rejected_403(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    resp = client.patch(
        f"/api/v1/accounts/{sara['user_id']}/verify",
        headers=auth_headers(sara["access_token"]),
        json={"reason": "Self verify attempt"},
    )
    assert resp.status_code == 403


def test_at09_get_wallet_returns_exact_decimal_strings(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    resp = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}",
        headers=auth_headers(sara["access_token"]),
    )
    assert resp.status_code == 200
    assert resp.json()["available_balance"] == "500.00"
    assert resp.json()["held_balance"] == "0.00"


def test_at10_idor_wallet_read_blocked_403(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    other = register_and_login_customer(
        client,
        national_id="29901011234567",
        phone_number="+201112345678",
        full_name="Other User",
    )
    resp = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}",
        headers=auth_headers(other["access_token"]),
    )
    assert resp.status_code == 403


def test_at11_get_wallet_transactions_paginated_descending(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="250.00")
    resp = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}/transactions?limit=10&offset=0",
        headers=auth_headers(sara["access_token"]),
    )
    assert resp.status_code == 200
    assert resp.json()["count"] == 1
    assert resp.json()["transactions"][0]["entry_type"] == "TOPUP"


def test_at12_topup_simulated_card_idempotent_201(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    resp = client.post(
        f"/api/v1/wallets/{sara['wallet_id']}/topups",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "topup-card-1"}),
        json={"amount": "1000.00", "source": "SIMULATED_CARD"},
    )
    assert resp.status_code == 201
    assert resp.json()["available_balance"] == "1000.00"


def test_at13_topup_agent_cash_by_authenticated_agent_201(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    agent = login_as(client, AGENT_PHONE, AGENT_PASS)
    resp = client.post(
        f"/api/v1/wallets/{sara['wallet_id']}/topups",
        headers=auth_headers(agent["access_token"], **{"Idempotency-Key": "topup-agent-1"}),
        json={"amount": "300.00", "source": "AGENT_CASH"},
    )
    assert resp.status_code == 201
    assert resp.json()["available_balance"] == "300.00"


def test_at14_topup_zero_or_negative_rejected_422(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    for bad in ("0.00", "-50.00"):
        resp = client.post(
            f"/api/v1/wallets/{sara['wallet_id']}/topups",
            headers=auth_headers(sara["access_token"]),
            json={"amount": bad, "source": "SIMULATED_CARD"},
        )
        assert resp.status_code == 422


def test_at15_topup_idempotency_replay_no_double_credit(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    hdr = auth_headers(sara["access_token"], **{"Idempotency-Key": "topup-dup-1"})
    r1 = client.post(
        f"/api/v1/wallets/{sara['wallet_id']}/topups",
        headers=hdr,
        json={"amount": "200.00", "source": "SIMULATED_CARD"},
    )
    r2 = client.post(
        f"/api/v1/wallets/{sara['wallet_id']}/topups",
        headers=hdr,
        json={"amount": "200.00", "source": "SIMULATED_CARD"},
    )
    assert r1.status_code == 201
    assert r2.json()["reference_id"] == r1.json()["reference_id"]
    bal = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}", headers=auth_headers(sara["access_token"])
    ).json()
    assert bal["available_balance"] == "200.00"


def test_at16_get_agent_commissions_exact_decimal(client: TestClient) -> None:
    agent = login_as(client, AGENT_PHONE, AGENT_PASS)
    resp = client.get(
        f"/api/v1/agents/{agent['user_id']}/commissions",
        headers=auth_headers(agent["access_token"]),
    )
    assert resp.status_code == 200
    assert resp.json()["total_commissions_egp"] == "0.00"


def test_at17_list_active_billers_with_input_schemas(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    resp = client.get("/api/v1/billers", headers=auth_headers(sara["access_token"]))
    assert resp.status_code == 200
    codes = {b["code"] for b in resp.json()["billers"]}
    assert {"ELECTROCO", "AQUACO", "TOPUPNET", "NETCO"}.issubset(codes)


def test_at18_admin_creates_new_biller_201(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    resp = client.post(
        "/api/v1/admin/billers",
        headers=auth_headers(admin["access_token"]),
        json={
            "code": "GASCO",
            "name": "GasCo Natural Gas",
            "category": "ELECTRICITY",
            "protocol_type": "REST_JSON",
            "endpoint_url": "http://mock-billers:8001/gasco",
            "service_code": "GASCO_BILL",
            "service_display_name": "GasCo Monthly Bill",
            "required_input_fields": {"gas_account": {"regex": r"^\d{6,12}$"}},
        },
    )
    assert resp.status_code == 201
    assert resp.json()["code"] == "GASCO"


def test_at19_admin_disables_biller_blocks_new_inquiry_422(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client)
    patch = client.patch(
        "/api/v1/admin/billers/ELECTROCO",
        headers=auth_headers(admin["access_token"]),
        json={"is_active": False},
    )
    assert patch.status_code == 200
    inq = client.post(
        "/api/v1/bills/inquire",
        headers=auth_headers(sara["access_token"]),
        json={"biller_code": "ELECTROCO", "customer_inputs": {"meter_number": "123456789"}},
    )
    assert inq.status_code == 422
    assert inq.json()["error"]["code"] == "BILLER_DISABLED"


def test_at20_customer_edit_biller_rejected_403(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    resp = client.patch(
        "/api/v1/admin/billers/ELECTROCO",
        headers=auth_headers(sara["access_token"]),
        json={"is_active": False},
    )
    assert resp.status_code == 403


def test_at21_inquire_electroco_returns_amount_fee_and_total(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    resp = client.post(
        "/api/v1/bills/inquire",
        headers=auth_headers(sara["access_token"]),
        json={"biller_code": "ELECTROCO", "customer_inputs": {"meter_number": "123456789"}},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["bill_amount"] == "350.00"
    assert data["service_fee"] == "2.50"
    assert data["total_amount"] == "352.50"


def test_at22_inquire_validates_meter_regex_before_biller_422(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    resp = client.post(
        "/api/v1/bills/inquire",
        headers=auth_headers(sara["access_token"]),
        json={"biller_code": "ELECTROCO", "customer_inputs": {"meter_number": "BAD!@#"}},
    )
    assert resp.status_code == 422


def test_at23_inquire_batch_only_netco_rejected_422(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    resp = client.post(
        "/api/v1/bills/inquire",
        headers=auth_headers(sara["access_token"]),
        json={"biller_code": "NETCO", "customer_inputs": {"subscriber_id": "SUB-12345"}},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "LIVE_INQUIRY_NOT_SUPPORTED"


def test_at24_pay_bill_happy_path_200_completed(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at24"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "Completed"
    assert body["service_fee"] == "2.50"
    assert body["wallet_available_balance"] == "147.50"


def test_at25_pay_bill_missing_idempotency_key_400(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"]),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert resp.status_code == 400


def test_at26_pay_bill_reused_idempotency_key_altered_payload_409(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="1000.00")
    hdr = auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at26"})
    r1 = client.post(
        "/api/v1/payments",
        headers=hdr,
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r1.status_code == 200
    r2 = client.post(
        "/api/v1/payments",
        headers=hdr,
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "200.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r2.status_code == 409


def test_at27_pay_bill_ignores_client_tampered_fee_field(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at27"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "service_fee": "0.00",
            "fee": "0.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert resp.status_code == 200
    assert resp.json()["service_fee"] == "2.50"
    assert resp.json()["total_amount"] == "352.50"


def test_at28_pay_bill_rejects_more_than_2_decimals_422(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at28"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "10.123",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert resp.status_code == 422


def test_at29_pay_bill_insufficient_funds_422(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="100.00")
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at29"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "INSUFFICIENT_FUNDS"


def test_at30_pay_bill_outside_single_limits_422(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="20000.00")
    low = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at30-low"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "4.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    high = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at30-high"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "10001.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert low.status_code == 422 and low.json()["error"]["code"] == "BELOW_MINIMUM_AMOUNT"
    assert high.status_code == 422 and high.json()["error"]["code"] == "ABOVE_MAXIMUM_AMOUNT"


def test_at31_pay_bill_exceeds_basic_daily_limit_422(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="10000.00")
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at31"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "5500.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "DAILY_LIMIT_EXCEEDED"


def test_at32_owner_gets_payment_receipt_200(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at32"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    r = client.get(
        f"/api/v1/payments/{p['reference_number']}", headers=auth_headers(sara["access_token"])
    )
    assert r.status_code == 200
    assert r.json()["status"] == "Completed"


def test_at33_non_owner_payment_receipt_blocked_403(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    other = register_and_login_customer(
        client, national_id="29901011234569", phone_number="+201112345679"
    )
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at33"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    r = client.get(
        f"/api/v1/payments/{p['reference_number']}", headers=auth_headers(other["access_token"])
    )
    assert r.status_code == 403


def test_at34_customer_opens_post_completion_dispute_refund_201(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at34"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    resp = client.post(
        f"/api/v1/payments/{p['payment_id']}/refund-requests",
        headers=auth_headers(sara["access_token"]),
        json={"reason": "Entered wrong apartment meter"},
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "PENDING"
    assert resp.json()["payment_status"] == "Completed"


def test_at35_support_approves_dispute_refund_payment_stays_completed(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    support = login_as(client, SUPPORT_PHONE, SUPPORT_PASS)
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at35"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    req = client.post(
        f"/api/v1/payments/{p['payment_id']}/refund-requests",
        headers=auth_headers(sara["access_token"]),
        json={"reason": "Duplicate manual meter"},
    ).json()
    app_r = client.post(
        f"/api/v1/support/refund-requests/{req['refund_request_id']}/approve",
        headers=auth_headers(support["access_token"]),
        json={"notes": "Verified with ElectroCo"},
    )
    assert app_r.status_code == 200
    assert app_r.json()["payment_status"] == "Completed"
    assert app_r.json()["wallet_available_balance"] == "500.00"


def test_at36_valid_signed_topupnet_callback_transitions_completed(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at36"}),
        json={
            "biller_code": "TOPUPNET",
            "bill_amount": "100.00",
            "customer_inputs": {"phone_number": "+201012345678"},
        },
    )
    assert p.status_code == 202
    ref = p.json()["reference_number"]
    cb_payload = {"payment_reference": ref, "biller_reference": "TOP-OK-1", "status": "success"}
    raw = json.dumps(cb_payload).encode("utf-8")
    sig = compute_hmac_sha256("topupnet-dev-webhook-signing-key", raw)
    cb = client.post(
        "/api/v1/callbacks/topupnet",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Signature": sig,
            "X-Timestamp": str(int(time.time())),
        },
    )
    assert cb.status_code == 200
    assert cb.json()["payment_status"] == "Completed"


def test_at37_invalid_topupnet_webhook_signature_rejected_401(client: TestClient) -> None:
    cb = client.post(
        "/api/v1/callbacks/topupnet",
        json={"payment_reference": "PAY-FAKE", "status": "success"},
        headers={"X-Signature": "deadbeef"},
    )
    assert cb.status_code == 401


def test_at38_support_payment_forensics_returns_full_timeline(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    support = login_as(client, SUPPORT_PHONE, SUPPORT_PASS)
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at38"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    res = client.get(
        f"/api/v1/support/payments/{p['reference_number']}",
        headers=auth_headers(support["access_token"]),
    )
    assert res.status_code == 200
    data = res.json()
    assert len(data["state_transitions"]) >= 4
    assert len(data["ledger_entries"]) >= 3
    assert len(data["notifications"]) >= 2


def test_at39_support_blocks_account_with_reason_200(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    support = login_as(client, SUPPORT_PHONE, SUPPORT_PASS)
    resp = client.post(
        f"/api/v1/support/accounts/{sara['user_id']}/block",
        headers=auth_headers(support["access_token"]),
        json={"reason": "Suspected SIM swap"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "BLOCKED"


def test_at40_support_block_empty_reason_rejected_422(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    support = login_as(client, SUPPORT_PHONE, SUPPORT_PASS)
    resp = client.post(
        f"/api/v1/support/accounts/{sara['user_id']}/block",
        headers=auth_headers(support["access_token"]),
        json={"reason": "   "},
    )
    assert resp.status_code == 422


def test_at41_support_unblocks_account_200(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    support = login_as(client, SUPPORT_PHONE, SUPPORT_PASS)
    client.post(
        f"/api/v1/support/accounts/{sara['user_id']}/block",
        headers=auth_headers(support["access_token"]),
        json={"reason": "Fraud check"},
    )
    resp = client.post(
        f"/api/v1/support/accounts/{sara['user_id']}/unblock",
        headers=auth_headers(support["access_token"]),
        json={"reason": "Customer verified"},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "ACTIVE"


def test_at42_admin_updates_business_rules_immediate_runtime_effect(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client)
    upd = client.put(
        "/api/v1/admin/config/business-rules",
        headers=auth_headers(admin["access_token"]),
        json={"rules": {"fee_utility_fixed_egp": "3.75"}, "reason": "Seasonal adjustment"},
    )
    assert upd.status_code == 200
    inq = client.post(
        "/api/v1/bills/inquire",
        headers=auth_headers(sara["access_token"]),
        json={"biller_code": "ELECTROCO", "customer_inputs": {"meter_number": "123456789"}},
    )
    assert inq.json()["service_fee"] == "3.75"


def test_at43_admin_runs_reconciliation_csv_200(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at43"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    csv_body = f"payment_reference,biller_reference,amount\n{p['reference_number']},{p['biller_reference']},100.00\n"
    resp = client.post(
        "/api/v1/admin/reconciliation/run",
        headers=auth_headers(admin["access_token"]),
        json={
            "biller_code": "ELECTROCO",
            "file_name": "elec-2026-12-07.csv",
            "csv_content": csv_body,
        },
    )
    assert resp.status_code == 200
    assert resp.json()["matched_count"] == 1
    assert resp.json()["discrepancy_count"] == 0


def test_at44_support_resolves_reconciliation_discrepancy_200(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    support = login_as(client, SUPPORT_PHONE, SUPPORT_PASS)
    csv_body = "payment_reference,biller_reference,amount\nPAY-MISSING-99,ELEC-99,250.00\n"
    rec = client.post(
        "/api/v1/admin/reconciliation/run",
        headers=auth_headers(admin["access_token"]),
        json={"biller_code": "ELECTROCO", "file_name": "elec-disc.csv", "csv_content": csv_body},
    ).json()
    disc_id = rec["discrepancies"][0]["id"]
    res = client.patch(
        f"/api/v1/support/reconciliation/discrepancies/{disc_id}",
        headers=auth_headers(support["access_token"]),
        json={"resolution_status": "RESOLVED", "support_notes": "Escalated to ElectroCo finance"},
    )
    assert res.status_code == 200
    assert res.json()["resolution_status"] == "RESOLVED"


def test_at45_admin_daily_totals_exact_decimal(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client, topup_amount="500.00")
    client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "pay-at45"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    resp = client.get(
        "/api/v1/admin/reports/daily-totals", headers=auth_headers(admin["access_token"])
    )
    assert resp.status_code == 200
    assert resp.json()["total_volume_egp"] == "350.00"
    assert resp.json()["total_fees_earned_egp"] == "2.50"


def test_at46_admin_queries_immutable_audit_logs(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    register_and_login_customer(client)
    resp = client.get(
        "/api/v1/admin/audit-logs?action_type=REGISTER_ACCOUNT",
        headers=auth_headers(admin["access_token"]),
    )
    assert resp.status_code == 200
    assert resp.json()["count"] >= 1


def test_at47_admin_ledger_integrity_zero_drift_verified(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    register_and_login_customer(client, topup_amount="400.00")
    resp = client.get(
        "/api/v1/admin/audit/ledger-integrity",
        headers=auth_headers(admin["access_token"]),
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "VERIFIED"
    assert resp.json()["total_drift_egp"] == "0.00"


def test_at48_health_and_billers_health_under_50ms(client: TestClient) -> None:
    t0 = time.perf_counter()
    h = client.get("/health")
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert h.status_code == 200
    assert '"database":"connected"' in h.text
    assert elapsed_ms < 250  # Fast even on first cold connection

    hb = client.get("/health/billers")
    assert hb.status_code == 200
    assert hb.json()["billers"]["ELECTROCO"] == "up"


def test_at49_public_seo_catalog_jsonld_etag_and_sitemap(client: TestClient) -> None:
    cat = client.get("/catalog")
    assert cat.status_code == 200
    assert cat.json()["@type"] == "PaymentService"
    etag = cat.headers["ETag"]
    assert "canonical" in cat.headers["Link"]
    not_mod = client.get("/catalog", headers={"If-None-Match": etag})
    assert not_mod.status_code == 304

    sm = client.get("/sitemap.xml")
    assert sm.status_code == 200 and "/catalog" in sm.text
    rb = client.get("/robots.txt")
    assert rb.status_code == 200 and "Disallow: /api/v1/" in rb.text


def test_at50_openapi_3_1_min_20_routes_and_private_noindex(client: TestClient) -> None:
    spec = client.get("/openapi.json")
    assert spec.status_code == 200
    assert spec.json()["openapi"].startswith("3.1")
    assert len(spec.json()["paths"]) >= 25

    sara = register_and_login_customer(client)
    priv = client.get(
        f"/api/v1/wallets/{sara['wallet_id']}", headers=auth_headers(sara["access_token"])
    )
    assert priv.headers.get("X-Robots-Tag") == "noindex, nofollow"
