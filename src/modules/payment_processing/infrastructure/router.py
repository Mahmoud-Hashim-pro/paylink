"""FastAPI Router for Payments, Inquiry, Webhooks, NetCo Batch, Disputes, Support Forensics & Reports."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from src.core.decimal_utils import parse_strict_egp_input
from src.infrastructure.database import get_db
from src.infrastructure.models import UserModel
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
    biller_code: str
    service_code: str | None = None
    customer_inputs: dict[str, Any] = Field(default_factory=dict)
    quote_amount: Decimal | None = None

    @field_validator("quote_amount", mode="before")
    @classmethod
    def _validate_quote_amt(cls, v: Any) -> Decimal | None:
        if v is None:
            return None
        return parse_strict_egp_input(v)


class PayBillRequest(BaseModel):
    # Extra client fields (e.g., tampered 'service_fee' or 'fee') are accepted & explicitly IGNORED server-side!
    model_config = ConfigDict(extra="ignore")

    biller_code: str
    service_code: str | None = None
    bill_amount: Decimal
    customer_inputs: dict[str, Any] = Field(default_factory=dict)
    customer_id: uuid.UUID | None = None

    @field_validator("bill_amount", mode="before")
    @classmethod
    def _validate_bill_amount(cls, v: Any) -> Decimal:
        amt = parse_strict_egp_input(v)
        if amt <= Decimal("0.00"):
            raise ValueError("bill_amount must be strictly positive.")
        return amt


class RefundRequestBody(BaseModel):
    reason: str


class ApproveRefundBody(BaseModel):
    notes: str = "Approved by support"


class NetCoIngestBody(BaseModel):
    csv_content: str


@router.post("/api/v1/bills/inquire")
def inquire_bill(
    body: InquireBillRequest,
    request: Request,
    _actor: UserModel = Depends(require_roles("CUSTOMER", "AGENT", "ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    return svc.inquire_bill(
        db,
        biller_code=body.biller_code,
        customer_inputs=body.customer_inputs,
        service_code=body.service_code,
        quote_amount=body.quote_amount,
        correlation_id=get_correlation_id(request),
    )


@router.post("/api/v1/payments")
def pay_bill(
    body: PayBillRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: UserModel = Depends(require_roles("CUSTOMER", "AGENT")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> JSONResponse:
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


@router.get("/api/v1/payments/{reference}")
def get_payment(
    reference: str,
    actor: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    return svc.get_payment_receipt(db, reference_number=reference, actor=actor)


@router.post("/api/v1/payments/{payment_id}/refund-requests", status_code=201)
def create_refund_request(
    payment_id: uuid.UUID,
    body: RefundRequestBody,
    request: Request,
    actor: UserModel = Depends(require_roles("CUSTOMER", "ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    return svc.create_refund_request(
        db,
        payment_id=payment_id,
        actor=actor,
        reason=body.reason,
        correlation_id=get_correlation_id(request),
    )


@router.post("/api/v1/callbacks/topupnet")
async def topupnet_callback(
    request: Request,
    x_signature: str | None = Header(default=None, alias="X-Signature"),
    x_timestamp: str | None = Header(default=None, alias="X-Timestamp"),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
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


@router.post("/api/v1/admin/batch/netco/export")
def export_netco_batch(
    _actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    return svc.export_netco_batch(db)


@router.post("/api/v1/admin/batch/netco/ingest")
def ingest_netco_results(
    body: NetCoIngestBody,
    request: Request,
    _actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    return svc.ingest_netco_results(
        db, csv_text=body.csv_content, correlation_id=get_correlation_id(request)
    )


@router.get("/api/v1/support/payments/{reference}")
def support_search_payment(
    reference: str,
    _actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    return svc.get_support_payment_forensics(db, reference_number=reference)


@router.post("/api/v1/support/refund-requests/{request_id}/approve")
def approve_refund_request(
    request_id: uuid.UUID,
    request: Request,
    body: ApproveRefundBody | None = None,
    actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    return svc.approve_refund_request(
        db,
        request_id=request_id,
        actor=actor,
        notes=body.notes if body else "Approved by support",
        correlation_id=get_correlation_id(request),
    )


@router.post("/api/v1/admin/payments/{reference}/requery")
def requery_unknown_payment(
    reference: str,
    request: Request,
    _actor: UserModel = Depends(require_roles("ADMIN", "SUPPORT")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    return svc.requery_unknown_payment(
        db, reference_number=reference, correlation_id=get_correlation_id(request)
    )


@router.get("/api/v1/admin/reports/daily-totals")
def get_daily_totals(
    report_date: date | None = Query(default=None, alias="date"),
    _actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    return svc.get_daily_totals(db, target_date=report_date)


@router.get("/api/v1/admin/audit-logs")
def get_audit_logs(
    action_type: str | None = Query(default=None),
    actor_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
    svc: PaymentProcessingService = Depends(_get_payment_service),
) -> dict[str, Any]:
    return svc.query_audit_logs(db, action_type=action_type, actor_id=actor_id, limit=limit)
