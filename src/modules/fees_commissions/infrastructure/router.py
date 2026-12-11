"""FastAPI Router for Runtime Business Rules Configuration (FR-24)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.infrastructure.database import get_db
from src.infrastructure.models import UserModel
from src.modules.accounts_wallet.infrastructure.auth_deps import get_correlation_id, require_roles
from src.modules.fees_commissions.application.fee_service import (
    FeeCommissionService,
    load_config_map,
)

router = APIRouter(tags=["Fees & Business Rules Configuration"])
_service = FeeCommissionService()


class BusinessRulesUpdateRequest(BaseModel):
    rules: dict[str, str] = Field(
        ...,
        examples=[{"electricity_flat_fee_egp": "2.50", "promo_zero_fee_active": "false"}],
    )
    reason: str = Field(
        default="Admin runtime rule update",
        examples=["Enable weekend zero-fee promotion"],
    )


@router.get(
    "/api/v1/admin/config/business-rules",
    summary="Read Runtime Business Rules & Active Zero-Fee Promotions",
    responses={
        200: {
            "description": "All live DB-backed Section 2.6 fees, KYC limits, velocity caps, and promo flags.",
            "content": {
                "application/json": {
                    "example": {
                        "rules": {
                            "daily_limit_basic_egp": "5000.00",
                            "daily_limit_verified_egp": "30000.00",
                            "electricity_flat_fee_egp": "2.50",
                            "water_flat_fee_egp": "1.50",
                            "mobile_fee_rate": "0.015",
                            "agent_commission_share": "0.40",
                            "promo_zero_fee_active": "false",
                        }
                    }
                }
            },
        }
    },
)
def get_business_rules(
    _actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Returns all DB-backed Section 2.6 rules (KYC limits, fees, agent 40% share, velocity caps,
    timeouts, and promotional zero-fee window). **Required role:** `ADMIN`. **Read-only (`GET`).**
    """
    return {"rules": load_config_map(db)}


@router.put(
    "/api/v1/admin/config/business-rules",
    summary="Update Fees, Limits, or Zero-Fee Promotions at Runtime (FR-24)",
    responses={
        200: {
            "description": "Business rules updated in PostgreSQL and before/after diff written to audit_logs.",
            "content": {
                "application/json": {
                    "example": {
                        "updated_keys": ["electricity_flat_fee_egp", "promo_zero_fee_active"],
                        "rules": {
                            "electricity_flat_fee_egp": "2.50",
                            "promo_zero_fee_active": "false",
                        },
                    }
                }
            },
        }
    },
)
def update_business_rules(
    body: BusinessRulesUpdateRequest,
    request: Request,
    actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Hot-updates any key in `system_configurations` without restarting containers and logs a
    before/after diff to `audit_logs`.

    **Required role:** `ADMIN`. **Live site impact:** The very next bill inquiry or payment uses
    the new exact `Decimal` rule immediately.
    """
    return _service.update_business_rules(
        db,
        updates=body.rules,
        actor=actor,
        reason=body.reason,
        correlation_id=get_correlation_id(request),
    )
