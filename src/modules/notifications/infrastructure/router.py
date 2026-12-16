"""FastAPI Router for Authenticated Customer & Staff Notification Inbox (US-22, US-23, US-40)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from src.infrastructure.database import get_db
from src.infrastructure.models import NotificationModel, PaymentModel, UserModel
from src.modules.accounts_wallet.infrastructure.auth_deps import get_current_user

router = APIRouter(tags=["Notifications & Receipts"])


@router.get(
    "/api/v1/notifications",
    summary="List SMS & Push Notification Deliveries (US-22 / US-23 / US-40)",
    responses={
        200: {
            "description": "Chronological SMS and Push delivery records with retry attempt counts.",
            "content": {
                "application/json": {
                    "example": {
                        "count": 2,
                        "notifications": [
                            {
                                "id": "11111111-aaaa-bbbb-cccc-222222222222",
                                "payment_id": "22222222-3333-4444-5555-666666666666",
                                "payment_reference": "PAY-20261216-88412A",
                                "channel": "SMS",
                                "recipient_address": "+201012345678",
                                "template_code": "PAYMENT_COMPLETED",
                                "rendered_message": "PayLink: Paid 202.50 EGP to ElectroCo.",
                                "delivery_status": "SENT",
                                "attempt_count": 1,
                                "last_error": None,
                                "created_at": "2026-12-16T17:00:00+00:00",
                            }
                        ],
                    }
                }
            },
        }
    },
)
def list_notifications(
    channel: str | None = Query(default=None, description="Filter by channel: SMS, PUSH, or EMAIL"),
    status: str | None = Query(
        default=None, description="Filter by delivery status: SENT, UNDELIVERED, PENDING"
    ),
    scope: str = Query(default="me", description="Use `me` (default) or `all` (SUPPORT/ADMIN)"),
    limit: int = Query(default=60, ge=1, le=200),
    actor: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Returns rendered bilingual SMS/Push notification receipts dispatched by the Observer &
    Command retry pipeline (up to 3 retries before `UNDELIVERED`).

    **Anti-IDOR:** Customers and Agents can only read their own notifications (`scope=me`).
    `SUPPORT` and `ADMIN` may pass `scope=all` to monitor platform-wide delivery health.
    **Read-only (`GET`).**
    """
    stmt = select(NotificationModel).order_by(desc(NotificationModel.created_at)).limit(limit)
    if not (scope == "all" and actor.role in ("SUPPORT", "ADMIN")):
        stmt = stmt.where(NotificationModel.user_id == actor.id)
    if channel:
        stmt = stmt.where(NotificationModel.channel == channel.upper().strip())
    if status:
        stmt = stmt.where(NotificationModel.delivery_status == status.upper().strip())

    rows = list(db.scalars(stmt))
    pay_map = (
        {
            p.id: p.reference_number
            for p in db.scalars(
                select(PaymentModel).where(PaymentModel.id.in_([r.payment_id for r in rows]))
            )
        }
        if rows
        else {}
    )
    items = [
        {
            "id": str(n.id),
            "payment_id": str(n.payment_id),
            "payment_reference": pay_map.get(n.payment_id, ""),
            "channel": n.channel,
            "recipient_address": n.recipient_address,
            "template_code": n.template_code,
            "rendered_message": n.rendered_message,
            "delivery_status": n.delivery_status,
            "attempt_count": n.attempt_count,
            "last_error": n.last_error,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]
    return {"count": len(items), "notifications": items}
