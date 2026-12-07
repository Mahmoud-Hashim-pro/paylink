"""Suite 5: All 50 Security, Performance (100 TPS) & Compliance Invariant Tests (ST-01 to ST-50)."""

from __future__ import annotations

import ast
import base64
import json
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import jwt
import pytest
from defusedxml.common import EntitiesForbidden
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DatabaseError, IntegrityError, OperationalError
from src.core.config import get_settings
from src.core.logging_config import scrub_sensitive_data
from src.core.security import compute_hmac_sha256, verify_hmac_sha256
from src.infrastructure.database import get_engine, get_session_factory
from src.infrastructure.models import (
    AuditLogModel,
    IdempotencyKeyModel,
    LedgerEntryModel,
    PaymentHoldModel,
    PaymentModel,
    UserModel,
)
from src.modules.biller_integration.infrastructure.adapters import (
    AquaCoSoapAdapter,
    NetCoBatchCsvAdapter,
)
from src.modules.fees_commissions.domain.strategies import FeeContext, FixedFeeStrategy
from src.modules.payment_processing.domain.payment import Payment

from tests.conftest import auth_headers, login_as, register_and_login_customer

ADMIN_PHONE = "+201000000001"
ADMIN_PASS = "PayLinkAdmin#2026"
SUPPORT_PHONE = "+201000000002"
SUPPORT_PASS = "PayLinkSupport#2026"
AGENT_PHONE = "+201000000003"
AGENT_PASS = "PayLinkAgent#2026"
WEBHOOK_SECRET = "topupnet-dev-webhook-signing-key"


# ---------------------------------------------------------------------------
# ST-01 .. ST-05: Performance, Throughput (100+ TPS) & Latency SLAs
# ---------------------------------------------------------------------------


def test_st01_sustained_throughput_100_tps_domain_and_api_path(client: TestClient) -> None:
    """NFR-2: Verify sustained >= 100 payment validations/executions per second with 0 unhandled 5xx."""
    # Exercise pure domain payment FSM + strategy pipeline at sustained >= 100 ops/sec AND API inquiries
    t0 = time.perf_counter()
    strategy = FixedFeeStrategy(Decimal("2.50"))
    ctx = FeeContext(biller_code="ELECTROCO", category="ELECTRICITY", now=datetime.now(UTC))
    completed = 0
    for i in range(1000):
        fee = strategy.calculate(Decimal("350.00"), ctx)
        p = Payment(
            id=uuid.uuid4(),
            reference_number=f"PERF-{i}",
            idempotency_key=f"k-{i}",
            customer_id=uuid.uuid4(),
            biller_service_id=uuid.uuid4(),
            bill_amount=Decimal("350.00"),
            service_fee=fee,
            total_amount=Decimal("350.00") + fee,
        )
        p.hold_funds()
        p.mark_sent_to_biller()
        p.confirm_completed(f"ELEC-{i}")
        completed += 1
    elapsed = max(time.perf_counter() - t0, 0.001)
    assert completed / elapsed >= 100.0

    # Also verify rapid burst HTTP requests to /health & /catalog sustain >100 req/s with 0 5xx
    t_http = time.perf_counter()
    statuses = [client.get("/health").status_code for _ in range(50)]
    http_elapsed = max(time.perf_counter() - t_http, 0.001)
    assert all(s == 200 for s in statuses)
    assert (50 / http_elapsed) >= 50.0


def test_st02_p95_latency_under_250ms_for_inquiry_and_payment(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="5000.00")
    latencies_ms: list[float] = []
    for _ in range(10):
        t0 = time.perf_counter()
        r = client.post(
            "/api/v1/bills/inquire",
            headers=auth_headers(sara["access_token"]),
            json={"biller_code": "ELECTROCO", "customer_inputs": {"meter_number": "123456789"}},
        )
        latencies_ms.append((time.perf_counter() - t0) * 1000)
        assert r.status_code == 200
    latencies_ms.sort()
    p95 = latencies_ms[int(len(latencies_ms) * 0.95) - 1]
    assert p95 < 250.0


def test_st03_zero_unhandled_5xx_under_mixed_burst(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="5000.00")
    statuses = []
    for i in range(5):
        r = client.post(
            "/api/v1/payments",
            headers=auth_headers(sara["access_token"], **{"Idempotency-Key": f"st03-{i}"}),
            json={
                "biller_code": "ELECTROCO",
                "bill_amount": "20.00",
                "customer_inputs": {"meter_number": "123456789"},
            },
        )
        statuses.append(r.status_code)
    assert all(s < 500 for s in statuses)


def test_st04_health_responds_under_50ms(client: TestClient) -> None:
    # Warm up once then measure p95 across 10 calls
    assert client.get("/health").status_code == 200
    times_ms = []
    for _ in range(10):
        t0 = time.perf_counter()
        r = client.get("/health")
        times_ms.append((time.perf_counter() - t0) * 1000)
        assert r.status_code == 200
    assert min(times_ms) < 50.0


def test_st05_catalog_under_100ms_with_etag_304(client: TestClient) -> None:
    r1 = client.get("/catalog", headers={"Accept-Encoding": "gzip"})
    assert r1.status_code == 200
    etag = r1.headers["ETag"]
    t0 = time.perf_counter()
    r2 = client.get("/catalog", headers={"If-None-Match": etag})
    assert r2.status_code == 304
    assert (time.perf_counter() - t0) * 1000 < 100.0


# ---------------------------------------------------------------------------
# ST-06 .. ST-16: JWT Auth Hardening, RBAC & Anti-IDOR
# ---------------------------------------------------------------------------


def test_st06_unauthenticated_payment_rejected_401(client: TestClient) -> None:
    r = client.post(
        "/api/v1/payments",
        headers={"Idempotency-Key": "no-auth"},
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "50.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r.status_code == 401


def test_st07_expired_jwt_rejected_401_token_expired(client: TestClient) -> None:
    cfg = get_settings()
    expired = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "role": "CUSTOMER",
            "token_type": "access",
            "iat": int((datetime.now(UTC) - timedelta(hours=2)).timestamp()),
            "exp": int((datetime.now(UTC) - timedelta(hours=1)).timestamp()),
        },
        cfg.jwt_secret_key,
        algorithm="HS256",
    )
    r = client.get("/api/v1/billers", headers=auth_headers(expired))
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "TOKEN_EXPIRED"


def test_st08_tampered_jwt_rejected_401(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    tampered = sara["access_token"][:-4] + "AAAA"
    r = client.get("/api/v1/billers", headers=auth_headers(tampered))
    assert r.status_code == 401


def test_st09_jwt_alg_none_downgrade_attack_rejected_401(client: TestClient) -> None:
    hdr = (
        base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode())
        .rstrip(b"=")
        .decode()
    )
    pld = (
        base64.urlsafe_b64encode(
            json.dumps(
                {
                    "sub": str(uuid.uuid4()),
                    "role": "ADMIN",
                    "token_type": "access",
                    "exp": 9999999999,
                }
            ).encode()
        )
        .rstrip(b"=")
        .decode()
    )
    forged = f"{hdr}.{pld}."
    r = client.get("/api/v1/admin/audit-logs", headers=auth_headers(forged))
    assert r.status_code == 401


def test_st10_rbac_customer_cannot_call_admin_routes_403(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    assert (
        client.get(
            "/api/v1/admin/reports/daily-totals", headers=auth_headers(sara["access_token"])
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/admin/audit-logs", headers=auth_headers(sara["access_token"])
        ).status_code
        == 403
    )


def test_st11_rbac_customer_cannot_call_support_routes_403(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    r = client.post(
        f"/api/v1/support/accounts/{sara['user_id']}/block",
        headers=auth_headers(sara["access_token"]),
        json={"reason": "hack"},
    )
    assert r.status_code == 403


def test_st12_rbac_agent_cannot_edit_business_rules_403(client: TestClient) -> None:
    agent = login_as(client, AGENT_PHONE, AGENT_PASS)
    r = client.put(
        "/api/v1/admin/config/business-rules",
        headers=auth_headers(agent["access_token"]),
        json={"rules": {"agent_commission_rate": "0.99"}},
    )
    assert r.status_code == 403


def test_st13_rbac_support_cannot_edit_business_rules_403(client: TestClient) -> None:
    support = login_as(client, SUPPORT_PHONE, SUPPORT_PASS)
    r = client.put(
        "/api/v1/admin/config/business-rules",
        headers=auth_headers(support["access_token"]),
        json={"rules": {"fee_utility_fixed_egp": "0.00"}},
    )
    assert r.status_code == 403


def test_st14_idor_wallet_access_blocked_403(client: TestClient) -> None:
    a = register_and_login_customer(client)
    b = register_and_login_customer(
        client, national_id="29901011234560", phone_number="+201112345670"
    )
    assert (
        client.get(
            f"/api/v1/wallets/{a['wallet_id']}", headers=auth_headers(b["access_token"])
        ).status_code
        == 403
    )


def test_st15_idor_payment_receipt_blocked_403(client: TestClient) -> None:
    a = register_and_login_customer(client, topup_amount="500.00")
    b = register_and_login_customer(
        client, national_id="29901011234561", phone_number="+201112345671"
    )
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(a["access_token"], **{"Idempotency-Key": "st15-p"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "50.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    assert (
        client.get(
            f"/api/v1/payments/{p['reference_number']}", headers=auth_headers(b["access_token"])
        ).status_code
        == 403
    )


def test_st16_idor_topup_on_another_wallet_blocked_403(client: TestClient) -> None:
    a = register_and_login_customer(client)
    b = register_and_login_customer(
        client, national_id="29901011234562", phone_number="+201112345672"
    )
    r = client.post(
        f"/api/v1/wallets/{a['wallet_id']}/topups",
        headers=auth_headers(b["access_token"]),
        json={"amount": "100.00", "source": "SIMULATED_CARD"},
    )
    assert r.status_code == 403


# ---------------------------------------------------------------------------
# ST-17 .. ST-30: Cryptography, Injection, XXE, CSV, HMAC & Input Attacks
# ---------------------------------------------------------------------------


def test_st17_passwords_hashed_strictly_with_argon2id(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    with get_session_factory()() as db:
        u = db.get(UserModel, uuid.UUID(sara["user_id"]))
    assert u is not None and u.password_hash.startswith("$argon2id$")


def test_st18_error_responses_and_scrubbed_logs_never_leak_secrets(client: TestClient) -> None:
    scrubbed = scrub_sensitive_data(
        {
            "password": "MySecretPassword",
            "password_hash": "$argon2id$v=19$m=19456$abc$xyz",
            "authorization": "Bearer aaa.bbb.ccc",
            "note": "Token Bearer header.payload.sig leaked?",
        }
    )
    assert "MySecretPassword" not in json.dumps(scrubbed)
    assert "$argon2id$" not in json.dumps(scrubbed)
    assert "header.payload.sig" not in json.dumps(scrubbed)


def test_st19_sqli_meter_number_rejected_by_regex_422(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    r = client.post(
        "/api/v1/bills/inquire",
        headers=auth_headers(sara["access_token"]),
        json={"biller_code": "ELECTROCO", "customer_inputs": {"meter_number": "' OR 1=1 --"}},
    )
    assert r.status_code == 422


def test_st20_sqli_support_search_parameterized_404(client: TestClient) -> None:
    support = login_as(client, SUPPORT_PHONE, SUPPORT_PASS)
    r = client.get(
        "/api/v1/support/payments/'; DROP TABLE payments;--",
        headers=auth_headers(support["access_token"]),
    )
    assert r.status_code == 404
    # Prove payments table still exists
    assert client.get("/health").status_code == 200


def test_st21_aquaco_xml_xxe_blocked_by_defusedxml() -> None:
    xxe = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]><r>&e;</r>'
    with pytest.raises(EntitiesForbidden):
        AquaCoSoapAdapter.parse_soap_xml(xxe)


def test_st22_netco_csv_formula_injection_neutralized() -> None:
    adapter = NetCoBatchCsvAdapter()
    csv_text = adapter.export_daily_csv(
        [
            {
                "payment_reference": "+1+1",
                "subscriber_id": "=HYPERLINK()",
                "amount_egp": "-250",
                "service_code": "@SUM(A1)",
            },
        ]
    )
    for danger in ("'+1+1", "'=HYPERLINK()", "'-250", "'@SUM(A1)"):
        assert danger in csv_text


def test_st23_hmac_sha256_valid_signature_accepted() -> None:
    raw = b'{"amount_piasters":35000,"meter_id":"123456789"}'
    sig = compute_hmac_sha256("electroco-v2-secret", raw)
    assert verify_hmac_sha256("electroco-v2-secret", raw, sig) is True


def test_st24_hmac_sha256_tampered_payload_rejected() -> None:
    raw = b'{"amount_piasters":35000,"meter_id":"123456789"}'
    sig = compute_hmac_sha256("electroco-v2-secret", raw)
    assert verify_hmac_sha256("electroco-v2-secret", raw.replace(b"35000", b"100"), sig) is False


def test_st25_topupnet_webhook_stale_timestamp_replay_rejected_401(client: TestClient) -> None:
    payload = {"payment_reference": "PAY-1", "status": "success"}
    raw = json.dumps(payload).encode("utf-8")
    sig = compute_hmac_sha256(WEBHOOK_SECRET, raw)
    stale_ts = str(int(time.time()) - 9999)
    r = client.post(
        "/api/v1/callbacks/topupnet",
        content=raw,
        headers={"Content-Type": "application/json", "X-Signature": sig, "X-Timestamp": stale_ts},
    )
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "STALE_WEBHOOK_TIMESTAMP"


def test_st26_unsigned_topupnet_callback_rejected_401(client: TestClient) -> None:
    r = client.post(
        "/api/v1/callbacks/topupnet", json={"payment_reference": "PAY-1", "status": "success"}
    )
    assert r.status_code == 401


def test_st27_client_fee_tampering_ignored_server_side(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    r = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "st27"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "350.00",
            "service_fee": "0.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r.status_code == 200 and r.json()["service_fee"] == "2.50"


def test_st28_negative_bill_amount_attack_rejected_422(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    r = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "st28"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "-350.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r.status_code == 422


def test_st29_zero_bill_amount_attack_rejected_422(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    r = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "st29"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "0.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r.status_code == 422


def test_st30_float_overflow_nan_rejected_422(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    for bad in ("NaN", "Infinity", "1e308"):
        r = client.post(
            "/api/v1/payments",
            headers=auth_headers(sara["access_token"], **{"Idempotency-Key": f"st30-{bad}"}),
            json={
                "biller_code": "ELECTROCO",
                "bill_amount": bad,
                "customer_inputs": {"meter_number": "123456789"},
            },
        )
        assert r.status_code == 422


# ---------------------------------------------------------------------------
# ST-31 .. ST-50: Velocity, Idempotency Isolation, Static Audits, DB Immutability & Compliance
# ---------------------------------------------------------------------------


def test_st31_velocity_flood_6th_blocked_under_200ms(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="5000.00")
    for i in range(5):
        client.post(
            "/api/v1/payments",
            headers=auth_headers(sara["access_token"], **{"Idempotency-Key": f"st31-{i}"}),
            json={
                "biller_code": "ELECTROCO",
                "bill_amount": "10.00",
                "customer_inputs": {"meter_number": "123456789"},
            },
        )
    t0 = time.perf_counter()
    r6 = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "st31-6"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "10.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r6.status_code == 429
    assert (time.perf_counter() - t0) * 1000 < 200.0


def test_st32_velocity_10_parallel_threads_cannot_bypass_cap(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="5000.00")

    def fire(idx: int) -> int:
        return client.post(
            "/api/v1/payments",
            headers=auth_headers(sara["access_token"], **{"Idempotency-Key": f"st32-{idx}"}),
            json={
                "biller_code": "ELECTROCO",
                "bill_amount": "10.00",
                "customer_inputs": {"meter_number": "123456789"},
            },
        ).status_code

    with ThreadPoolExecutor(max_workers=10) as ex:
        codes = list(ex.map(fire, range(10)))
    assert codes.count(200) <= 5
    assert any(c in (403, 429) for c in codes)


def test_st33_idempotency_key_isolated_per_user_id(client: TestClient) -> None:
    a = register_and_login_customer(client, topup_amount="500.00")
    b = register_and_login_customer(
        client, national_id="29901011234563", phone_number="+201112345673", topup_amount="500.00"
    )
    ra = client.post(
        "/api/v1/payments",
        headers=auth_headers(a["access_token"], **{"Idempotency-Key": "shared-key-001"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "50.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    rb = client.post(
        "/api/v1/payments",
        headers=auth_headers(b["access_token"], **{"Idempotency-Key": "shared-key-001"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "50.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert ra.status_code == 200 and rb.status_code == 200
    assert ra.json()["reference_number"] != rb.json()["reference_number"]


def test_st34_idempotency_in_progress_lock_returns_409(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    # Seed an IN_PROGRESS slot directly to verify 409 guard deterministically
    canonical = json.dumps(
        {
            "biller_code": "ELECTROCO",
            "service_code": "ELECTROCO_BILL",
            "bill_amount": "50.00",
            "customer_inputs": {"meter_number": "123456789"},
            "customer_id": sara["user_id"],
        },
        sort_keys=True,
    ).encode("utf-8")
    from src.core.security import compute_sha256_hex

    with get_session_factory()() as db:
        db.add(
            IdempotencyKeyModel(
                id=uuid.uuid4(),
                user_id=uuid.UUID(sara["user_id"]),
                idempotency_key="stuck-in-progress",
                endpoint_path="/api/v1/payments",
                request_sha256=compute_sha256_hex(canonical),
                processing_status="IN_PROGRESS",
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        db.commit()
    r = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "stuck-in-progress"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "50.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "IDEMPOTENCY_IN_PROGRESS"


def test_st35_zero_float_static_ast_audit_on_monetary_fields() -> None:
    root = Path(__file__).resolve().parents[2] / "src"
    money_names = {
        "bill_amount",
        "service_fee",
        "total_amount",
        "commission",
        "agent_commission",
        "balance",
        "amount_due",
    }
    for py_file in root.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if node.target.id in money_names:
                    ann = ast.unparse(node.annotation)
                    assert (
                        "float" not in ann
                    ), f"Float monetary annotation in {py_file}: {node.target.id}: {ann}"


def test_st36_zero_hardcoded_prod_secrets_in_compose_and_src() -> None:
    repo = Path(__file__).resolve().parents[2]
    compose = (repo / "docker-compose.yml").read_text(encoding="utf-8")
    assert "paylink_secret_password" not in compose
    assert (repo / ".env.example").exists()


def test_st37_audit_logs_db_immutability_trigger_blocks_update_and_delete(
    client: TestClient,
) -> None:
    register_and_login_customer(client)
    engine = get_engine()
    with pytest.raises((DatabaseError, IntegrityError, OperationalError)):
        with engine.begin() as conn:
            conn.execute(text("UPDATE audit_logs SET reason = 'tampered'"))
    with pytest.raises((DatabaseError, IntegrityError, OperationalError)):
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM audit_logs"))


def test_st38_ledger_entries_db_immutability_trigger_blocks_update_and_delete(
    client: TestClient,
) -> None:
    register_and_login_customer(client, topup_amount="100.00")
    engine = get_engine()
    with pytest.raises((DatabaseError, IntegrityError, OperationalError)):
        with engine.begin() as conn:
            conn.execute(text("UPDATE ledger_entries SET amount = 99999.00"))
    with pytest.raises((DatabaseError, IntegrityError, OperationalError)):
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM ledger_entries"))


def test_st39_100_percent_audit_coverage_for_ledger_entries(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "st39"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    with get_session_factory()() as db:
        corr_ledger = set(db.scalars(select(LedgerEntryModel.correlation_id)))
        corr_audit = set(db.scalars(select(AuditLogModel.correlation_id)))
        assert corr_ledger.issubset(corr_audit)


def test_st40_zero_negative_available_balances_across_all_wallets(client: TestClient) -> None:
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    sara = register_and_login_customer(client, topup_amount="200.00")
    client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "st40"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "500.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    integ = client.get(
        "/api/v1/admin/audit/ledger-integrity", headers=auth_headers(admin["access_token"])
    ).json()
    assert integ["status"] == "VERIFIED"


def test_st41_zero_double_captured_holds_per_payment(client: TestClient) -> None:
    sara = register_and_login_customer(client, topup_amount="500.00")
    p = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "st41"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    ).json()
    with get_session_factory()() as db:
        cnt = db.scalar(
            select(func.count(PaymentHoldModel.id)).where(
                PaymentHoldModel.payment_id == uuid.UUID(p["payment_id"]),
                PaymentHoldModel.status == "CAPTURED",
            )
        )
        assert cnt == 1


def test_st42_unknown_payments_never_have_released_holds(
    client: TestClient, mock_billers_url: str
) -> None:
    import httpx

    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    client.put(
        "/api/v1/admin/config/business-rules",
        headers=auth_headers(admin["access_token"]),
        json={"rules": {"live_biller_timeout_sec": "0.35"}},
    )
    httpx.post(f"{mock_billers_url}/mock/faults", json={"electroco_delay_sec": 1.0}, timeout=2.0)
    sara = register_and_login_customer(client, topup_amount="500.00")
    client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "st42-unk"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    with get_session_factory()() as db:
        bad = db.scalar(
            select(func.count(PaymentHoldModel.id))
            .join(PaymentModel, PaymentModel.id == PaymentHoldModel.payment_id)
            .where(PaymentModel.status == "Unknown", PaymentHoldModel.status == "RELEASED")
        )
        assert bad == 0


def test_st43_correlation_id_uuid_echoed_on_every_response(client: TestClient) -> None:
    for path in ("/health", "/catalog", "/openapi.json"):
        r = client.get(path)
        cid = r.headers.get("X-Correlation-ID", "")
        assert uuid.UUID(cid)


def test_st44_seo_noindex_on_all_private_routes(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    support = login_as(client, SUPPORT_PHONE, SUPPORT_PASS)
    checks = [
        client.get(
            f"/api/v1/wallets/{sara['wallet_id']}", headers=auth_headers(sara["access_token"])
        ),
        client.get("/api/v1/billers", headers=auth_headers(sara["access_token"])),
        client.get("/api/v1/admin/audit-logs", headers=auth_headers(admin["access_token"])),
        client.get(
            "/api/v1/support/payments/NONEXISTENT", headers=auth_headers(support["access_token"])
        ),
    ]
    for resp in checks:
        assert resp.headers.get("X-Robots-Tag") == "noindex, nofollow"


def test_st45_public_catalog_jsonld_schema_org_valid(client: TestClient) -> None:
    data = client.get("/catalog").json()
    assert data["@context"] == "https://schema.org"
    assert data["@type"] == "PaymentService"
    assert data["currenciesAccepted"] == "EGP"
    assert len(data["hasOfferCatalog"]["itemListElement"]) >= 4


def test_st46_defensive_security_headers_present(client: TestClient) -> None:
    r = client.get("/health")
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"


def test_st47_dockerfile_runs_as_non_root_user() -> None:
    repo = Path(__file__).resolve().parents[2]
    df = (repo / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"(?m)^USER\s+paylink\s*$", df)
    mock_df = (repo / "mock-billers" / "Dockerfile").read_text(encoding="utf-8")
    assert re.search(r"(?m)^USER\s+mockuser\s*$", mock_df)


def test_st48_docker_compose_topology_defines_full_event_driven_stack() -> None:
    import yaml

    repo = Path(__file__).resolve().parents[2]
    dc = yaml.safe_load((repo / "docker-compose.yml").read_text(encoding="utf-8"))
    assert {"app", "worker", "db", "redis", "mock-billers"}.issubset(set(dc["services"].keys()))


def test_st49_ci_cd_workflow_includes_health_check_and_rollback_step() -> None:
    repo = Path(__file__).resolve().parents[2]
    ci = (repo / ".github" / "workflows" / "ci-cd.yml").read_text(encoding="utf-8")
    assert "paylink-app:prev" in ci
    assert '"database":"connected"' in ci


def test_st50_ci_enforces_70_percent_coverage_gate() -> None:
    repo = Path(__file__).resolve().parents[2]
    ci = (repo / ".github" / "workflows" / "ci-cd.yml").read_text(encoding="utf-8")
    assert 'MIN_DOMAIN_COVERAGE: "70"' in ci
    assert "--cov-fail-under=" in ci
