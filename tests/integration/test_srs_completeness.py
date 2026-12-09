"""Tests for US-35 per-biller health isolation, US-37 agent onboarding, and US-13/US-30 worker scheduler."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import httpx
from fastapi.testclient import TestClient
from src.infrastructure.database import get_session_factory
from src.infrastructure.models import PaymentModel
from src.infrastructure.worker import run_netco_batch_export_cycle, run_unknown_requery_cycle

from tests.conftest import auth_headers, login_as, register_and_login_customer

ADMIN_PHONE = "+201000000001"
ADMIN_PASS = "PayLinkAdmin#2026"


def test_us35_per_biller_health_isolation_on_aquaco_outage(
    client: TestClient, mock_billers_url: str
) -> None:
    httpx.post(f"{mock_billers_url}/mock/faults", json={"aquaco_down": True}, timeout=2.0)
    try:
        r_health = client.get("/health?include_billers=true")
        assert r_health.status_code == 200
        body = r_health.json()
        assert body["database"] == "connected"
        assert body["billers"]["ELECTROCO"] == "up"
        assert body["billers"]["AQUACO"] == "degraded"
        assert body["billers"]["NETCO"] == "batch_ready"

        r_billers = client.get("/health/billers")
        assert r_billers.status_code == 200
        assert r_billers.json()["billers"]["AQUACO"] == "degraded"
        assert r_billers.json()["billers"]["ELECTROCO"] == "up"
    finally:
        httpx.post(f"{mock_billers_url}/mock/faults", json={"aquaco_down": False}, timeout=2.0)


def test_us37_admin_onboards_new_agent_terminal_and_blocks_non_admin(client: TestClient) -> None:
    sara = register_and_login_customer(client)
    forbidden = client.post(
        "/api/v1/admin/agents",
        headers=auth_headers(sara["access_token"]),
        json={
            "national_id": "29505051234567",
            "full_name": "Agent Test",
            "phone_number": "+201099887766",
            "password": "AgentPassword#2026",
            "terminal_id": "TERM-CAIRO-042",
            "shop_name": "El-Salam POS",
        },
    )
    assert forbidden.status_code == 403

    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)
    created = client.post(
        "/api/v1/admin/agents",
        headers=auth_headers(admin["access_token"]),
        json={
            "national_id": "29505051234567",
            "full_name": "Agent Test",
            "phone_number": "+201099887766",
            "password": "AgentPassword#2026",
            "terminal_id": "TERM-CAIRO-042",
            "shop_name": "El-Salam POS",
        },
    )
    assert created.status_code == 201
    data = created.json()
    assert data["terminal_id"] == "TERM-CAIRO-042"
    assert data["role"] == "AGENT"

    dup = client.post(
        "/api/v1/admin/agents",
        headers=auth_headers(admin["access_token"]),
        json={
            "national_id": "29505051234568",
            "full_name": "Agent Dup",
            "phone_number": "+201099887767",
            "password": "AgentPassword#2026",
            "terminal_id": "TERM-CAIRO-042",
            "shop_name": "Dup POS",
        },
    )
    assert dup.status_code == 409


def test_us13_and_us30_worker_scheduler_requeries_unknown_and_exports_netco(
    app_and_client: tuple, mock_billers_url: str
) -> None:
    app, client = app_and_client
    sara = register_and_login_customer(client, topup_amount="1000.00")
    admin = login_as(client, ADMIN_PHONE, ADMIN_PASS)

    client.put(
        "/api/v1/admin/config/business-rules",
        headers=auth_headers(admin["access_token"]),
        json={"rules": {"live_biller_timeout_sec": "0.35"}, "reason": "Worker requery test"},
    )
    httpx.post(f"{mock_billers_url}/mock/faults", json={"electroco_delay_sec": 1.0}, timeout=2.0)
    resp = client.post(
        "/api/v1/payments",
        headers=auth_headers(sara["access_token"], **{"Idempotency-Key": "worker-unk-1"}),
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    httpx.post(f"{mock_billers_url}/mock/faults", json={"electroco_delay_sec": 0.0}, timeout=2.0)
    assert resp.status_code == 202
    ref = resp.json()["reference_number"]

    # Too early (< 1 minute): scheduler skips
    with get_session_factory()() as db:
        early = run_unknown_requery_cycle(
            db, payment_service=app.state.payment_service, now=datetime.now(UTC)
        )
        assert early == 0

        # Wait for mock-billers 1.0s delay to finish recording PAID, then simulate +2 minutes elapsed
        time.sleep(0.8)
        future = datetime.now(UTC) + timedelta(minutes=2)
        processed = run_unknown_requery_cycle(
            db, payment_service=app.state.payment_service, now=future
        )
        assert processed == 1
        row = db.query(PaymentModel).filter_by(reference_number=ref).one()
        assert row.retry_count == 1
        assert row.status == "Completed"

        batch = run_netco_batch_export_cycle(db, payment_service=app.state.payment_service)
        assert "csv_content" in batch
