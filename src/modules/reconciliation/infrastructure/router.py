"""FastAPI Router for Nightly Settlement Reconciliation & Support Discrepancy Resolution."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from src.core.decimal_utils import format_egp
from src.infrastructure.database import get_db
from src.infrastructure.models import ReconciliationDiscrepancyModel, UserModel
from src.modules.accounts_wallet.infrastructure.auth_deps import get_correlation_id, require_roles
from src.modules.reconciliation.application.reconciliation_service import ReconciliationService

router = APIRouter(tags=["Reconciliation & Discrepancies"])


def _get_recon_service(request: Request) -> ReconciliationService:
    return request.app.state.reconciliation_service


class RunReconciliationRequest(BaseModel):
    biller_code: str = Field(..., examples=["ELECTROCO"])
    file_name: str = Field(default="settlement.csv", examples=["electroco_2026_12_11.csv"])
    csv_content: str = Field(
        ...,
        examples=[
            "reference_number,biller_reference,amount,status\nPAY-20261211-88412A,ELEC-99102A,200.00,PAID\n"
        ],
    )
    settlement_date: date | None = Field(default=None, examples=["2026-12-11"])


class ResolveDiscrepancyRequest(BaseModel):
    resolution_status: str = Field(default="RESOLVED", examples=["RESOLVED"])
    support_notes: str = Field(
        default="",
        examples=["Confirmed settlement adjustment with biller finance team"],
    )


@router.post(
    "/api/v1/admin/reconciliation/run",
    summary="Run Nightly Settlement CSV Reconciliation (HC #7)",
    responses={
        200: {
            "description": "Reconciliation run summary including matched, settled, refunded, and flagged rows.",
            "content": {
                "application/json": {
                    "example": {
                        "run_id": "88888888-9999-aaaa-bbbb-cccccccccccc",
                        "biller_code": "ELECTROCO",
                        "matched": 10,
                        "unknown_settled": 1,
                        "unknown_refunded": 0,
                        "discrepancies_flagged": 1,
                    }
                }
            },
        }
    },
)
def run_reconciliation(
    body: RunReconciliationRequest,
    request: Request,
    actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
    svc: ReconciliationService = Depends(_get_recon_service),
) -> dict[str, Any]:
    """Ingests a biller's nightly settlement CSV (protected against duplicate file replay via
    SHA-256), settles confirmed `Unknown` payments, refunds missing `Unknown` payments, and flags
    Hard Case #7 mismatches into `reconciliation_discrepancies`.

    **Required role:** `ADMIN`. **Live site impact:** Any flagged discrepancies immediately appear
    in the Support Console's Discrepancies tab.
    """
    return svc.run_reconciliation(
        db,
        biller_code=body.biller_code,
        file_name=body.file_name,
        csv_content=body.csv_content,
        settlement_date=body.settlement_date,
        actor=actor,
        correlation_id=get_correlation_id(request),
    )


@router.get(
    "/api/v1/support/reconciliation/discrepancies",
    summary="List Settlement Reconciliation Discrepancies",
    responses={
        200: {
            "description": "Open and resolved Hard Case #7 settlement mismatches.",
            "content": {
                "application/json": {
                    "example": {
                        "count": 1,
                        "discrepancies": [
                            {
                                "id": "66666666-7777-8888-9999-aaaaaaaaaaaa",
                                "payment_id": "22222222-3333-4444-5555-666666666666",
                                "biller_reference": "ELEC-99102A",
                                "discrepancy_type": "AMOUNT_MISMATCH",
                                "internal_amount": "200.00",
                                "biller_amount": "205.00",
                                "resolution_status": "OPEN",
                                "support_notes": "",
                                "created_at": "2026-12-11T14:15:00+00:00",
                            }
                        ],
                    }
                }
            },
        }
    },
)
def list_discrepancies(
    _actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Lists open and resolved settlement mismatches (`PAID_AT_BILLER_FAILED_INTERNAL`,
    `AMOUNT_MISMATCH`, `MISSING_INTERNAL`, `LATE_CALLBACK_ON_FINAL`).

    **Required role:** `SUPPORT` or `ADMIN`. **Read-only (`GET`).**
    """
    rows = list(
        db.scalars(
            select(ReconciliationDiscrepancyModel)
            .order_by(desc(ReconciliationDiscrepancyModel.created_at))
            .limit(100)
        )
    )
    return {
        "count": len(rows),
        "discrepancies": [
            {
                "id": str(d.id),
                "payment_id": str(d.payment_id) if d.payment_id else None,
                "biller_reference": d.biller_reference,
                "discrepancy_type": d.discrepancy_type,
                "internal_amount": format_egp(d.internal_amount),
                "biller_amount": format_egp(d.biller_amount),
                "resolution_status": d.resolution_status,
                "support_notes": d.support_notes,
                "created_at": d.created_at.isoformat(),
            }
            for d in rows
        ],
    }


@router.patch(
    "/api/v1/support/reconciliation/discrepancies/{discrepancy_id}",
    summary="Resolve or Review a Reconciliation Discrepancy (US-38)",
    responses={
        200: {
            "description": "Discrepancy updated and immutable DISCREPANCY_RESOLVED audit log recorded.",
            "content": {
                "application/json": {
                    "example": {
                        "id": "66666666-7777-8888-9999-aaaaaaaaaaaa",
                        "resolution_status": "RESOLVED",
                        "support_notes": "Confirmed settlement adjustment with biller finance team",
                    }
                }
            },
        }
    },
)
def resolve_discrepancy(
    discrepancy_id: uuid.UUID,
    body: ResolveDiscrepancyRequest,
    request: Request,
    actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
    svc: ReconciliationService = Depends(_get_recon_service),
) -> dict[str, Any]:
    """Transitions a discrepancy to `UNDER_REVIEW` or `RESOLVED` with support notes and writes
    an immutable `DISCREPANCY_RESOLVED` audit entry. **Required role:** `SUPPORT` or `ADMIN`.
    """
    return svc.resolve_discrepancy(
        db,
        discrepancy_id=discrepancy_id,
        resolution_status=body.resolution_status,
        support_notes=body.support_notes,
        actor=actor,
        correlation_id=get_correlation_id(request),
    )
