"""Integration tests for /api/v1/accounts/me, /api/v1/notifications, and /api/v1/refund-requests/me."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, register_and_login_customer


def test_profile_me_and_locale_update_us40(client: TestClient) -> None:
    user = register_and_login_customer(client)
    hdrs = auth_headers(user["access_token"])

    r_get = client.get("/api/v1/accounts/me", headers=hdrs)
    assert r_get.status_code == 200
    profile = r_get.json()
    assert profile["user_id"] == user["user_id"]
    assert profile["role"] == "CUSTOMER"
    assert profile["verification_level"] == "BASIC"
    assert "******" in profile["national_id_masked"]
    assert profile["available_balance"] == "0.00"

    r_patch = client.patch(
        "/api/v1/accounts/me",
        headers=hdrs,
        json={"full_name": "Updated Customer Name", "locale": "ar-EG"},
    )
    assert r_patch.status_code == 200
    updated = r_patch.json()
    assert updated["full_name"] == "Updated Customer Name"
    assert updated["locale"] == "ar-EG"

    r_bad = client.patch("/api/v1/accounts/me", headers=hdrs, json={"locale": "fr-FR"})
    assert r_bad.status_code == 422


def test_notifications_and_my_refund_requests_anti_idor(client: TestClient) -> None:
    alice = register_and_login_customer(client)
    bob = register_and_login_customer(
        client,
        national_id="29901019998877",
        full_name="Bob Mansour",
        phone_number="+201199887766",
    )

    r_alice = client.get("/api/v1/notifications", headers=auth_headers(alice["access_token"]))
    assert r_alice.status_code == 200
    assert "notifications" in r_alice.json()

    r_ref = client.get("/api/v1/refund-requests/me", headers=auth_headers(alice["access_token"]))
    assert r_ref.status_code == 200
    assert r_ref.json()["refund_requests"] == []

    # Top up Alice, pay ElectroCo, open dispute, ensure Bob cannot see Alice's refund request
    client.post(
        f"/api/v1/wallets/{alice['wallet_id']}/topups",
        headers={**auth_headers(alice["access_token"]), "Idempotency-Key": "top-alice-me-1"},
        json={"amount": "500.00", "source": "SIMULATED_CARD"},
    )
    r_pay = client.post(
        "/api/v1/payments",
        headers={**auth_headers(alice["access_token"]), "Idempotency-Key": "pay-alice-me-1"},
        json={
            "biller_code": "ELECTROCO",
            "bill_amount": "100.00",
            "customer_inputs": {"meter_number": "123456789"},
        },
    )
    assert r_pay.status_code == 200
    payment_id = r_pay.json()["payment_id"]

    r_disp = client.post(
        f"/api/v1/payments/{payment_id}/refund-requests",
        headers=auth_headers(alice["access_token"]),
        json={"reason": "Test dispute tracking"},
    )
    assert r_disp.status_code == 201

    r_alice_refs = client.get(
        "/api/v1/refund-requests/me", headers=auth_headers(alice["access_token"])
    )
    assert r_alice_refs.json()["count"] == 1
    assert r_alice_refs.json()["refund_requests"][0]["payment_id"] == payment_id

    r_bob_refs = client.get("/api/v1/refund-requests/me", headers=auth_headers(bob["access_token"]))
    assert r_bob_refs.json()["count"] == 0


def test_email_login_owner_admin_and_register_without_national_id(client: TestClient) -> None:
    # All seeded team admins (plus platform admin) share the unified admin password
    for identifier, expected_email in (
        ("admin@paylink.eg", "admin@paylink.eg"),
        ("modihashim2006@gmail.com", "modihashim2006@gmail.com"),
        ("medotemo2000@gmail.com", "medotemo2000@gmail.com"),
        ("Johnsameh1448@gmail.com", "johnsameh1448@gmail.com"),
    ):
        r_admin = client.post(
            "/api/v1/auth/login",
            json={"identifier": identifier, "password": "PayLinkAdmin#2026"},
        )
        assert r_admin.status_code == 200, f"Login failed for {identifier}: {r_admin.text}"
        admin_data = r_admin.json()
        assert admin_data["role"] == "ADMIN"
        assert admin_data["email"] == expected_email

    # Customer self-registers with email + local 01x phone, NO national_id
    r_reg = client.post(
        "/api/v1/accounts/register",
        json={
            "full_name": "Nadia Hassan",
            "email": "nadia@example.com",
            "phone_number": "01055667788",
            "password": "NadiaPass#2026",
        },
    )
    assert r_reg.status_code == 201
    reg = r_reg.json()
    assert reg["email"] == "nadia@example.com"
    assert reg["phone_number"] == "+201055667788"

    # Can log in with email OR local phone
    r_login_email = client.post(
        "/api/v1/auth/login",
        json={"identifier": "NADIA@EXAMPLE.COM", "password": "NadiaPass#2026"},
    )
    assert r_login_email.status_code == 200
    r_login_local = client.post(
        "/api/v1/auth/login",
        json={"identifier": "01055667788", "password": "NadiaPass#2026"},
    )
    assert r_login_local.status_code == 200


def test_seed_syncs_existing_team_admin_role_and_password(client: TestClient) -> None:
    from sqlalchemy import select
    from src.core.security import hash_password
    from src.infrastructure.database import get_session_factory
    from src.infrastructure.models import UserModel
    from src.infrastructure.seed import seed_initial_data

    session_factory = get_session_factory()
    with session_factory() as db:
        owner = db.scalar(select(UserModel).where(UserModel.email == "modihashim2006@gmail.com"))
        mohamed = db.scalar(select(UserModel).where(UserModel.email == "medotemo2000@gmail.com"))
        assert owner is not None and mohamed is not None
        # Simulate pre-existing legacy password and demoted/blocked teammate row
        owner.password_hash = hash_password("12345678")
        mohamed.role = "CUSTOMER"
        mohamed.verification_level = "BASIC"
        mohamed.status = "BLOCKED"
        db.commit()

        seed_initial_data(db)

    r_old = client.post(
        "/api/v1/auth/login",
        json={"identifier": "modihashim2006@gmail.com", "password": "12345678"},
    )
    assert r_old.status_code == 401

    r_new = client.post(
        "/api/v1/auth/login",
        json={"identifier": "medotemo2000@gmail.com", "password": "PayLinkAdmin#2026"},
    )
    assert r_new.status_code == 200
    tok = r_new.json()["access_token"]
    me = client.get("/api/v1/accounts/me", headers=auth_headers(tok)).json()
    assert me["role"] == "ADMIN"
    assert me["status"] == "ACTIVE"
    assert me["verification_level"] == "VERIFIED"
