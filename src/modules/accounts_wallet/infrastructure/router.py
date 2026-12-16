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
    write_audit_log,
)

router = APIRouter(tags=["Accounts, Auth & Wallets"])
_service = AccountsWalletService()


class RegisterRequest(BaseModel):
    national_id: str | None = Field(default=None, examples=["29905120101234"])
    full_name: str = Field(..., examples=["Karim El-Sayed"])
    email: str | None = Field(default=None, examples=["karim@example.com"])
    phone_number: str = Field(..., examples=["+201012345678"])
    password: str = Field(..., examples=["StrongPass#2026"])
    locale: str = Field(default="en-US", examples=["en-US"])


class LoginRequest(BaseModel):
    identifier: str | None = Field(default=None, examples=["user@example.com"])
    email: str | None = Field(default=None, examples=["user@example.com"])
    phone_number: str | None = Field(default=None, examples=["+201012345678"])
    password: str = Field(..., examples=["YourPassword#2026"])


class RefreshRequest(BaseModel):
    refresh_token: str = Field(..., examples=["eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."])


class VerifyAccountRequest(BaseModel):
    reason: str = Field(default="KYC verified", examples=["National ID verified by support"])


class TopUpRequest(BaseModel):
    amount: Decimal = Field(..., examples=["500.00"])
    source: str = Field(default="SIMULATED_CARD", examples=["SIMULATED_CARD"])

    @field_validator("amount", mode="before")
    @classmethod
    def _validate_amount(cls, v: Any) -> Decimal:
        return parse_strict_egp_input(v)


class BlockAccountRequest(BaseModel):
    reason: str = Field(default="", examples=["Suspected unauthorized activity"])


class UpdateProfileRequest(BaseModel):
    full_name: str | None = Field(
        default=None, min_length=2, max_length=160, examples=["Karim El-Sayed"]
    )
    locale: str | None = Field(default=None, pattern="^(en-US|ar-EG)$", examples=["ar-EG"])


class OnboardAgentRequest(BaseModel):
    national_id: str = Field(..., examples=["29505051234567"])
    full_name: str = Field(..., examples=["El-Salam Retail Agent"])
    phone_number: str = Field(..., examples=["+201099887766"])
    password: str = Field(..., examples=["AgentPassword#2026"])
    terminal_id: str = Field(..., examples=["TERM-CAIRO-042"])
    shop_name: str = Field(..., examples=["El-Salam PayLink POS"])


@router.post(
    "/api/v1/accounts/register",
    status_code=201,
    summary="Register a New Customer Account & EGP Wallet",
    responses={
        201: {
            "description": "Customer created at BASIC tier with a 0.00 EGP wallet.",
            "content": {
                "application/json": {
                    "example": {
                        "user_id": "11111111-2222-3333-4444-555555555555",
                        "wallet_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                        "full_name": "Karim El-Sayed",
                        "phone_number": "+201012345678",
                        "role": "CUSTOMER",
                        "status": "ACTIVE",
                        "verification_level": "BASIC",
                        "available_balance": "0.00",
                        "held_balance": "0.00",
                        "currency": "EGP",
                    }
                }
            },
        }
    },
)
def register_account(
    body: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Creates a new `CUSTOMER` account hashed with Argon2id and opens a `0.00 EGP` wallet at
    `BASIC` KYC tier (5,000.00 EGP daily payment limit).

    **Live site impact:** Persists the new user in PostgreSQL — you can immediately sign in on
    `http://localhost:3000` with the phone number and password you register here.

    **How to test:** Click **Try it out**, enter any unused 14-digit Egyptian National ID and
    `+201[0125]XXXXXXXX` mobile number, and click **Execute**.
    """
    return _service.register_customer(
        db,
        national_id=body.national_id,
        full_name=body.full_name,
        email=body.email,
        phone_number=body.phone_number,
        password=body.password,
        locale=body.locale,
        correlation_id=get_correlation_id(request),
    )


@router.post(
    "/api/v1/auth/login",
    summary="Authenticate & Issue HS256 JWT Access + Refresh Tokens",
    responses={
        200: {
            "description": "Authenticated successfully; returns Bearer JWT tokens and wallet ID.",
            "content": {
                "application/json": {
                    "example": {
                        "access_token": "eyJhbGciOiJIUzI1NiIs...",
                        "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
                        "token_type": "bearer",
                        "user_id": "00000000-0000-0000-0000-000000000001",
                        "wallet_id": "00000000-0000-0000-0000-000000000002",
                        "role": "ADMIN",
                        "verification_level": "VERIFIED",
                        "terminal_id": None,
                    }
                }
            },
        }
    },
)
def login(body: LoginRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Verifies email or Egyptian phone number plus Argon2id password hash, then issues signed
    HS256 `access_token` and `refresh_token` JWTs.

    **How to test:** Provide `identifier` (or `email` / `phone_number`) and `password`, click
    **Execute**, copy `access_token`, and paste it into the top-right **Authorize** dialog.
    """
    ident = body.identifier or body.email or body.phone_number or ""
    return _service.login(db, phone_number=ident, password=body.password)


@router.post(
    "/api/v1/auth/refresh",
    summary="Refresh Expired JWT Access Token",
    responses={
        200: {
            "description": "Fresh short-lived access_token issued.",
            "content": {
                "application/json": {
                    "example": {
                        "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
                        "token_type": "bearer",
                    }
                }
            },
        }
    },
)
def refresh_token(body: RefreshRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Exchanges a valid `refresh_token` for a fresh short-lived `access_token` without asking
    the user for their password again.

    **How to test:** Paste the `refresh_token` returned by `POST /api/v1/auth/login` and click
    **Execute**.
    """
    return _service.refresh_access_token(db, refresh_token=body.refresh_token)


@router.patch(
    "/api/v1/accounts/{account_id}/verify",
    summary="Upgrade Customer Account KYC Tier (BASIC -> VERIFIED)",
    responses={
        200: {
            "description": "Account upgraded to VERIFIED tier (30,000.00 EGP/day limit).",
            "content": {
                "application/json": {
                    "example": {
                        "user_id": "11111111-2222-3333-4444-555555555555",
                        "verification_level": "VERIFIED",
                        "daily_limit_egp": "30000.00",
                    }
                }
            },
        }
    },
)
def verify_account(
    account_id: uuid.UUID,
    request: Request,
    body: VerifyAccountRequest | None = None,
    actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Upgrades a customer from `BASIC` (5,000 EGP/day) to `VERIFIED` (30,000 EGP/day) and writes
    an immutable `VERIFY_ACCOUNT` row to `audit_logs`.

    **Required role:** `SUPPORT` or `ADMIN`. **Live site impact:** Immediately updates the user's
    KYC badge and daily quota in the web portal.
    """
    return _service.upgrade_verification(
        db,
        target_user_id=account_id,
        actor=actor,
        reason=body.reason if body else "KYC verified",
        correlation_id=get_correlation_id(request),
    )


def _serialize_my_profile(db: Session, actor: UserModel) -> dict[str, Any]:
    user = (
        db.scalars(
            select(UserModel)
            .options(joinedload(UserModel.wallet), joinedload(UserModel.agent_profile))
            .where(UserModel.id == actor.id)
        )
        .unique()
        .one()
    )
    avail, held = (
        compute_wallet_balances(db, user.wallet.id)
        if user.wallet
        else (Decimal("0.00"), Decimal("0.00"))
    )
    return {
        "user_id": str(user.id),
        "wallet_id": str(user.wallet.id) if user.wallet else None,
        "full_name": user.full_name,
        "email": user.email,
        "phone_number": user.phone_number,
        "national_id_masked": None
        if user.national_id.startswith("399")
        else f"{user.national_id[:4]}******{user.national_id[-4:]}",
        "role": user.role,
        "status": user.status,
        "verification_level": user.verification_level,
        "blocked_until": user.blocked_until.isoformat() if user.blocked_until else None,
        "locale": user.locale,
        "available_balance": format_egp(avail),
        "held_balance": format_egp(held),
        "terminal_id": user.agent_profile.terminal_id if user.agent_profile else None,
        "shop_name": user.agent_profile.shop_name if user.agent_profile else None,
        "created_at": user.created_at.isoformat(),
    }


@router.get(
    "/api/v1/accounts/me",
    summary="Read Authenticated User Profile, KYC Tier & Live Balances",
    responses={
        200: {
            "description": "Live authenticated account profile with masked National ID and locale.",
            "content": {
                "application/json": {
                    "example": {
                        "user_id": "11111111-2222-3333-4444-555555555555",
                        "wallet_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                        "full_name": "Karim El-Sayed",
                        "phone_number": "+201012345678",
                        "national_id_masked": "2990******1234",
                        "role": "CUSTOMER",
                        "status": "ACTIVE",
                        "verification_level": "BASIC",
                        "blocked_until": None,
                        "locale": "en-US",
                        "available_balance": "2500.00",
                        "held_balance": "0.00",
                        "terminal_id": None,
                        "shop_name": None,
                        "created_at": "2026-12-16T12:00:00+00:00",
                    }
                }
            },
        }
    },
)
def get_my_profile(
    actor: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Returns the live profile, KYC verification level, account status, velocity freeze timestamp,
    preferred notification locale (`en-US` / `ar-EG`), and live ledger balances for the currently
    authenticated user. **Read-only (`GET`).**"""
    return _serialize_my_profile(db, actor)


@router.patch(
    "/api/v1/accounts/me",
    summary="Update Own Profile Name or Notification Language (US-40)",
    responses={
        200: {
            "description": "Updated profile persisted and logged in audit_logs.",
            "content": {
                "application/json": {
                    "example": {
                        "user_id": "11111111-2222-3333-4444-555555555555",
                        "full_name": "Karim El-Sayed",
                        "locale": "ar-EG",
                    }
                }
            },
        }
    },
)
def update_my_profile(
    body: UpdateProfileRequest,
    request: Request,
    actor: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Updates the signed-in user's `full_name` and/or preferred notification template `locale`
    (`en-US` or `ar-EG` for US-40 bilingual SMS/Push receipts) with immutable audit logging."""
    before = {"full_name": actor.full_name, "locale": actor.locale}
    if body.full_name is not None and body.full_name.strip():
        actor.full_name = body.full_name.strip()
    if body.locale is not None:
        actor.locale = body.locale
    after = {"full_name": actor.full_name, "locale": actor.locale}
    if before != after:
        write_audit_log(
            db,
            actor_id=actor.id,
            actor_role=actor.role,
            action_type="UPDATE_PROFILE",
            entity_type="user",
            entity_id=actor.id,
            reason="Self-service profile/locale update",
            before_state=before,
            after_state=after,
            correlation_id=get_correlation_id(request),
        )
        db.commit()
    return _serialize_my_profile(db, actor)


@router.get(
    "/api/v1/wallets/{wallet_id}",
    summary="Read Live Wallet Balances (Derived from Append-Only Ledger)",
    responses={
        200: {
            "description": "Exact NUMERIC(14,2) available and held EGP balances.",
            "content": {
                "application/json": {
                    "example": {
                        "wallet_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                        "user_id": "11111111-2222-3333-4444-555555555555",
                        "currency": "EGP",
                        "available_balance": "2297.50",
                        "held_balance": "0.00",
                    }
                }
            },
        }
    },
)
def get_wallet(
    wallet_id: uuid.UUID,
    actor: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Computes a wallet's `available_balance` and `held_balance` live via `SUM(ledger_entries)`
    with strict Anti-IDOR ownership checks (customers may only read their own wallet).

    **Read-only (`GET`):** Does not modify any balances.
    """
    return _service.get_wallet_view(db, wallet_id=wallet_id, actor=actor)


@router.get(
    "/api/v1/wallets/{wallet_id}/transactions",
    summary="List Chronological Append-Only Ledger Entries",
    responses={
        200: {
            "description": "Paginated immutable double-bucket ledger entries.",
            "content": {
                "application/json": {
                    "example": {
                        "wallet_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                        "count": 2,
                        "transactions": [
                            {
                                "id": "99999999-8888-7777-6666-555555555555",
                                "entry_type": "TOPUP",
                                "bucket": "AVAILABLE",
                                "amount": "500.00",
                                "reference_id": "TOPUP-A1B2C3D4E5",
                                "created_at": "2026-12-11T14:00:00+00:00",
                            }
                        ],
                    }
                }
            },
        }
    },
)
def get_wallet_transactions(
    wallet_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    actor: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Returns paginated immutable ledger entries (`TOPUP`, `HOLD_DEBIT`, `HOLD_CREDIT`,
    `CAPTURE_HOLD`, `RELEASE_HOLD_*`, `COMMISSION`, `DISPUTE_REFUND`) for a wallet.

    **Read-only (`GET`):** Powers the **Append-Only Ledger** tab in the Customer Workspace.
    """
    return _service.get_wallet_transactions(
        db, wallet_id=wallet_id, actor=actor, limit=limit, offset=offset
    )


@router.post(
    "/api/v1/wallets/{wallet_id}/topups",
    status_code=201,
    summary="Credit EGP Wallet (Simulated Card or Retail Agent Cash)",
    responses={
        201: {
            "description": "Wallet credited atomically via an append-only TOPUP ledger entry.",
            "content": {
                "application/json": {
                    "example": {
                        "reference_id": "TOPUP-A1B2C3D4E5",
                        "wallet_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                        "source": "SIMULATED_CARD",
                        "amount": "500.00",
                        "available_balance": "500.00",
                        "held_balance": "0.00",
                        "currency": "EGP",
                    }
                }
            },
        },
        200: {
            "description": "Idempotent replay — returns the original top-up receipt without double crediting.",
            "content": {
                "application/json": {
                    "example": {
                        "reference_id": "TOPUP-A1B2C3D4E5",
                        "wallet_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                        "source": "SIMULATED_CARD",
                        "amount": "500.00",
                        "available_balance": "500.00",
                        "held_balance": "0.00",
                        "currency": "EGP",
                    }
                }
            },
        },
    },
)
def topup_wallet(
    wallet_id: uuid.UUID,
    body: TopUpRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    actor: UserModel = Depends(require_roles("CUSTOMER", "AGENT", "ADMIN")),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Appends a positive `TOPUP` row to the wallet's `AVAILABLE` ledger bucket under
    `SELECT ... FOR UPDATE` row locking and optional SHA-256 `Idempotency-Key` replay guard.

    **Live site impact:** Immediately raises the wallet's Available Balance in the web portal.
    Use `source="SIMULATED_CARD"` for self top-up or `source="AGENT_CASH"` when logged in as an
    `AGENT`/`ADMIN`.
    """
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


@router.get(
    "/api/v1/agents/{agent_id}/commissions",
    summary="Get Retail Agent 40% Commission Statement",
    responses={
        200: {
            "description": "Exact Decimal commission totals and itemized ledger rows.",
            "content": {
                "application/json": {
                    "example": {
                        "agent_id": "33333333-4444-5555-6666-777777777777",
                        "terminal_id": "TERM-CAIRO-001",
                        "total_commissions_egp": "14.20",
                        "count": 1,
                        "commissions": [
                            {
                                "reference_id": "PAY-20261211-88412A",
                                "amount": "1.00",
                                "created_at": "2026-12-11T14:05:00+00:00",
                            }
                        ],
                    }
                }
            },
        }
    },
)
def get_agent_commissions(
    agent_id: uuid.UUID,
    actor: UserModel = Depends(require_roles("AGENT", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Returns exact `Decimal` total commissions and itemized `COMMISSION` ledger rows earned by
    a retail agent (40% of each `Completed` assisted payment's service fee).

    **Required role:** Owning `AGENT` or `ADMIN`. **Read-only (`GET`).**
    """
    return _service.get_agent_commissions(db, agent_id=agent_id, actor=actor)


@router.post(
    "/api/v1/admin/agents",
    status_code=201,
    summary="Onboard a New Retail Agent & POS Terminal (US-37)",
    responses={
        201: {
            "description": "Retail Agent and POS terminal onboarded with VERIFIED KYC and 0.00 EGP float wallet.",
            "content": {
                "application/json": {
                    "example": {
                        "user_id": "44444444-5555-6666-7777-888888888888",
                        "wallet_id": "bbbbbbbb-cccc-dddd-eeee-ffffffffffff",
                        "role": "AGENT",
                        "terminal_id": "TERM-CAIRO-042",
                        "shop_name": "El-Salam PayLink POS",
                        "verification_level": "VERIFIED",
                    }
                }
            },
        }
    },
)
def onboard_agent_terminal(
    body: OnboardAgentRequest,
    request: Request,
    actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Creates a verified `AGENT` user, EGP float wallet, and unique POS `terminal_id` (e.g.,
    `TERM-CAIRO-042`) with full audit logging.

    **Required role:** `ADMIN`. **Live site impact:** The new agent can sign in directly to the
    **Agent POS** workspace on `http://localhost:3000`.
    """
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


@router.post(
    "/api/v1/support/accounts/{account_id}/block",
    summary="Freeze / Block a User Account with Mandatory Audit Reason",
    responses={
        200: {
            "description": "Account blocked; all future payment attempts will be refused by the Fraud Chain.",
            "content": {
                "application/json": {
                    "example": {
                        "user_id": "11111111-2222-3333-4444-555555555555",
                        "status": "BLOCKED",
                        "reason": "Suspected unauthorized activity",
                    }
                }
            },
        }
    },
)
def block_account(
    account_id: uuid.UUID,
    body: BlockAccountRequest,
    request: Request,
    actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Sets `users.status = 'BLOCKED'` so the Fraud Chain rejects all payment attempts from that
    account, recording the mandatory `reason` in `audit_logs`.

    **Required role:** `SUPPORT` or `ADMIN`. **Live site impact:** Account immediately appears
    `BLOCKED` in the Support Console and cannot settle bills.
    """
    return _service.block_or_unblock_account(
        db,
        target_user_id=account_id,
        actor=actor,
        block=True,
        reason=body.reason,
        correlation_id=get_correlation_id(request),
    )


@router.post(
    "/api/v1/support/accounts/{account_id}/unblock",
    summary="Unfreeze / Reactivate a Blocked User Account",
    responses={
        200: {
            "description": "Account restored to ACTIVE status and velocity freeze cleared.",
            "content": {
                "application/json": {
                    "example": {
                        "user_id": "11111111-2222-3333-4444-555555555555",
                        "status": "ACTIVE",
                        "reason": "Cleared by support",
                    }
                }
            },
        }
    },
)
def unblock_account(
    account_id: uuid.UUID,
    request: Request,
    body: BlockAccountRequest | None = None,
    actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Restores `users.status = 'ACTIVE'`, clears any temporary velocity freeze (`blocked_until`),
    and writes an immutable `UNBLOCK_ACCOUNT` audit log entry.

    **Required role:** `SUPPORT` or `ADMIN`.
    """
    return _service.block_or_unblock_account(
        db,
        target_user_id=account_id,
        actor=actor,
        block=False,
        reason=body.reason if body else "Cleared by support",
        correlation_id=get_correlation_id(request),
    )


@router.get(
    "/api/v1/support/accounts",
    summary="List Registered Accounts, KYC Tiers & Live Balances",
    responses={
        200: {
            "description": "Account roster with masked National IDs and live ledger balances.",
            "content": {
                "application/json": {
                    "example": {
                        "count": 1,
                        "accounts": [
                            {
                                "user_id": "11111111-2222-3333-4444-555555555555",
                                "wallet_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                                "full_name": "Karim El-Sayed",
                                "phone_number": "+201012345678",
                                "national_id_masked": "2990******1234",
                                "role": "CUSTOMER",
                                "status": "ACTIVE",
                                "verification_level": "BASIC",
                                "available_balance": "500.00",
                                "held_balance": "0.00",
                            }
                        ],
                    }
                }
            },
        }
    },
)
def list_accounts_for_support(
    limit: int = Query(default=50, ge=1, le=200),
    _actor: UserModel = Depends(require_roles("SUPPORT", "ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Returns registered accounts with masked National IDs, KYC tiers, status, and live
    Available/Held EGP balances for the **Support Console → Accounts & KYC** queue.

    **Required role:** `SUPPORT` or `ADMIN`. **Read-only (`GET`).**
    """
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
                "email": u.email,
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


@router.get(
    "/api/v1/admin/audit/ledger-integrity",
    summary="Verify Mathematical 0.00 EGP Ledger Integrity Across All Wallets",
    responses={
        200: {
            "description": "Zero-drift mathematical verification across all wallets.",
            "content": {
                "application/json": {
                    "example": {
                        "status": "VERIFIED",
                        "wallets_checked": 4,
                        "total_drift_egp": "0.00",
                        "anomalies": [],
                    }
                }
            },
        }
    },
)
def check_ledger_integrity(
    _actor: UserModel = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Audits every wallet in PostgreSQL to assert `SUM(HELD ledger_entries) == SUM(ACTIVE
    payment_holds)` with `0.00 EGP` drift and zero negative `AVAILABLE` balances (FR-34).

    **Required role:** `ADMIN`. **Read-only (`GET`).**
    """
    return _service.check_ledger_integrity(db)
