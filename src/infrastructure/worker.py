"""Standalone Event-Driven Worker consuming Redis Streams for Notifications & Reconciliation."""

from __future__ import annotations

import json
import logging
import time

import redis

from src.core.config import get_settings
from src.core.logging_config import configure_logging
from src.infrastructure.event_bus import EVENTS_STREAM_KEY

GROUP_NAME = "paylink-workers"
CONSUMER_NAME = "worker-1"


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
        except Exception as exc:
            logging.getLogger("paylink.worker").warning("Worker loop error: %s", exc)
            time.sleep(2)


if __name__ == "__main__":
    run_worker()
