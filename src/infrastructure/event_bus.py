"""Event-Driven Architecture Evolution: In-Memory Event Bus & Redis Streams Broker Bus."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from decimal import Decimal
from typing import Any

import redis

from src.modules.notifications.domain.observer_command import (
    DomainEvent,
    IDomainEventBus,
    IPaymentEventObserver,
)

logger = logging.getLogger("paylink.event_bus")
EVENTS_STREAM_KEY = "paylink:domain_events"


def _json_default(obj: Any) -> str:
    if isinstance(obj, Decimal):
        return f"{obj:.2f}"
    return str(obj)


class InMemoryEventBus(IDomainEventBus):
    """Synchronous/in-process observer bus with strict fault isolation (Hard Case #5 safe)."""

    def __init__(self) -> None:
        self._observers: list[IPaymentEventObserver] = []

    def subscribe(self, observer: IPaymentEventObserver) -> None:
        self._observers.append(observer)

    def publish(self, event: DomainEvent) -> None:
        for observer in self._observers:
            try:
                observer.on_event(event)
            except Exception as exc:
                # Hard Case #5: Notification/observer failure NEVER rolls back payment settlement!
                logger.warning("Observer %s failed safely: %s", type(observer).__name__, exc)


class RedisStreamEventBus(IDomainEventBus):
    """Broker-backed Event Bus (Phase 2 Architecture Evolution: Notifications & Reconciliation)."""

    def __init__(self, redis_url: str, fallback_bus: InMemoryEventBus | None = None) -> None:
        self._redis_url = redis_url
        self._fallback_bus = fallback_bus or InMemoryEventBus()
        self._client = redis.Redis.from_url(redis_url, decode_responses=True, socket_timeout=2)

    def subscribe(self, observer: IPaymentEventObserver) -> None:
        self._fallback_bus.subscribe(observer)

    def publish(self, event: DomainEvent) -> None:
        payload = json.dumps(asdict(event), default=_json_default)
        try:
            self._client.xadd(
                EVENTS_STREAM_KEY,
                {"event_type": event.event_type, "payload": payload},
                maxlen=10000,
                approximate=True,
            )
        except Exception as exc:
            logger.warning(
                "Redis stream publish degraded (%s); using local observer fallback.", exc
            )
        # Dispatch local observers as well so synchronous API responses reflect persisted notification rows
        self._fallback_bus.publish(event)
