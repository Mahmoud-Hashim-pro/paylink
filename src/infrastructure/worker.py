"""Standalone Event-Driven Worker & Background Scheduler (Redis Streams + Unknown Retries + NetCo Batch)."""

from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import UTC, datetime
from typing import Any

import redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.core.logging_config import configure_logging
from src.infrastructure.database import get_session_factory
from src.infrastructure.event_bus import EVENTS_STREAM_KEY, InMemoryEventBus
from src.infrastructure.models import PaymentModel
from src.modules.accounts_wallet.application.wallet_service import AccountsWalletService
from src.modules.biller_integration.application.factory import (
    BillerAdapterFactory,
    RequeryUnknownPaymentCommand,
)
from src.modules.fees_commissions.application.fee_service import FeeCommissionService
from src.modules.fraud_checks.application.fraud_service import FraudEvaluationService
from src.modules.payment_processing.application.payment_service import PaymentProcessingService

GROUP_NAME = "paylink-workers"
CONSUMER_NAME = "worker-1"


def _build_payment_service() -> PaymentProcessingService:
    cfg = get_settings()
    return PaymentProcessingService(
        wallet_service=AccountsWalletService(),
        fee_service=FeeCommissionService(),
        fraud_service=FraudEvaluationService(),
        adapter_factory=BillerAdapterFactory(settings=cfg),
        event_bus=InMemoryEventBus(),
    )


def run_unknown_requery_cycle(
    db: Session,
    *,
    payment_service: PaymentProcessingService,
    now: datetime | None = None,
) -> int:
    """FR-13: Automatically re-query Unknown payments according to +1m/+5m/+15m retry schedule."""
    current = now or datetime.now(UTC)
    schedule = RequeryUnknownPaymentCommand.RETRY_SCHEDULE_MINUTES
    rows = list(
        db.scalars(
            select(PaymentModel).where(
                PaymentModel.status == "Unknown",
                PaymentModel.retry_count < len(schedule),
            )
        )
    )
    processed = 0
    for row in rows:
        delay_min = schedule[row.retry_count]
        updated = (
            row.updated_at.replace(tzinfo=UTC)
            if row.updated_at.tzinfo is None
            else row.updated_at.astimezone(UTC)
        )
        if (current - updated).total_seconds() >= delay_min * 60:
            payment_service.requery_unknown_payment(
                db,
                reference_number=row.reference_number,
                correlation_id=row.correlation_id or str(uuid.uuid4()),
            )
            processed += 1
    return processed


def run_netco_batch_export_cycle(
    db: Session,
    *,
    payment_service: PaymentProcessingService,
) -> dict[str, Any]:
    """FR-30: Scheduled NetCo daily batch CSV export."""
    return payment_service.export_netco_batch(db)


def run_worker() -> None:
    logger = configure_logging()
    settings = get_settings()
    if not settings.redis_url:
        logger.info("REDIS_URL not configured; event worker running in standby mode.")
        return

    client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
    try:
        client.xgroup_create(EVENTS_STREAM_KEY, GROUP_NAME, id="0", mkstream=True)
    except redis.ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise

    payment_service = _build_payment_service()
    last_schedule_check = 0.0
    logger.info("PayLink Event-Driven Worker listening on stream '%s'.", EVENTS_STREAM_KEY)
    while True:
        try:
            entries = client.xreadgroup(
                groupname=GROUP_NAME,
                consumername=CONSUMER_NAME,
                streams={EVENTS_STREAM_KEY: ">"},
                count=10,
                block=5000,
            )
            for _stream_name, messages in entries:
                for msg_id, fields in messages:
                    event_type = fields.get("event_type", "UNKNOWN")
                    payload = json.loads(fields.get("payload", "{}"))
                    logger.info(
                        "Processed broker event %s (ref=%s, corr=%s)",
                        event_type,
                        payload.get("reference_number"),
                        payload.get("correlation_id"),
                    )
                    client.xack(EVENTS_STREAM_KEY, GROUP_NAME, msg_id)

            now_mono = time.monotonic()
            if now_mono - last_schedule_check >= 60.0:
                last_schedule_check = now_mono
                with get_session_factory()() as db:
                    run_unknown_requery_cycle(db, payment_service=payment_service)
        except Exception as exc:
            logging.getLogger("paylink.worker").warning("Worker loop error: %s", exc)
            time.sleep(2)


if __name__ == "__main__":
    run_worker()
