"""Notification Observers (SMS, Push, Email) wired with Command-Pattern 3-retry resilience."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import UTC, datetime

import httpx
from sqlalchemy.orm import Session, sessionmaker

from src.infrastructure.database import get_session_factory
from src.infrastructure.models import NotificationModel
from src.modules.notifications.domain.observer_command import (
    BilingualTemplateRenderer,
    DomainEvent,
    IPaymentEventObserver,
    NotificationChannel,
    PaymentCompletedEvent,
    PaymentFailedAndRefundedEvent,
    RetryNotificationCommand,
)


def _render_event(event: DomainEvent) -> tuple[uuid.UUID, uuid.UUID, str, str, str] | None:
    if isinstance(event, PaymentCompletedEvent):
        msg = BilingualTemplateRenderer.render_completed(
            locale=event.locale,
            biller_name=event.biller_name,
            bill_amount=event.bill_amount,
            total_amount=event.total_amount,
            reference_number=event.reference_number,
        )
        return (
            event.payment_id,
            event.user_id,
            event.recipient_phone,
            "PAYMENT_COMPLETED",
            msg,
        )
    if isinstance(event, PaymentFailedAndRefundedEvent):
        msg = BilingualTemplateRenderer.render_failed_refunded(
            locale=event.locale,
            biller_name=event.biller_name,
            total_amount=event.total_amount,
            reference_number=event.reference_number,
            reason=event.reason,
        )
        return (
            event.payment_id,
            event.user_id,
            event.recipient_phone,
            "PAYMENT_FAILED_REFUNDED",
            msg,
        )
    return None


class _BaseChannelObserver(IPaymentEventObserver):
    channel: NotificationChannel

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session] | None = None,
        gateway_url: str,
        max_retries: int = 3,
        http_client: httpx.Client | None = None,
        sender_override: Callable[[str, str], None] | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._gateway_url = gateway_url.rstrip("/")
        self._max_retries = max_retries
        self._http_client = http_client
        self._sender_override = sender_override

    def _send_once(self, recipient: str, message: str) -> None:
        if self._sender_override is not None:
            self._sender_override(recipient, message)
            return
        endpoint = f"{self._gateway_url}/notifications/{self.channel.value.lower()}"
        client = self._http_client or httpx.Client(timeout=2.0)
        try:
            resp = client.post(endpoint, json={"to": recipient, "message": message}, timeout=2.0)
            if resp.status_code >= 400:
                raise RuntimeError(f"{self.channel.value} gateway HTTP {resp.status_code}")
        finally:
            if self._http_client is None:
                client.close()

    def on_event(self, event: DomainEvent) -> None:
        rendered = _render_event(event)
        if rendered is None:
            return
        payment_id, user_id, recipient, template_code, message = rendered
        notif_id = uuid.uuid4()
        cmd = RetryNotificationCommand(
            notification_id=notif_id,
            send_fn=lambda: self._send_once(recipient, message),
            max_retries=self._max_retries,
        )
        outcome = cmd.execute()
        sf = self._session_factory or get_session_factory()
        with sf() as db:
            db.add(
                NotificationModel(
                    id=notif_id,
                    payment_id=payment_id,
                    user_id=user_id,
                    channel=self.channel.value,
                    recipient_address=recipient,
                    template_code=template_code,
                    rendered_message=message,
                    delivery_status=outcome.final_status.value,
                    attempt_count=outcome.attempts_used,
                    last_error=outcome.last_error[:250] if outcome.last_error else None,
                    last_attempted_at=datetime.now(UTC),
                )
            )
            db.commit()


class SMSNotificationObserver(_BaseChannelObserver):
    channel = NotificationChannel.SMS


class PushNotificationObserver(_BaseChannelObserver):
    channel = NotificationChannel.PUSH


class EmailNotificationObserver(_BaseChannelObserver):
    channel = NotificationChannel.EMAIL
