"""PayLink FastAPI Application Factory — Clean Architecture Composition Root (OpenAPI 3.1)."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from src.core.config import Settings, get_settings
from src.core.exceptions import PayLinkError
from src.core.logging_config import configure_logging, scrub_sensitive_data
from src.core.middleware import CorrelationAndSecurityMiddleware
from src.infrastructure import models  # noqa: F401
from src.infrastructure.database import (
    Base,
    ensure_immutability_triggers,
    ensure_schema_extensions,
    get_db,
    get_engine,
    get_session_factory,
)
from src.infrastructure.event_bus import InMemoryEventBus, RedisStreamEventBus
from src.infrastructure.models import BillerModel
from src.infrastructure.seed import seed_initial_data
from src.modules.accounts_wallet.application.wallet_service import AccountsWalletService
from src.modules.accounts_wallet.infrastructure.router import router as accounts_router
from src.modules.biller_catalog.infrastructure.router import router as catalog_router
from src.modules.biller_integration.application.factory import BillerAdapterFactory
from src.modules.fees_commissions.application.fee_service import FeeCommissionService
from src.modules.fees_commissions.infrastructure.router import router as fees_router
from src.modules.fraud_checks.application.fraud_service import FraudEvaluationService
from src.modules.notifications.application.observers import (
    PushNotificationObserver,
    SMSNotificationObserver,
)
from src.modules.notifications.infrastructure.router import router as notifications_router
from src.modules.payment_processing.application.payment_service import PaymentProcessingService
from src.modules.payment_processing.infrastructure.router import router as payment_router
from src.modules.reconciliation.application.reconciliation_service import ReconciliationService
from src.modules.reconciliation.infrastructure.router import router as reconciliation_router


def _bootstrap_database() -> None:
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    ensure_schema_extensions(engine)
    ensure_immutability_triggers(engine)
    with get_session_factory()() as db:
        seed_initial_data(db)


def create_app(
    *,
    settings: Settings | None = None,
    http_client: httpx.Client | None = None,
    auto_bootstrap_db: bool = True,
) -> FastAPI:
    configure_logging()
    cfg = settings or get_settings()

    owned_http_client = http_client is None
    shared_http = http_client or httpx.Client(
        limits=httpx.Limits(max_connections=100, max_keepalive_connections=50),
        timeout=10.0,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
        if auto_bootstrap_db:
            _bootstrap_database()
        try:
            yield
        finally:
            if owned_http_client:
                shared_http.close()

    openapi_tags = [
        {
            "name": "Observability & Health",
            "description": (
                "Read-only (`GET`) system readiness probes verifying PostgreSQL 16 connectivity, "
                "Redis Streams broker status, and live per-biller reachability. Calling these "
                "endpoints never modifies application state."
            ),
        },
        {
            "name": "Accounts, Auth & Wallets",
            "description": (
                "Customer registration, JWT login/refresh, wallet balance & append-only ledger "
                "inspection, idempotent EGP top-ups, agent terminal onboarding, support KYC "
                "upgrades/freezes, and 0.00 EGP ledger integrity verification."
            ),
        },
        {
            "name": "Biller Catalog & SEO Discovery",
            "description": (
                "Public SEO JSON-LD catalog (`/catalog`, `/sitemap.xml`, `/robots.txt`), active "
                "biller lookup, and Admin biller CRUD including live ElectroCo `v1 <-> v2` "
                "version switching."
            ),
        },
        {
            "name": "Fees & Business Rules Configuration",
            "description": (
                "Read and hot-update Section 2.6 fees, daily KYC limits, velocity thresholds, and "
                "time-bounded zero-fee promotions at runtime without restarting containers."
            ),
        },
        {
            "name": "Payments, Callbacks, Support & Admin Analytics",
            "description": (
                "Live bill inquiry with server-computed fees, atomic idempotent bill settlement, "
                "TopUpNet HMAC webhooks, NetCo CSV batch export/ingest, support forensic "
                "timelines, dispute refunds, daily analytics, and immutable audit logs."
            ),
        },
        {
            "name": "Reconciliation & Discrepancies",
            "description": (
                "Nightly settlement CSV reconciliation against internal payment records and "
                "support resolution workflows for flagged discrepancies."
            ),
        },
        {
            "name": "Notifications & Receipts",
            "description": (
                "Read-only (`GET`) inbox of bilingual SMS and Push delivery receipts emitted by "
                "the Observer & Command 3-retry pipeline (US-22, US-23, US-40)."
            ),
        },
    ]

    application = FastAPI(
        title=cfg.app_name,
        version=cfg.app_version,
        description=(
            "## PayLink Interactive OpenAPI 3.1 Console\n\n"
            "PayLink is a Clean Architecture Egyptian utility bill-payment & digital wallet "
            "platform built across 8 isolated modules with exact `Decimal` append-only ledger "
            "accounting, Argon2id/JWT/RBAC security, and Redis Streams event workers.\n\n"
            "### Quick Guide to Testing Endpoints Here\n"
            "- **Blue (`GET`) endpoints** are **read-only** — they inspect live data without "
            "changing anything on the website.\n"
            "- **Green (`POST`) and Yellow/Orange (`PUT` / `PATCH`) endpoints** write directly "
            "to PostgreSQL 16 and immediately reflect in the web portal (`http://localhost:3000`).\n"
            "- **To test protected routes:** Call `POST /api/v1/auth/login` with your registered "
            "email or mobile number and password, copy `access_token`, click **Authorize** at the "
            "top right, and paste the token."
        ),
        openapi_version="3.1.0",
        openapi_tags=openapi_tags,
        lifespan=lifespan,
    )

    # Edge Middlewares: CORS (dev/frontend) + GZip + X-Correlation-ID + Security Headers + SEO X-Robots-Tag
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Correlation-ID", "X-Robots-Tag", "ETag"],
    )
    application.add_middleware(GZipMiddleware, minimum_size=500)
    application.add_middleware(CorrelationAndSecurityMiddleware)

    # Composition Root: Wire Clean Architecture Services & Event Bus (InMemory or Redis Broker)
    local_bus = InMemoryEventBus()
    sms_observer = SMSNotificationObserver(
        session_factory=None,
        gateway_url=cfg.mock_billers_url,
        max_retries=cfg.notification_max_retries,
        http_client=shared_http,
    )
    push_observer = PushNotificationObserver(
        session_factory=None,
        gateway_url=cfg.mock_billers_url,
        max_retries=cfg.notification_max_retries,
        http_client=shared_http,
    )
    local_bus.subscribe(sms_observer)
    local_bus.subscribe(push_observer)

    event_bus = (
        RedisStreamEventBus(cfg.redis_url, fallback_bus=local_bus) if cfg.redis_url else local_bus
    )

    wallet_service = AccountsWalletService()
    fee_service = FeeCommissionService()
    fraud_service = FraudEvaluationService()
    adapter_factory = BillerAdapterFactory(settings=cfg, http_client=shared_http)

    application.state.http_client = shared_http
    application.state.event_bus = event_bus
    application.state.adapter_factory = adapter_factory
    application.state.payment_service = PaymentProcessingService(
        wallet_service=wallet_service,
        fee_service=fee_service,
        fraud_service=fraud_service,
        adapter_factory=adapter_factory,
        event_bus=event_bus,
    )
    application.state.reconciliation_service = ReconciliationService(
        wallet_service=wallet_service,
        event_bus=event_bus,
    )

    # Global Scrubbed Exception Handlers (zero PII, password_hash, or raw JWT leaks — ST-18)
    @application.exception_handler(PayLinkError)
    async def _paylink_error_handler(request: Request, exc: PayLinkError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content={
                "error": {
                    "code": exc.code,
                    "message": scrub_sensitive_data(exc.message),
                    "details": scrub_sensitive_data(exc.details),
                    "correlation_id": getattr(request.state, "correlation_id", None),
                }
            },
        )

    @application.exception_handler(RequestValidationError)
    async def _validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        safe_errors = [
            {"loc": err.get("loc"), "msg": scrub_sensitive_data(str(err.get("msg")))}
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Request validation failed.",
                    "details": safe_errors,
                    "correlation_id": getattr(request.state, "correlation_id", None),
                }
            },
        )

    def _probe_billers(db: Session) -> dict[str, str]:
        billers = list(db.scalars(select(BillerModel).order_by(BillerModel.code)))
        statuses: dict[str, str] = {}
        client = application.state.http_client or httpx.Client(timeout=1.5)
        try:
            for b in billers:
                if not b.is_active:
                    statuses[b.code] = "disabled"
                elif b.protocol_type == "BATCH_CSV":
                    statuses[b.code] = "batch_ready"
                else:
                    probe_url = f"{cfg.mock_billers_url.rstrip('/')}/{b.code.lower()}/health"
                    try:
                        r = client.get(probe_url, timeout=0.5)
                        statuses[b.code] = "up" if r.status_code == 200 else "degraded"
                    except Exception:
                        statuses[b.code] = "degraded"
        finally:
            if application.state.http_client is None:
                client.close()
        return statuses

    # Endpoint 28: Deep /health & /health/billers (compact JSON matching CI Job 8 '"database":"connected"')
    @application.get(
        "/health",
        tags=["Observability & Health"],
        summary="Deep Core Health & Database Probe",
        responses={
            200: {
                "description": "Core API and PostgreSQL database are healthy.",
                "content": {
                    "application/json": {
                        "example": {
                            "app": "healthy",
                            "database": "connected",
                            "version": "2.0.0",
                            "broker": "redis",
                            "billers": {
                                "AQUACO": "up",
                                "ELECTROCO": "up",
                                "NETCO": "batch_ready",
                                "TOPUPNET": "up",
                            },
                        }
                    }
                },
            },
            503: {
                "description": "Database connection check failed (`database: disconnected`).",
            },
        },
    )
    def deep_health(
        include_billers: bool = False,
        db: Session = Depends(get_db),
    ) -> JSONResponse:
        """Checks whether the PayLink API can execute `SELECT 1` against PostgreSQL 16 and reports
        whether the Redis event broker is active.

        **Does this change anything in the web app?** No — this is a **read-only `GET`** probe.
        Toggling `include_billers` between `false` and `true` only controls whether this single
        response also checks live biller reachability; it never alters server configuration.

        **How to test:** Click **Try it out**, optionally set `include_billers` to `true`, and
        click **Execute**. Expect HTTP `200` with `"database": "connected"`.
        """
        db_status = "connected"
        http_code = 200
        try:
            db.execute(text("SELECT 1"))
        except Exception:
            db_status = "disconnected"
            http_code = 503
        body: dict[str, Any] = {
            "app": "healthy" if db_status == "connected" else "degraded",
            "database": db_status,
            "version": cfg.app_version,
            "broker": "redis" if cfg.redis_url else "in_memory",
        }
        if include_billers:
            body["billers"] = _probe_billers(db)
        return JSONResponse(status_code=http_code, content=body)

    @application.get(
        "/health/billers",
        tags=["Observability & Health"],
        summary="Per-Biller Live Reachability Probe",
        responses={
            200: {
                "description": "Independent live status for every configured utility biller.",
                "content": {
                    "application/json": {
                        "example": {
                            "app": "healthy",
                            "billers": {
                                "AQUACO": "up",
                                "ELECTROCO": "up",
                                "NETCO": "batch_ready",
                                "TOPUPNET": "up",
                            },
                        }
                    }
                },
            }
        },
    )
    def billers_health(db: Session = Depends(get_db)) -> dict[str, Any]:
        """Independently pings each active external biller (`/{biller}/health`) to confirm fault
        isolation (US-35).

        **Website usage:** The Landing Page catalog cards read this endpoint to render live `up`,
        `batch_ready`, `degraded`, or `disabled` badges per biller.

        **How to test:** Click **Try it out** → **Execute** (no authentication required).
        """
        return {"app": "healthy", "billers": _probe_billers(db)}

    # Register all 8 bounded module routers (28+ REST endpoints)
    application.include_router(accounts_router)
    application.include_router(catalog_router)
    application.include_router(fees_router)
    application.include_router(payment_router)
    application.include_router(reconciliation_router)
    application.include_router(notifications_router)

    return application


app = create_app()
