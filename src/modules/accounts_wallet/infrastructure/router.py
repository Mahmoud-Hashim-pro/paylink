"""FastAPI Router for Accounts, Auth (JWT/Argon2id), Wallets, Top-ups, Agents & Support Controls."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from src.core.decimal_utils import format_egp, parse_strict_egp_input
from src.infrastructure.database import get_db
from src.infrastructure.models import UserModel
from src.modules.accounts_wallet.application.wallet_service import (
    AccountsWalletService,
    compute_wallet_balances,
)
from src.modules.accounts_wallet.infrastructure.auth_deps import (
    get_correlation_id,
    get_current_user,
    require_roles,
)

router = APIRouter(tags=["Accounts, Auth & Wallets"])
_service = AccountsWalletService()


class RegisterRequest(BaseModel):
    national_id: str
    full_name: str
    phone_number: str
    password: str
    locale: str = "en-US"


class LoginRequest(BaseModel):
    phone_number: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class VerifyAccountRequest(BaseModel):
    reason: str = "KYC verified"


class TopUpRequest(BaseModel):
    amount: Decimal
    source: str = "SIMULATED_CARD"

    @field_validator("amount", mode="before")
    @classmethod
    def _validate_amount(cls, v: Any) -> Decimal:
        return parse_strict_egp_input(v)


class BlockAccountRequest(BaseModel):
    reason: str = Field(default="")


class OnboardAgentRequest(BaseModel):
    national_id: str
    full_name: str
    phone_number: str
    password: str
    terminal_id: str
    shop_name: str


@router.post("/api/v1/accounts/register", status_code=201)
def register_account(
    body: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _service.register_customer(
        db,
        national_id=body.national_id,
        full_name=body.full_name,
        phone_number=body.phone_number,
        password=body.password,
        locale=body.locale,
        correlation_id=get_correlation_id(request),
    )


@router.post("/api/v1/auth/login")
def login(body: LoginRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return _service.login(db, phone_number=body.phone_number, password=body.password)


@router.post("/api/v1/auth/refresh")
def refresh_token(body: RefreshRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    return _service.refresh_access_token(db, refresh_token=body.refresh_token)


@router.patch("/api/v1/accounts/{account_id}/verify")
def verify_account(
    account_id: uuid.UUID,
    request: Request,
    body: VerifyAccountRequest | None = None,
    actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _service.upgrade_verification(
        db,
        target_user_id=account_id,
        actor=actor,
        reason=body.reason if body else "KYC verified",
        correlation_id=get_correlation_id(request),
    )


@router.get("/api/v1/wallets/{wallet_id}")
def get_wallet(
    wallet_id: uuid.UUID,
    actor: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _service.get_wallet_view(db, wallet_id=wallet_id, actor=actor)


@router.get("/api/v1/wallets/{wallet_id}/transactions")
def get_wallet_transactions(
    wallet_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _service.get_wallet_transactions(
        db, wallet_id=wallet_id, actor=actor, limit=limit, offset=offset
    )


@router.post("/api/v1/wallets/{wallet_id}/topups")
def topup_wallet(
    wallet_id: uuid.UUID,
    body: TopUpRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: UserModel = Depends(require_roles("CUSTOMER", "AGENT", "ADMIN")),
    db: Session = Depends(get_db),
) -> JSONResponse:
    payload, status_code = _service.topup_wallet(
        db,
        wallet_id=wallet_id,
        actor=actor,
        amount=body.amount,
        source=body.source,
        idempotency_key=idempotency_key,
        correlation_id=get_correlation_id(request),
    )
    return JSONResponse(status_code=status_code, content=payload)


@router.get("/api/v1/agents/{agent_id}/commissions")
def get_agent_commissions(
    agent_id: uuid.UUID,
    actor: UserModel = Depends(require_roles("AGENT", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _service.get_agent_commissions(db, agent_id=agent_id, actor=actor)


@router.post("/api/v1/admin/agents", status_code=201)
def onboard_agent_terminal(
    body: OnboardAgentRequest,
    request: Request,
    actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _service.register_agent_terminal(
        db,
        national_id=body.national_id,
        full_name=body.full_name,
        phone_number=body.phone_number,
        password=body.password,
        terminal_id=body.terminal_id,
        shop_name=body.shop_name,
        actor=actor,
        correlation_id=get_correlation_id(request),
    )


@router.post("/api/v1/support/accounts/{account_id}/block")
def block_account(
    account_id: uuid.UUID,
    body: BlockAccountRequest,
    request: Request,
    actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _service.block_or_unblock_account(
        db,
        target_user_id=account_id,
        actor=actor,
        block=True,
        reason=body.reason,
        correlation_id=get_correlation_id(request),
    )


@router.post("/api/v1/support/accounts/{account_id}/unblock")
def unblock_account(
    account_id: uuid.UUID,
    request: Request,
    body: BlockAccountRequest | None = None,
    actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _service.block_or_unblock_account(
        db,
        target_user_id=account_id,
        actor=actor,
        block=False,
        reason=body.reason if body else "Cleared by support",
        correlation_id=get_correlation_id(request),
    )


@router.get("/api/v1/support/accounts")
def list_accounts_for_support(
    limit: int = Query(default=50, ge=1, le=200),
    _actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    users = list(
        db.scalars(
            select(UserModel)
            .options(joinedload(UserModel.wallet), joinedload(UserModel.agent_profile))
            .order_by(desc(UserModel.created_at))
            .limit(limit)
        ).unique()
    )
    items = []
    for u in users:
        avail, held = (
            compute_wallet_balances(db, u.wallet.id)
            if u.wallet
            else (Decimal("0.00"), Decimal("0.00"))
        )
        items.append(
            {
                "user_id": str(u.id),
                "wallet_id": str(u.wallet.id) if u.wallet else None,
                "full_name": u.full_name,
                "phone_number": u.phone_number,
                "national_id_masked": f"{u.national_id[:4]}******{u.national_id[-4:]}",
                "role": u.role,
                "status": u.status,
                "verification_level": u.verification_level,
                "blocked_until": u.blocked_until.isoformat() if u.blocked_until else None,
                "available_balance": format_egp(avail),
                "held_balance": format_egp(held),
                "terminal_id": u.agent_profile.terminal_id if u.agent_profile else None,
                "created_at": u.created_at.isoformat(),
            }
        )
    return {"count": len(items), "accounts": items}


@router.get("/api/v1/admin/audit/ledger-integrity")
def check_ledger_integrity(
    _actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return _service.check_ledger_integrity(db)
