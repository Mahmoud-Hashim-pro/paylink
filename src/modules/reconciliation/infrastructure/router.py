"""FastAPI Router for Nightly Settlement Reconciliation & Support Discrepancy Resolution."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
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
    biller_code: str
    file_name: str = "settlement.csv"
    csv_content: str
    settlement_date: date | None = None


class ResolveDiscrepancyRequest(BaseModel):
    resolution_status: str = "RESOLVED"
    support_notes: str = ""


@router.post("/api/v1/admin/reconciliation/run")
def run_reconciliation(
    body: RunReconciliationRequest,
    request: Request,
    actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
    svc: ReconciliationService = Depends(_get_recon_service),
) -> dict[str, Any]:
    return svc.run_reconciliation(
        db,
        biller_code=body.biller_code,
        file_name=body.file_name,
        csv_content=body.csv_content,
        settlement_date=body.settlement_date,
        actor=actor,
        correlation_id=get_correlation_id(request),
    )


@router.get("/api/v1/support/reconciliation/discrepancies")
def list_discrepancies(
    _actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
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


@router.patch("/api/v1/support/reconciliation/discrepancies/{discrepancy_id}")
def resolve_discrepancy(
    discrepancy_id: uuid.UUID,
    body: ResolveDiscrepancyRequest,
    request: Request,
    actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
    svc: ReconciliationService = Depends(_get_recon_service),
) -> dict[str, Any]:
    return svc.resolve_discrepancy(
        db,
        discrepancy_id=discrepancy_id,
        resolution_status=body.resolution_status,
        support_notes=body.support_notes,
        actor=actor,
        correlation_id=get_correlation_id(request),
    )
