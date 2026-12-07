"""Shared pytest fixtures: live mock-billers uvicorn server, isolated Postgres/SQLite DB, auth helpers."""

from __future__ import annotations

import importlib.util
import os
import socket
import threading
import time
from collections.abc import Generator
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient
from sqlalchemy import text
from src.core.config import Settings, get_settings
from src.infrastructure import models  # noqa: F401
from src.infrastructure.database import (
    Base,
    ensure_immutability_triggers,
    get_engine,
    get_session_factory,
    reset_engine,
)
from src.infrastructure.seed import seed_initial_data
from src.main import create_app
from src.modules.biller_integration.application.factory import BillerAdapterFactory


def _load_mock_billers_app() -> Any:
    mock_path = Path(__file__).resolve().parents[1] / "mock-billers" / "main.py"
    spec = importlib.util.spec_from_file_location("paylink_mock_billers_main", mock_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.app


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="session")
def mock_billers_url() -> Generator[str, None, None]:
    """Start real mock-billers FastAPI server on a free localhost port for genuine HTTP/SOAP tests."""
    mock_app = _load_mock_billers_app()
    port = _find_free_port()
    config = uvicorn.Config(mock_app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 10.0
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base_url}/health", timeout=0.5)
            if r.status_code == 200:
                break
        except Exception:
            time.sleep(0.05)
    yield base_url
    server.should_exit = True
    thread.join(timeout=3.0)


@pytest.fixture()
def app_and_client(
    tmp_path: Path,
    mock_billers_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[tuple[Any, TestClient], None, None]:
    """Provide isolated DB (PostgreSQL 16 in CI or per-test SQLite locally) + seeded FastAPI TestClient."""
    httpx.post(f"{mock_billers_url}/mock/reset", timeout=2.0)
    BillerAdapterFactory.clear_custom_registry()

    env_db = os.getenv("DATABASE_URL", "")
    use_postgres = env_db.startswith("postgresql")
    db_url = env_db if use_postgres else f"sqlite:///{tmp_path / 'paylink_test.db'}"

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("MOCK_BILLERS_URL", mock_billers_url)
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-256bit-jwt-signing-secret-key-paylink-2026")
    monkeypatch.setenv("TOPUPNET_WEBHOOK_SECRET", "topupnet-dev-webhook-signing-key")
    monkeypatch.setenv("REDIS_URL", "")
    get_settings.cache_clear()

    engine = reset_engine(db_url)
    Base.metadata.create_all(bind=engine)
    ensure_immutability_triggers(engine)

    if use_postgres:
        # Clean all 17 tables rapidly while keeping alembic_version & immutability triggers intact
        table_names = ", ".join(t.name for t in reversed(Base.metadata.sorted_tables))
        with engine.begin() as conn:
            conn.execute(text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE"))

    with get_session_factory()() as db:
        seed_initial_data(db)

    settings = Settings(
        database_url=db_url,
        mock_billers_url=mock_billers_url,
        jwt_secret_key="test-only-256bit-jwt-signing-secret-key-paylink-2026",
        topupnet_webhook_secret="topupnet-dev-webhook-signing-key",
        redis_url="",
    )
    app = create_app(settings=settings, auto_bootstrap_db=False)
    with TestClient(app) as client:
        yield app, client

    BillerAdapterFactory.clear_custom_registry()
    get_settings.cache_clear()
    get_engine().dispose()


@pytest.fixture()
def client(app_and_client: tuple[Any, TestClient]) -> TestClient:
    return app_and_client[1]


def login_as(client: TestClient, phone_number: str, password: str) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"phone_number": phone_number, "password": password},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def auth_headers(token: str, **extra: str) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    headers.update(extra)
    return headers


def register_and_login_customer(
    client: TestClient,
    *,
    national_id: str = "29801011234567",
    full_name: str = "Sara Ahmed",
    phone_number: str = "+201012345678",
    password: str = "SaraPass#2026",
    topup_amount: str | None = None,
    locale: str = "en-US",
) -> dict[str, Any]:
    reg = client.post(
        "/api/v1/accounts/register",
        json={
            "national_id": national_id,
            "full_name": full_name,
            "phone_number": phone_number,
            "password": password,
            "locale": locale,
        },
    )
    assert reg.status_code == 201, reg.text
    info = login_as(client, phone_number, password)
    if topup_amount is not None:
        r_top = client.post(
            f"/api/v1/wallets/{info['wallet_id']}/topups",
            headers=auth_headers(
                info["access_token"], **{"Idempotency-Key": f"seed-topup-{phone_number}"}
            ),
            json={"amount": topup_amount, "source": "SIMULATED_CARD"},
        )
        assert r_top.status_code == 201, r_top.text
    return info
