"""FastAPI Router for Runtime Business Rules Configuration (FR-24)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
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
    rules: dict[str, str]
    reason: str = "Admin runtime rule update"


@router.get("/api/v1/admin/config/business-rules")
def get_business_rules(
    _actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return {"rules": load_config_map(db)}


@router.put("/api/v1/admin/config/business-rules")
def update_business_rules(
    body: BusinessRulesUpdateRequest,
    request: Request,
    actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _service.update_business_rules(
        db,
        updates=body.rules,
        actor=actor,
        reason=body.reason,
        correlation_id=get_correlation_id(request),
    )
