"""FastAPI Router for Payments, Inquiry, Webhooks, NetCo Batch, Disputes, Support Forensics & Reports."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from src.core.decimal_utils import format_egp, parse_strict_egp_input
from src.infrastructure.database import get_db
from src.infrastructure.models import (
    BillerModel,
    BillerServiceModel,
    PaymentModel,
    RefundRequestModel,
    UserModel,
)
from src.modules.accounts_wallet.infrastructure.auth_deps import (
    get_correlation_id,
    get_current_user,
    require_roles,
)
from src.modules.payment_processing.application.payment_service import PaymentProcessingService

router = APIRouter(tags=["Payments, Callbacks, Support & Admin Analytics"])


def _get_payment_service(request: Request) -> PaymentProcessingService:
    return request.app.state.payment_service


class InquireBillRequest(BaseModel):
    biller_code: str = Field(..., examples=["ELECTROCO"])
    service_code: str | None = Field(default=None, examples=["ELECTROCO_BILL"])
    customer_inputs: dict[str, Any] = Field(
        default_factory=dict, examples=[{"account_number": "1234567890"}]
    )
    quote_amount: Decimal | None = Field(default=None, examples=["200.00"])

    @field_validator("quote_amount", mode="before")
    @classmethod
    def _validate_quote_amt(cls, v: Any) -> Decimal | None:
        if v is None:
            return None
        return parse_strict_egp_input(v)


class PayBillRequest(BaseModel):
    # Extra client fields (e.g., tampered 'service_fee' or 'fee') are accepted & explicitly IGNORED server-side!
    model_config = ConfigDict(extra="ignore")

    biller_code: str = Field(..., examples=["ELECTROCO"])
    service_code: str | None = Field(default=None, examples=["ELECTROCO_BILL"])
    bill_amount: Decimal = Field(..., examples=["200.00"])
    customer_inputs: dict[str, Any] = Field(
        default_factory=dict, examples=[{"account_number": "1234567890"}]
    )
    customer_id: uuid.UUID | None = Field(default=None, examples=[None])

    @field_validator("bill_amount", mode="before")
    @classmethod
    def _validate_bill_amount(cls, v: Any) -> Decimal:
        amt = parse_strict_egp_input(v)
        if amt <= Decimal("0.00"):
            raise ValueError("bill_amount must be strictly positive.")
        return amt


class RefundRequestBody(BaseModel):
    reason: str = Field(..., examples=["Meter credit did not reflect after 24 hours"])


class ApproveRefundBody(BaseModel):
    notes: str = Field(
        default="Approved by support",
        examples=["Verified with ElectroCo billing ops; compensating credit issued"],
    )


class NetCoIngestBody(BaseModel):
    csv_content: str = Field(
        ...,
        examples=[
            "reference_number,biller_reference,status,amount\nPAY-20261211-0001,NET-771,PAID,180.00\n"
        ],
    )


@router.post(
    "/api/v1/bills/inquire",
    summary="Live Utility Bill Inquiry & Server-Computed Fee Breakdown",
    responses={
        200: {
            "description": "Live bill amount due plus authoritative server-computed PayLink fee.",
            "content": {
                "application/json": {
                    "example": {
                        "biller_code": "ELECTROCO",
                        "biller_name": "ElectroCo Electricity",
                        "service_code": "ELECTROCO_BILL",
                        "category": "ELECTRICITY",
                        "customer_name": "Sara Ahmed",
                        "inquiry_reference": "INQ-ELECTROCO-A1B2C3",
                        "bill_amount": "350.00",
                        "service_fee": "2.50",
                        "total_amount": "352.50",
                        "currency": "EGP",
                    }
                }
            },
        }
    },
)
def inquire_bill(
    body: InquireBillRequest,
    request: Request,
    _actor: UserModel = Depends(require_roles("CUSTOMER", "AGENT", "ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    """Queries the selected utility biller (`ELECTROCO`, `AQUACO`, `TOPUPNET`) and computes the
    exact `Decimal` service fee server-side via Strategy + Zero-Fee Promo Decorator.

    **Does not debit any wallet.** **Required role:** `CUSTOMER`, `AGENT`, or `ADMIN`.
    """
    return svc.inquire_bill(
        db,
        biller_code=body.biller_code,
        customer_inputs=body.customer_inputs,
        service_code=body.service_code,
        quote_amount=body.quote_amount,
        correlation_id=get_correlation_id(request),
    )


@router.post(
    "/api/v1/payments",
    summary="Pay Utility Bill Atomically (Idempotent + 8-State FSM)",
    responses={
        200: {
            "description": "Payment confirmed (`Completed`), hold captured, and receipt issued.",
            "content": {
                "application/json": {
                    "example": {
                        "payment_id": "22222222-3333-4444-5555-666666666666",
                        "reference_number": "PAY-20261211-88412A",
                        "status": "Completed",
                        "biller_code": "ELECTROCO",
                        "biller_reference": "ELEC-99102A",
                        "bill_amount": "200.00",
                        "service_fee": "2.50",
                        "total_amount": "202.50",
                        "agent_commission": "0.00",
                        "wallet_available_balance": "2297.50",
                        "wallet_held_balance": "0.00",
                    }
                }
            },
        },
        202: {
            "description": "Accepted async/batch or biller timeout (`Unknown`); funds remain HELD."
        },
        422: {
            "description": "Biller refused (`Failed -> Refunded`) or fraud/balance check rejected."
        },
    },
)
def pay_bill(
    body: PayBillRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: UserModel = Depends(require_roles("CUSTOMER", "AGENT")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> JSONResponse:
    """Executes the two-phase payment lifecycle (`Initiated -> FundsHeld -> SentToBiller ->
    Completed / Failed->Refunded / Unknown`), guarded by `Idempotency-Key`, Fraud Chain of
    Responsibility, `SELECT ... FOR UPDATE` wallet locking, and Redis Streams notifications.

    **Required role:** `CUSTOMER` or `AGENT`. **Required header:** `Idempotency-Key`.
    """
    payload, status_code = svc.pay_bill(
        db,
        actor=actor,
        idempotency_key=idempotency_key,
        biller_code=body.biller_code,
        bill_amount=body.bill_amount,
        customer_inputs=body.customer_inputs,
        service_code=body.service_code,
        customer_id_override=body.customer_id,
        correlation_id=get_correlation_id(request),
    )
    return JSONResponse(status_code=status_code, content=payload)


@router.get(
    "/api/v1/payments",
    summary="List Recent Payments (Role-Scoped)",
    responses={
        200: {
            "description": "Recent utility bill payments visible to the authenticated role.",
            "content": {
                "application/json": {
                    "example": {
                        "count": 1,
                        "payments": [
                            {
                                "payment_id": "22222222-3333-4444-5555-666666666666",
                                "reference_number": "PAY-20261211-88412A",
                                "biller_code": "ELECTROCO",
                                "biller_name": "ElectroCo Electricity",
                                "status": "Completed",
                                "bill_amount": "200.00",
                                "service_fee": "2.50",
                                "total_amount": "202.50",
                                "agent_commission": "0.00",
                                "biller_reference": "ELEC-99102A",
                                "failure_reason": None,
                                "retry_count": 0,
                                "created_at": "2026-12-11T14:00:00+00:00",
                            }
                        ],
                    }
                }
            },
        }
    },
)
def list_payments(
    limit: int = Query(default=50, ge=1, le=200),
    actor: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Lists recent payments scoped by role (`CUSTOMER` sees own, `AGENT` sees own/assisted,
    `SUPPORT`/`ADMIN` see all). **Read-only (`GET`).**"""
    stmt = select(PaymentModel).order_by(desc(PaymentModel.created_at)).limit(limit)
    if actor.role == "CUSTOMER":
        stmt = stmt.where(PaymentModel.customer_id == actor.id)
    elif actor.role == "AGENT":
        stmt = stmt.where(
            (PaymentModel.agent_id == actor.id) | (PaymentModel.customer_id == actor.id)
        )
    rows = list(db.scalars(stmt))
    services = {s.id: s for s in db.scalars(select(BillerServiceModel))}
    billers = {b.id: b for b in db.scalars(select(BillerModel))}
    items = []
    for r in rows:
        svc = services.get(r.biller_service_id)
        b = billers.get(svc.biller_id) if svc else None
        items.append(
            {
                "payment_id": str(r.id),
                "reference_number": r.reference_number,
                "biller_code": b.code if b else "UNKNOWN",
                "biller_name": b.name if b else "Unknown Biller",
                "status": r.status,
                "bill_amount": format_egp(r.bill_amount),
                "service_fee": format_egp(r.service_fee),
                "total_amount": format_egp(r.total_amount),
                "agent_commission": format_egp(r.agent_commission),
                "biller_reference": r.biller_reference,
                "failure_reason": r.failure_reason,
                "retry_count": r.retry_count,
                "correlation_id": r.correlation_id,
                "created_at": r.created_at.isoformat(),
            }
        )
    return {"count": len(items), "payments": items}


@router.get(
    "/api/v1/refund-requests/me",
    summary="List My Post-Completion Dispute Refund Requests (US-27)",
    responses={
        200: {
            "description": "Authenticated customer's own dispute refund requests and approval status.",
            "content": {
                "application/json": {
                    "example": {
                        "count": 1,
                        "refund_requests": [
                            {
                                "id": "55555555-6666-7777-8888-999999999999",
                                "payment_id": "22222222-3333-4444-5555-666666666666",
                                "payment_reference": "PAY-20261216-88412A",
                                "total_amount": "202.50",
                                "payment_status": "Completed",
                                "status": "PENDING",
                                "reason": "Meter credit did not reflect after 24 hours",
                                "created_at": "2026-12-16T14:10:00+00:00",
                            }
                        ],
                    }
                }
            },
        }
    },
)
def list_my_refund_requests(
    actor: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Lists all post-completion dispute refund requests submitted by the currently signed-in user
    so they can track `PENDING` vs `APPROVED` resolution status (US-27). **Read-only (`GET`).**"""
    reqs = list(
        db.scalars(
            select(RefundRequestModel)
            .where(RefundRequestModel.requested_by_user_id == actor.id)
            .order_by(desc(RefundRequestModel.created_at))
            .limit(100)
        )
    )
    pay_map = (
        {
            p.id: p
            for p in db.scalars(
                select(PaymentModel).where(PaymentModel.id.in_([r.payment_id for r in reqs]))
            )
        }
        if reqs
        else {}
    )
    return {
        "count": len(reqs),
        "refund_requests": [
            {
                "id": str(r.id),
                "payment_id": str(r.payment_id),
                "payment_reference": pay_map[r.payment_id].reference_number
                if r.payment_id in pay_map
                else "",
                "total_amount": format_egp(pay_map[r.payment_id].total_amount)
                if r.payment_id in pay_map
                else "0.00",
                "payment_status": pay_map[r.payment_id].status if r.payment_id in pay_map else "",
                "status": r.status,
                "reason": r.reason,
                "created_at": r.created_at.isoformat(),
            }
            for r in reqs
        ],
    }


@router.get(
    "/api/v1/support/refund-requests",
    summary="Support: List Post-Completion Dispute Refund Requests",
    responses={
        200: {
            "description": "Queue of customer-filed post-completion refund disputes.",
            "content": {
                "application/json": {
                    "example": {
                        "count": 1,
                        "refund_requests": [
                            {
                                "id": "55555555-6666-7777-8888-999999999999",
                                "payment_id": "22222222-3333-4444-5555-666666666666",
                                "payment_reference": "PAY-20261211-88412A",
                                "total_amount": "202.50",
                                "payment_status": "Completed",
                                "status": "PENDING",
                                "reason": "Meter credit did not reflect after 24 hours",
                                "created_at": "2026-12-11T14:10:00+00:00",
                            }
                        ],
                    }
                }
            },
        }
    },
)
def list_refund_requests(
    _actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Lists customer-submitted post-completion dispute refund requests (`PENDING` / `APPROVED`).
    **Required role:** `SUPPORT` or `ADMIN`. **Read-only (`GET`).**"""
    reqs = list(
        db.scalars(
            select(RefundRequestModel).order_by(desc(RefundRequestModel.created_at)).limit(100)
        )
    )
    pay_map = (
        {
            p.id: p
            for p in db.scalars(
                select(PaymentModel).where(PaymentModel.id.in_([r.payment_id for r in reqs]))
            )
        }
        if reqs
        else {}
    )
    return {
        "count": len(reqs),
        "refund_requests": [
            {
                "id": str(r.id),
                "payment_id": str(r.payment_id),
                "payment_reference": pay_map[r.payment_id].reference_number
                if r.payment_id in pay_map
                else "",
                "total_amount": format_egp(pay_map[r.payment_id].total_amount)
                if r.payment_id in pay_map
                else "0.00",
                "payment_status": pay_map[r.payment_id].status if r.payment_id in pay_map else "",
                "status": r.status,
                "reason": r.reason,
                "created_at": r.created_at.isoformat(),
            }
            for r in reqs
        ],
    }


@router.get(
    "/api/v1/payments/{reference}",
    summary="Fetch Single Payment Receipt (Anti-IDOR Owner Guard)",
    responses={
        200: {
            "description": "Itemized utility bill payment receipt.",
            "content": {
                "application/json": {
                    "example": {
                        "payment_id": "22222222-3333-4444-5555-666666666666",
                        "reference_number": "PAY-20261211-88412A",
                        "status": "Completed",
                        "biller_code": "ELECTROCO",
                        "bill_amount": "200.00",
                        "service_fee": "2.50",
                        "total_amount": "202.50",
                        "biller_reference": "ELEC-99102A",
                    }
                }
            },
        }
    },
)
def get_payment(
    reference: str,
    actor: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    """Retrieves an individual payment receipt by reference (`PAY-...`). Customers may only view
    their own receipts (HTTP `403` otherwise). **Read-only (`GET`).**"""
    return svc.get_payment_receipt(db, reference_number=reference, actor=actor)


@router.post(
    "/api/v1/payments/{payment_id}/refund-requests",
    status_code=201,
    summary="Open a Post-Completion Dispute Refund Request (FR-27)",
    responses={
        201: {
            "description": "Dispute refund ticket opened while preserving immutable Payment.status=Completed.",
            "content": {
                "application/json": {
                    "example": {
                        "refund_request_id": "55555555-6666-7777-8888-999999999999",
                        "payment_id": "22222222-3333-4444-5555-666666666666",
                        "status": "PENDING",
                        "reason": "Meter credit did not reflect after 24 hours",
                    }
                }
            },
        }
    },
)
def create_refund_request(
    payment_id: uuid.UUID,
    body: RefundRequestBody,
    request: Request,
    actor: UserModel = Depends(require_roles("CUSTOMER", "ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    """Opens a `PENDING` dispute refund request for a `Completed` payment without mutating the
    final FSM state (`Payment.status` stays `Completed`). Immediately appears in the Support queue.
    """
    return svc.create_refund_request(
        db,
        payment_id=payment_id,
        actor=actor,
        reason=body.reason,
        correlation_id=get_correlation_id(request),
    )


@router.post(
    "/api/v1/callbacks/topupnet",
    summary="TopUpNet Signed Async Webhook Receiver (HC #6)",
    responses={
        200: {
            "description": "HMAC-SHA256 verified; async payment settled once (duplicate callbacks are idempotent).",
            "content": {
                "application/json": {
                    "example": {
                        "reference_number": "PAY-20261211-TOP01",
                        "status": "Completed",
                        "duplicate": False,
                    }
                }
            },
        }
    },
)
async def topupnet_callback(
    request: Request,
    x_signature: str | None = Header(default=None, alias="X-Signature"),
    x_timestamp: str | None = Header(default=None, alias="X-Timestamp"),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    """Verifies constant-time HMAC-SHA256 `X-Signature` and `X-Timestamp` replay window before
    settling an async TopUpNet payment once (duplicate callbacks return `200` with 0 ledger writes).
    """
    raw_body = await request.body()
    payload = await request.json()
    return svc.handle_topupnet_callback(
        db,
        raw_body=raw_body,
        signature=x_signature,
        timestamp_header=x_timestamp,
        payload=payload,
        correlation_id=get_correlation_id(request),
    )


@router.post(
    "/api/v1/admin/batch/netco/export",
    summary="Admin: Export Pending NetCo Payments as Sanitized CSV",
    responses={
        200: {
            "description": "Formula-injection-sanitized NetCo daily batch CSV payload.",
            "content": {
                "application/json": {
                    "example": {
                        "exported_count": 2,
                        "csv_content": "reference_number,landline_number,bill_amount\nPAY-20261211-0001,0223456789,180.00\n",
                    }
                }
            },
        }
    },
)
def export_netco_batch(
    _actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    """Exports all pending `NETCO` payments as a formula-injection-sanitized daily CSV batch
    (FR-30). **Required role:** `ADMIN`."""
    return svc.export_netco_batch(db)


@router.post(
    "/api/v1/admin/batch/netco/ingest",
    summary="Admin: Ingest NetCo Morning Settlement Result CSV",
    responses={
        200: {
            "description": "Summary of NetCo batch rows settled as Completed vs Refunded.",
            "content": {
                "application/json": {
                    "example": {
                        "processed": 2,
                        "completed": 1,
                        "refunded": 1,
                    }
                }
            },
        }
    },
)
def ingest_netco_results(
    body: NetCoIngestBody,
    request: Request,
    _actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    """Settles NetCo batch rows marked `PAID` (`Completed`) and releases holds for rows marked
    `FAILED` (`Failed -> Refunded`). **Required role:** `ADMIN`."""
    return svc.ingest_netco_results(
        db, csv_text=body.csv_content, correlation_id=get_correlation_id(request)
    )


@router.get(
    "/api/v1/support/payments/{reference}",
    summary="Support: Full Forensic Payment Timeline, Ledger & Notifications",
    responses={
        200: {
            "description": "Complete FSM transition log, paired ledger rows, and notification deliveries.",
            "content": {
                "application/json": {
                    "example": {
                        "payment": {
                            "reference_number": "PAY-20261211-88412A",
                            "status": "Completed",
                            "total_amount": "202.50",
                        },
                        "transitions": [
                            {"from_state": "Initiated", "to_state": "FundsHeld", "latency_ms": 4},
                            {
                                "from_state": "FundsHeld",
                                "to_state": "SentToBiller",
                                "latency_ms": 2,
                            },
                            {
                                "from_state": "SentToBiller",
                                "to_state": "Completed",
                                "latency_ms": 148,
                            },
                        ],
                        "ledger_entries": [],
                        "notifications": [],
                    }
                }
            },
        }
    },
)
def support_search_payment(
    reference: str,
    _actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    """Returns a payment's complete state transitions (with `latency_ms`), paired ledger entries,
    and SMS/Push delivery attempts (FR-20). **Required role:** `SUPPORT` or `ADMIN`."""
    return svc.get_support_payment_forensics(db, reference_number=reference)


@router.post(
    "/api/v1/support/refund-requests/{request_id}/approve",
    summary="Support: Approve Dispute Refund & Credit Compensating Ledger Row",
    responses={
        200: {
            "description": "Dispute approved and compensating DISPUTE_REFUND entry credited to AVAILABLE bucket.",
            "content": {
                "application/json": {
                    "example": {
                        "refund_request_id": "55555555-6666-7777-8888-999999999999",
                        "status": "APPROVED",
                        "refunded_amount_egp": "202.50",
                        "payment_status": "Completed",
                    }
                }
            },
        }
    },
)
def approve_refund_request(
    request_id: uuid.UUID,
    request: Request,
    body: ApproveRefundBody | None = None,
    actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    """Approves a `PENDING` dispute and credits the customer's `AVAILABLE` bucket with a
    compensating `DISPUTE_REFUND` ledger entry while keeping `Payment.status = Completed`."""
    return svc.approve_refund_request(
        db,
        request_id=request_id,
        actor=actor,
        notes=body.notes if body else "Approved by support",
        correlation_id=get_correlation_id(request),
    )


@router.post(
    "/api/v1/admin/payments/{reference}/requery",
    summary="Re-Query External Biller for a Timed-Out Unknown Payment (HC #2)",
    responses={
        200: {
            "description": "Live biller status queried and payment finalized or kept Unknown.",
            "content": {
                "application/json": {
                    "example": {
                        "reference_number": "PAY-20261211-UNK01",
                        "status": "Completed",
                        "biller_reference": "ELEC-REC-441",
                    }
                }
            },
        }
    },
)
def requery_unknown_payment(
    reference: str,
    request: Request,
    _actor: UserModel = Depends(require_roles("ADMIN", "SUPPORT")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    """Queries the biller directly for an `Unknown` payment (e.g., after a 10s ElectroCo timeout)
    to finalize it as `Completed` or `Failed -> Refunded`. **Required role:** `ADMIN` or `SUPPORT`.
    """
    return svc.requery_unknown_payment(
        db, reference_number=reference, correlation_id=get_correlation_id(request)
    )


@router.get(
    "/api/v1/admin/reports/daily-totals",
    summary="Admin: Daily Settled Volume, Fees, Commissions & Per-Biller Stats",
    responses={
        200: {
            "description": "Exact NUMERIC(14,2) daily volume, fees, commissions, and per-biller metrics.",
            "content": {
                "application/json": {
                    "example": {
                        "date": "2026-12-11",
                        "total_completed_count": 12,
                        "total_volume_egp": "4820.00",
                        "total_fees_egp": "34.50",
                        "total_agent_commissions_egp": "6.00",
                        "by_biller": [
                            {
                                "biller_code": "ELECTROCO",
                                "completed_count": 7,
                                "volume_egp": "2800.00",
                            }
                        ],
                    }
                }
            },
        }
    },
)
def get_daily_totals(
    report_date: date | None = Query(default=None, alias="date"),
    _actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    """Computes exact `NUMERIC(14,2)` daily volume, PayLink fee revenue, 40% agent commissions,
    and per-biller status breakdowns powering the Admin Dashboard charts. **Read-only (`GET`).**"""
    return svc.get_daily_totals(db, target_date=report_date)


@router.get(
    "/api/v1/admin/audit-logs",
    summary="Admin: Query Immutable Security & Financial Audit Logs",
    responses={
        200: {
            "description": "Chronological immutable audit log entries with before/after JSON diffs.",
            "content": {
                "application/json": {
                    "example": {
                        "count": 1,
                        "logs": [
                            {
                                "id": "77777777-8888-9999-aaaa-bbbbbbbbbbbb",
                                "action_type": "UPDATE_BILLER",
                                "actor_role": "ADMIN",
                                "correlation_id": "req-91f2a3",
                                "before_state": {"active_api_version": "v1"},
                                "after_state": {"active_api_version": "v2"},
                                "created_at": "2026-12-11T14:00:00+00:00",
                            }
                        ],
                    }
                }
            },
        }
    },
)
def get_audit_logs(
    action_type: str | None = Query(default=None),
    actor_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    """Queries database-immutable `audit_logs` (protected by PostgreSQL triggers blocking
    `UPDATE`/`DELETE`) with `before_state`/`after_state` JSON diffs and `X-Correlation-ID`."""
    return svc.query_audit_logs(db, action_type=action_type, actor_id=actor_id, limit=limit)
