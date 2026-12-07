"""PayLink Interactive Demo CLI Client (Python + httpx — uses live PayLink FastAPI backend)."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from typing import Any

import httpx


def _print_json(title: str, resp: httpx.Response) -> dict[str, Any]:
    print(f"\n=== {title} [HTTP {resp.status_code}] ===")
    try:
        data = resp.json()
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return data if isinstance(data, dict) else {}
    except Exception:
        print(resp.text)
        return {}


def run_demo(base_url: str) -> None:
    base = base_url.rstrip("/")
    with httpx.Client(base_url=base, timeout=15.0) as client:
        _print_json("1. Deep Health Check (/health)", client.get("/health"))

        phone = f"+2010{uuid.uuid4().int % 100000000:08d}"
        nid = f"29801{uuid.uuid4().int % 1000000000:09d}"
        reg = _print_json(
            "2. Register Customer (BASIC KYC)",
            client.post(
                "/api/v1/accounts/register",
                json={
                    "national_id": nid,
                    "full_name": "Sara Demo",
                    "phone_number": phone,
                    "password": "DemoPassword#2026",
                },
            ),
        )
        if not reg.get("wallet_id"):
            sys.exit(1)

        login = _print_json(
            "3. Login (Argon2id + HS256 JWT)",
            client.post(
                "/api/v1/auth/login", json={"phone_number": phone, "password": "DemoPassword#2026"}
            ),
        )
        token = login["access_token"]
        wallet_id = login["wallet_id"]
        hdr = {"Authorization": f"Bearer {token}"}

        _print_json(
            "4. Top-Up Wallet (+1000.00 EGP)",
            client.post(
                f"/api/v1/wallets/{wallet_id}/topups",
                headers={**hdr, "Idempotency-Key": f"cli-top-{uuid.uuid4().hex[:8]}"},
                json={"amount": "1000.00", "source": "SIMULATED_CARD"},
            ),
        )

        _print_json(
            "5. Bill Inquiry (ElectroCo Meter 123456789)",
            client.post(
                "/api/v1/bills/inquire",
                headers=hdr,
                json={"biller_code": "ELECTROCO", "customer_inputs": {"meter_number": "123456789"}},
            ),
        )

        idem_pay = f"cli-pay-{uuid.uuid4().hex[:8]}"
        _print_json(
            "6. Pay ElectroCo Bill (350.00 + 2.50 fee = 352.50 EGP)",
            client.post(
                "/api/v1/payments",
                headers={**hdr, "Idempotency-Key": idem_pay},
                json={
                    "biller_code": "ELECTROCO",
                    "bill_amount": "350.00",
                    "customer_inputs": {"meter_number": "123456789"},
                },
            ),
        )

        _print_json(
            "7. Idempotent Retry (Hard Case #1 — Same Key -> Zero Double Charge)",
            client.post(
                "/api/v1/payments",
                headers={**hdr, "Idempotency-Key": idem_pay},
                json={
                    "biller_code": "ELECTROCO",
                    "bill_amount": "350.00",
                    "customer_inputs": {"meter_number": "123456789"},
                },
            ),
        )

        _print_json(
            "8. AquaCo Overpayment Refusal & Automatic Hold Release (Hard Case #3)",
            client.post(
                "/api/v1/payments",
                headers={**hdr, "Idempotency-Key": f"cli-aqua-{uuid.uuid4().hex[:8]}"},
                json={
                    "biller_code": "AQUACO",
                    "bill_amount": "350.00",
                    "customer_inputs": {"account_number": "WATER-001"},
                },
            ),
        )

        _print_json(
            "9. Final Wallet Balance (Computed Strictly from Append-Only Ledger)",
            client.get(f"/api/v1/wallets/{wallet_id}", headers=hdr),
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="PayLink Backend Interactive Demo CLI")
    parser.add_argument("--base-url", default="http://localhost:8000", help="PayLink API base URL")
    args = parser.parse_args()
    run_demo(args.base_url)


if __name__ == "__main__":
    main()
