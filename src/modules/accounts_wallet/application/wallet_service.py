"""Accounts & Wallet Application Service: Auth, KYC, Append-Only Ledger, Locking & Integrity."""

from __future__ import annotations

import json
import re
import secrets
import threading
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.core.decimal_utils import ZERO_EGP, format_egp, quantize_egp
from src.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    DuplicateResourceError,
    IdempotencyConflictError,
    InsufficientFundsError,
    NotFoundError,
    ValidationDomainError,
)
from src.core.security import (
    compute_sha256_hex,
    create_jwt_token,
    decode_jwt_token,
    hash_password,
    verify_password,
)
from src.infrastructure.models import (
    AgentModel,
    IdempotencyKeyModel,
    LedgerEntryModel,
    PaymentHoldModel,
    UserModel,
    WalletModel,
)
from src.infrastructure.seed import PAYLINK_REVENUE_WALLET_ID
from src.modules.accounts_wallet.infrastructure.auth_deps import write_audit_log
from src.modules.biller_catalog.domain.validators import (
    validate_egyptian_national_id,
    validate_egyptian_phone,
)

# Per-wallet lock table used alongside PostgreSQL SELECT FOR UPDATE (ensures SQLite concurrency safety too)
_LOCK_GUARD = threading.Lock()
_WALLET_LOCKS: dict[uuid.UUID, threading.RLock] = {}


@contextmanager
def wallet_mutex(db: Session, wallet_id: uuid.UUID):
    """Acquire process lock (for SQLite tests) + PostgreSQL SELECT ... FOR UPDATE row lock."""
    with _LOCK_GUARD:
        lock = _WALLET_LOCKS.setdefault(wallet_id, threading.RLock())
    is_sqlite = db.bind is not None and db.bind.dialect.name == "sqlite"
    if is_sqlite:
        with lock:
            wallet = db.get(WalletModel, wallet_id)
            if wallet is None:
                raise NotFoundError("WALLET_NOT_FOUND", "Wallet not found.")
            yield wallet
    else:
        stmt = select(WalletModel).where(WalletModel.id == wallet_id).with_for_update()
        wallet = db.scalar(stmt)
        if wallet is None:
            raise NotFoundError("WALLET_NOT_FOUND", "Wallet not found.")
        yield wallet


def compute_wallet_balances(db: Session, wallet_id: uuid.UUID) -> tuple[Decimal, Decimal]:
    """Derive exact Decimal available & held balances strictly via SUM(ledger_entries) (FR-5)."""
    avail = db.scalar(
        select(func.coalesce(func.sum(LedgerEntryModel.amount), Decimal("0.00"))).where(
            LedgerEntryModel.wallet_id == wallet_id,
            LedgerEntryModel.ledger_bucket == "AVAILABLE",
        )
    )
    held = db.scalar(
        select(func.coalesce(func.sum(LedgerEntryModel.amount), Decimal("0.00"))).where(
            LedgerEntryModel.wallet_id == wallet_id,
            LedgerEntryModel.ledger_bucket == "HELD",
        )
    )
    return quantize_egp(avail or ZERO_EGP), quantize_egp(held or ZERO_EGP)


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_egyptian_phone(raw: str) -> str:
    cleaned = raw.strip().replace(" ", "").replace("-", "")
    if re.fullmatch(r"01[0125]\d{8}", cleaned):
        return f"+2{cleaned}"
    return cleaned


def _generate_unique_internal_nid(db: Session) -> str:
    for _ in range(10):
        candidate = "399" + "".join(str(secrets.randbelow(10)) for _ in range(11))
        if db.scalar(select(UserModel.id).where(UserModel.national_id == candidate)) is None:
            return candidate
    return "399" + str(uuid.uuid4().int % 10**11).zfill(11)


class AccountsWalletService:
    def register_customer(
        self,
        db: Session,
        *,
        national_id: str | None = None,
        full_name: str,
        email: str | None = None,
        phone_number: str,
        password: str,
        locale: str = "en-US",
        correlation_id: str,
    ) -> dict[str, Any]:
        nid = (
            validate_egyptian_national_id(national_id)
            if national_id is not None and national_id.strip() != ""
            else _generate_unique_internal_nid(db)
        )
        phone = validate_egyptian_phone(_normalize_egyptian_phone(phone_number))
        clean_email = email.strip().lower() if email and email.strip() else None
        if clean_email and not _EMAIL_RE.fullmatch(clean_email):
            raise ValidationDomainError("INVALID_EMAIL", "Please provide a valid email address.")
        if not full_name.strip():
            raise ValidationDomainError("INVALID_NAME", "Full name is required.")
        if len(password) < 8:
            raise ValidationDomainError("WEAK_PASSWORD", "Password must be at least 8 characters.")

        dup_filter = (UserModel.phone_number == phone) | (UserModel.national_id == nid)
        if clean_email:
            dup_filter = dup_filter | (func.lower(UserModel.email) == clean_email)
        existing = db.scalar(select(UserModel).where(dup_filter))
        if existing is not None:
            raise DuplicateResourceError(
                "ACCOUNT_ALREADY_EXISTS",
                "An account with this email, phone number, or National ID already exists.",
            )

        user = UserModel(
            id=uuid.uuid4(),
            national_id=nid,
            full_name=full_name.strip(),
            email=clean_email,
            phone_number=phone,
            password_hash=hash_password(password),
            role="CUSTOMER",
            status="ACTIVE",
            verification_level="BASIC",
            locale=locale,
        )
        db.add(user)
        db.flush()

        wallet = WalletModel(id=uuid.uuid4(), user_id=user.id, currency="EGP")
        db.add(wallet)
        db.flush()

        write_audit_log(
            db,
            actor_id=user.id,
            actor_role="CUSTOMER",
            action_type="REGISTER_ACCOUNT",
            entity_type="user",
            entity_id=user.id,
            reason="New customer self-registration",
            after_state={
                "user_id": str(user.id),
                "wallet_id": str(wallet.id),
                "verification_level": "BASIC",
            },
            correlation_id=correlation_id,
        )
        db.commit()

        return {
            "user_id": str(user.id),
            "wallet_id": str(wallet.id),
            "full_name": user.full_name,
            "email": user.email,
            "phone_number": user.phone_number,
            "role": user.role,
            "status": user.status,
            "verification_level": user.verification_level,
            "available_balance": "0.00",
            "held_balance": "0.00",
            "currency": "EGP",
        }

    def register_agent_terminal(
        self,
        db: Session,
        *,
        national_id: str,
        full_name: str,
        phone_number: str,
        password: str,
        terminal_id: str,
        shop_name: str,
        actor: UserModel,
        correlation_id: str,
    ) -> dict[str, Any]:
        """FR-37: Onboard a retail POS agent terminal with its dedicated EGP wallet."""
        nid = validate_egyptian_national_id(national_id)
        phone = validate_egyptian_phone(phone_number)
        clean_terminal = terminal_id.strip().upper()
        clean_shop = shop_name.strip()
        if not full_name.strip() or not clean_terminal or not clean_shop:
            raise ValidationDomainError(
                "INVALID_AGENT_INPUT",
                "full_name, terminal_id, and shop_name are required.",
            )
        if len(password) < 8:
            raise ValidationDomainError("WEAK_PASSWORD", "Password must be at least 8 characters.")

        existing_user = db.scalar(
            select(UserModel).where(
                (UserModel.phone_number == phone) | (UserModel.national_id == nid)
            )
        )
        if existing_user is not None:
            raise DuplicateResourceError(
                "ACCOUNT_ALREADY_EXISTS",
                "An account with this phone number or National ID already exists.",
            )
        existing_terminal = db.scalar(
            select(AgentModel).where(AgentModel.terminal_id == clean_terminal)
        )
        if existing_terminal is not None:
            raise DuplicateResourceError(
                "TERMINAL_ALREADY_EXISTS",
                f"Terminal '{clean_terminal}' is already registered.",
            )

        user = UserModel(
            id=uuid.uuid4(),
            national_id=nid,
            full_name=full_name.strip(),
            phone_number=phone,
            password_hash=hash_password(password),
            role="AGENT",
            status="ACTIVE",
            verification_level="VERIFIED",
            locale="en-US",
        )
        db.add(user)
        db.flush()

        wallet = WalletModel(id=uuid.uuid4(), user_id=user.id, currency="EGP")
        db.add(wallet)
        db.add(
            AgentModel(
                user_id=user.id,
                terminal_id=clean_terminal,
                shop_name=clean_shop,
                is_active=True,
            )
        )
        db.flush()

        write_audit_log(
            db,
            actor_id=actor.id,
            actor_role=actor.role,
            action_type="AGENT_ONBOARDED",
            entity_type="agent",
            entity_id=user.id,
            reason=f"Admin onboarded POS terminal {clean_terminal}",
            after_state={
                "agent_id": str(user.id),
                "wallet_id": str(wallet.id),
                "terminal_id": clean_terminal,
                "shop_name": clean_shop,
            },
            correlation_id=correlation_id,
        )
        db.commit()
        return {
            "agent_id": str(user.id),
            "wallet_id": str(wallet.id),
            "full_name": user.full_name,
            "phone_number": user.phone_number,
            "terminal_id": clean_terminal,
            "shop_name": clean_shop,
            "role": user.role,
            "status": user.status,
            "verification_level": user.verification_level,
            "currency": "EGP",
        }

    def login(self, db: Session, *, phone_number: str, password: str) -> dict[str, Any]:
        ident = phone_number.strip()
        if not ident:
            raise AuthenticationError("INVALID_CREDENTIALS", "Email or phone number is required.")
        if "@" in ident:
            user = db.scalar(select(UserModel).where(func.lower(UserModel.email) == ident.lower()))
        else:
            normalized = _normalize_egyptian_phone(ident)
            user = db.scalar(select(UserModel).where(UserModel.phone_number == normalized))
        if user is None or not verify_password(password, user.password_hash):
            raise AuthenticationError("INVALID_CREDENTIALS", "Invalid email/phone or password.")

        settings = get_settings()
        access_token = create_jwt_token(
            subject=str(user.id),
            role=user.role,
            token_type="access",
            secret_key=settings.jwt_secret_key,
            expires_minutes=settings.jwt_access_token_expire_minutes,
        )
        refresh_token = create_jwt_token(
            subject=str(user.id),
            role=user.role,
            token_type="refresh",
            secret_key=settings.jwt_secret_key,
            expires_minutes=settings.jwt_refresh_token_expire_minutes,
        )
        wallet = db.scalar(select(WalletModel).where(WalletModel.user_id == user.id))
        agent = db.get(AgentModel, user.id)
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user_id": str(user.id),
            "wallet_id": str(wallet.id) if wallet else None,
            "full_name": user.full_name,
            "email": user.email,
            "phone_number": user.phone_number,
            "role": user.role,
            "verification_level": user.verification_level,
            "terminal_id": agent.terminal_id if agent else None,
        }

    def refresh_access_token(self, db: Session, *, refresh_token: str) -> dict[str, Any]:
        settings = get_settings()
        claims = decode_jwt_token(refresh_token, settings.jwt_secret_key, expected_type="refresh")
        user_id = uuid.UUID(str(claims["sub"]))
        user = db.get(UserModel, user_id)
        if user is None:
            raise AuthenticationError("USER_NOT_FOUND", "User not found.")
        new_access = create_jwt_token(
            subject=str(user.id),
            role=user.role,
            token_type="access",
            secret_key=settings.jwt_secret_key,
            expires_minutes=settings.jwt_access_token_expire_minutes,
        )
        return {"access_token": new_access, "token_type": "bearer"}

    def upgrade_verification(
        self,
        db: Session,
        *,
        target_user_id: uuid.UUID,
        actor: UserModel,
        reason: str,
        correlation_id: str,
    ) -> dict[str, Any]:
        user = db.get(UserModel, target_user_id)
        if user is None:
            raise NotFoundError("ACCOUNT_NOT_FOUND", "Account not found.")
        prev_level = user.verification_level
        user.verification_level = "VERIFIED"
        write_audit_log(
            db,
            actor_id=actor.id,
            actor_role=actor.role,
            action_type="VERIFY_ACCOUNT",
            entity_type="user",
            entity_id=user.id,
            reason=reason or "KYC documents approved",
            before_state={"verification_level": prev_level},
            after_state={"verification_level": "VERIFIED"},
            correlation_id=correlation_id,
        )
        db.commit()
        return {
            "user_id": str(user.id),
            "verification_level": user.verification_level,
            "status": user.status,
        }

    def block_or_unblock_account(
        self,
        db: Session,
        *,
        target_user_id: uuid.UUID,
        actor: UserModel,
        block: bool,
        reason: str,
        correlation_id: str,
    ) -> dict[str, Any]:
        if block and not reason.strip():
            raise ValidationDomainError(
                "REASON_REQUIRED", "A non-empty reason is required to block an account."
            )
        user = db.get(UserModel, target_user_id)
        if user is None:
            raise NotFoundError("ACCOUNT_NOT_FOUND", "Account not found.")

        before = {"status": user.status, "blocked_until": str(user.blocked_until)}
        if block:
            user.status = "BLOCKED"
        else:
            user.status = "ACTIVE"
            user.blocked_until = None

        write_audit_log(
            db,
            actor_id=actor.id,
            actor_role=actor.role,
            action_type="BLOCK_ACCOUNT" if block else "UNBLOCK_ACCOUNT",
            entity_type="user",
            entity_id=user.id,
            reason=reason.strip() or "Unblocked by support",
            before_state=before,
            after_state={"status": user.status, "blocked_until": str(user.blocked_until)},
            correlation_id=correlation_id,
        )
        db.commit()
        return {
            "user_id": str(user.id),
            "status": user.status,
            "blocked_until": user.blocked_until.isoformat() if user.blocked_until else None,
        }

    def get_wallet_view(
        self, db: Session, *, wallet_id: uuid.UUID, actor: UserModel
    ) -> dict[str, Any]:
        wallet = db.get(WalletModel, wallet_id)
        if wallet is None:
            raise NotFoundError("WALLET_NOT_FOUND", "Wallet not found.")
        if actor.role not in {"SUPPORT", "ADMIN"} and wallet.user_id != actor.id:
            raise AuthorizationError("FORBIDDEN", "You may only view your own wallet.")

        avail, held = compute_wallet_balances(db, wallet.id)
        return {
            "wallet_id": str(wallet.id),
            "user_id": str(wallet.user_id),
            "currency": wallet.currency,
            "available_balance": format_egp(avail),
            "held_balance": format_egp(held),
        }

    def get_wallet_transactions(
        self,
        db: Session,
        *,
        wallet_id: uuid.UUID,
        actor: UserModel,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        wallet = db.get(WalletModel, wallet_id)
        if wallet is None:
            raise NotFoundError("WALLET_NOT_FOUND", "Wallet not found.")
        if actor.role not in {"SUPPORT", "ADMIN"} and wallet.user_id != actor.id:
            raise AuthorizationError("FORBIDDEN", "You may only view your own transactions.")

        rows = list(
            db.scalars(
                select(LedgerEntryModel)
                .where(LedgerEntryModel.wallet_id == wallet_id)
                .order_by(desc(LedgerEntryModel.created_at))
                .offset(offset)
                .limit(min(max(limit, 1), 200))
            )
        )
        return {
            "wallet_id": str(wallet_id),
            "count": len(rows),
            "transactions": [
                {
                    "id": str(r.id),
                    "ledger_bucket": r.ledger_bucket,
                    "entry_type": r.entry_type,
                    "amount": format_egp(r.amount),
                    "reference_id": r.reference_id,
                    "correlation_id": r.correlation_id,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ],
        }

    def topup_wallet(
        self,
        db: Session,
        *,
        wallet_id: uuid.UUID,
        actor: UserModel,
        amount: Decimal,
        source: str,
        idempotency_key: str | None,
        correlation_id: str,
    ) -> tuple[dict[str, Any], int]:
        amt = quantize_egp(amount)
        if amt <= ZERO_EGP:
            raise ValidationDomainError(
                "INVALID_AMOUNT", "Top-up amount must be strictly positive."
            )

        clean_source = source.upper().strip()
        if clean_source not in {"SIMULATED_CARD", "AGENT_CASH"}:
            raise ValidationDomainError(
                "INVALID_TOPUP_SOURCE", "Source must be SIMULATED_CARD or AGENT_CASH."
            )

        wallet = db.get(WalletModel, wallet_id)
        if wallet is None:
            raise NotFoundError("WALLET_NOT_FOUND", "Wallet not found.")

        # Strict RBAC & Anti-IDOR enforcement (ST-16)
        if (
            clean_source == "SIMULATED_CARD"
            and wallet.user_id != actor.id
            and actor.role != "ADMIN"
        ):
            raise AuthorizationError(
                "FORBIDDEN", "Cannot perform card top-up on another user's wallet."
            )
        if clean_source == "AGENT_CASH" and actor.role not in {"AGENT", "ADMIN"}:
            raise AuthorizationError(
                "FORBIDDEN", "Only an authenticated AGENT may deposit cash top-ups."
            )

        idem_row: IdempotencyKeyModel | None = None
        req_hash = compute_sha256_hex(
            json.dumps(
                {"wallet_id": str(wallet_id), "amount": format_egp(amt), "source": clean_source},
                sort_keys=True,
            ).encode("utf-8")
        )
        if idempotency_key:
            existing = db.scalar(
                select(IdempotencyKeyModel).where(
                    IdempotencyKeyModel.user_id == actor.id,
                    IdempotencyKeyModel.idempotency_key == idempotency_key,
                )
            )
            if existing is not None:
                if existing.request_sha256 != req_hash:
                    raise IdempotencyConflictError()
                if (
                    existing.processing_status == "COMPLETED"
                    and existing.response_payload is not None
                ):
                    return existing.response_payload, existing.http_status_code or 200
                raise IdempotencyConflictError(
                    "IDEMPOTENCY_IN_PROGRESS", "Top-up is currently in progress."
                )

            idem_row = IdempotencyKeyModel(
                id=uuid.uuid4(),
                user_id=actor.id,
                idempotency_key=idempotency_key,
                endpoint_path=f"/api/v1/wallets/{wallet_id}/topups",
                request_sha256=req_hash,
                processing_status="IN_PROGRESS",
                expires_at=datetime.now(UTC) + timedelta(hours=24),
            )
            db.add(idem_row)
            db.flush()

        ref_id = f"TOPUP-{uuid.uuid4().hex[:10].upper()}"
        with wallet_mutex(db, wallet_id) as locked_wallet:
            entry = LedgerEntryModel(
                id=uuid.uuid4(),
                wallet_id=locked_wallet.id,
                ledger_bucket="AVAILABLE",
                entry_type="TOPUP",
                amount=amt,
                reference_id=ref_id,
                correlation_id=correlation_id,
            )
            db.add(entry)
            locked_wallet.lock_version += 1
            db.flush()

            avail, held = compute_wallet_balances(db, locked_wallet.id)
            write_audit_log(
                db,
                actor_id=actor.id,
                actor_role=actor.role,
                action_type="TOPUP",
                entity_type="wallet",
                entity_id=locked_wallet.id,
                reason=f"Wallet top-up via {clean_source}",
                after_state={
                    "reference_id": ref_id,
                    "amount": format_egp(amt),
                    "available_balance": format_egp(avail),
                },
                correlation_id=correlation_id,
            )
            payload = {
                "reference_id": ref_id,
                "wallet_id": str(locked_wallet.id),
                "source": clean_source,
                "amount": format_egp(amt),
                "available_balance": format_egp(avail),
                "held_balance": format_egp(held),
                "currency": "EGP",
            }
            if idem_row is not None:
                idem_row.processing_status = "COMPLETED"
                idem_row.http_status_code = 201
                idem_row.response_payload = payload
            db.commit()
            return payload, 201

    def place_hold_in_tx(
        self,
        db: Session,
        *,
        wallet_id: uuid.UUID,
        payment_id: uuid.UUID,
        total_amount: Decimal,
        reference_id: str,
        actor_id: uuid.UUID,
        actor_role: str,
        correlation_id: str,
    ) -> PaymentHoldModel:
        """Place atomic ledger hold inside an already-locked wallet context."""
        req = quantize_egp(total_amount)
        avail, _ = compute_wallet_balances(db, wallet_id)
        if avail < req:
            raise InsufficientFundsError(
                f"Available balance {avail:.2f} EGP is insufficient for total {req:.2f} EGP."
            )

        hold = PaymentHoldModel(
            id=uuid.uuid4(),
            wallet_id=wallet_id,
            payment_id=payment_id,
            amount=req,
            status="ACTIVE",
        )
        db.add(hold)
        db.add(
            LedgerEntryModel(
                id=uuid.uuid4(),
                wallet_id=wallet_id,
                ledger_bucket="AVAILABLE",
                entry_type="HOLD_DEBIT",
                amount=-req,
                reference_id=reference_id,
                correlation_id=correlation_id,
            )
        )
        db.add(
            LedgerEntryModel(
                id=uuid.uuid4(),
                wallet_id=wallet_id,
                ledger_bucket="HELD",
                entry_type="HOLD_CREDIT",
                amount=req,
                reference_id=reference_id,
                correlation_id=correlation_id,
            )
        )
        write_audit_log(
            db,
            actor_id=actor_id,
            actor_role=actor_role,
            action_type="HOLD",
            entity_type="payment",
            entity_id=payment_id,
            reason=f"Reserved {req:.2f} EGP before biller dispatch",
            after_state={"amount": format_egp(req), "reference_id": reference_id},
            correlation_id=correlation_id,
        )
        return hold

    def capture_hold_and_settle_in_tx(
        self,
        db: Session,
        *,
        payment_id: uuid.UUID,
        reference_id: str,
        service_fee: Decimal,
        agent_id: uuid.UUID | None,
        agent_commission: Decimal,
        actor_id: uuid.UUID | None,
        actor_role: str,
        correlation_id: str,
    ) -> None:
        """Capture ACTIVE hold once, credit PayLink revenue and optional 40% agent commission."""
        hold = db.scalar(select(PaymentHoldModel).where(PaymentHoldModel.payment_id == payment_id))
        if hold is None or hold.status != "ACTIVE":
            return

        hold.status = "CAPTURED"
        hold.resolved_at = datetime.now(UTC)

        db.add(
            LedgerEntryModel(
                id=uuid.uuid4(),
                wallet_id=hold.wallet_id,
                ledger_bucket="HELD",
                entry_type="CAPTURE_HOLD",
                amount=-hold.amount,
                reference_id=reference_id,
                correlation_id=correlation_id,
            )
        )

        fee = quantize_egp(service_fee)
        comm = quantize_egp(agent_commission) if agent_id is not None else ZERO_EGP
        net_fee_revenue = quantize_egp(fee - comm)

        if net_fee_revenue > ZERO_EGP:
            db.add(
                LedgerEntryModel(
                    id=uuid.uuid4(),
                    wallet_id=PAYLINK_REVENUE_WALLET_ID,
                    ledger_bucket="REVENUE",
                    entry_type="FEE_INCOME",
                    amount=net_fee_revenue,
                    reference_id=reference_id,
                    correlation_id=correlation_id,
                )
            )

        if agent_id is not None:
            agent_wallet = db.scalar(select(WalletModel).where(WalletModel.user_id == agent_id))
            if agent_wallet is not None and comm > ZERO_EGP:
                db.add(
                    LedgerEntryModel(
                        id=uuid.uuid4(),
                        wallet_id=agent_wallet.id,
                        ledger_bucket="AVAILABLE",
                        entry_type="COMMISSION",
                        amount=comm,
                        reference_id=reference_id,
                        correlation_id=correlation_id,
                    )
                )
            write_audit_log(
                db,
                actor_id=actor_id,
                actor_role=actor_role,
                action_type="COMMISSION",
                entity_type="payment",
                entity_id=payment_id,
                reason="Agent 40% service fee commission recorded on payment completion"
                + (" (zero-fee promotion active)" if comm == ZERO_EGP else ""),
                after_state={"agent_id": str(agent_id), "commission_egp": format_egp(comm)},
                correlation_id=correlation_id,
            )

        write_audit_log(
            db,
            actor_id=actor_id,
            actor_role=actor_role,
            action_type="CAPTURE",
            entity_type="payment",
            entity_id=payment_id,
            reason="Captured hold upon biller confirmation",
            after_state={
                "captured_amount": format_egp(hold.amount),
                "net_fee_revenue": format_egp(net_fee_revenue),
            },
            correlation_id=correlation_id,
        )

    def release_hold_in_tx(
        self,
        db: Session,
        *,
        payment_id: uuid.UUID,
        reference_id: str,
        reason: str,
        actor_id: uuid.UUID | None,
        actor_role: str,
        correlation_id: str,
    ) -> None:
        """Atomically release ACTIVE hold via paired immutable ledger entries (FR-5 & FR-12)."""
        hold = db.scalar(select(PaymentHoldModel).where(PaymentHoldModel.payment_id == payment_id))
        if hold is None or hold.status != "ACTIVE":
            return

        hold.status = "RELEASED"
        hold.resolved_at = datetime.now(UTC)

        db.add(
            LedgerEntryModel(
                id=uuid.uuid4(),
                wallet_id=hold.wallet_id,
                ledger_bucket="HELD",
                entry_type="RELEASE_HOLD_DEBIT",
                amount=-hold.amount,
                reference_id=reference_id,
                correlation_id=correlation_id,
            )
        )
        db.add(
            LedgerEntryModel(
                id=uuid.uuid4(),
                wallet_id=hold.wallet_id,
                ledger_bucket="AVAILABLE",
                entry_type="RELEASE_HOLD_CREDIT",
                amount=hold.amount,
                reference_id=reference_id,
                correlation_id=correlation_id,
            )
        )
        write_audit_log(
            db,
            actor_id=actor_id,
            actor_role=actor_role,
            action_type="RELEASE",
            entity_type="payment",
            entity_id=payment_id,
            reason=reason,
            after_state={"released_amount": format_egp(hold.amount), "reference_id": reference_id},
            correlation_id=correlation_id,
        )

    def get_agent_commissions(
        self, db: Session, *, agent_id: uuid.UUID, actor: UserModel
    ) -> dict[str, Any]:
        if actor.role != "ADMIN" and actor.id != agent_id:
            raise AuthorizationError("FORBIDDEN", "Agents may only view their own commissions.")
        agent_wallet = db.scalar(select(WalletModel).where(WalletModel.user_id == agent_id))
        if agent_wallet is None:
            raise NotFoundError("AGENT_NOT_FOUND", "Agent wallet not found.")

        rows = list(
            db.scalars(
                select(LedgerEntryModel)
                .where(
                    LedgerEntryModel.wallet_id == agent_wallet.id,
                    LedgerEntryModel.entry_type == "COMMISSION",
                )
                .order_by(desc(LedgerEntryModel.created_at))
            )
        )
        total = quantize_egp(sum((r.amount for r in rows), ZERO_EGP))
        return {
            "agent_id": str(agent_id),
            "total_commissions_egp": format_egp(total),
            "count": len(rows),
            "commissions": [
                {
                    "id": str(r.id),
                    "reference_id": r.reference_id,
                    "amount": format_egp(r.amount),
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ],
        }

    def check_ledger_integrity(self, db: Session) -> dict[str, Any]:
        """FR-34 / AT-47: Assert 0.00 drift between HELD ledger sums and ACTIVE payment_holds & 0 negative balances."""
        wallets = list(db.scalars(select(WalletModel)))
        anomalies: list[dict[str, Any]] = []
        total_drift = ZERO_EGP

        for w in wallets:
            avail, held = compute_wallet_balances(db, w.id)
            active_holds_sum = quantize_egp(
                db.scalar(
                    select(func.coalesce(func.sum(PaymentHoldModel.amount), Decimal("0.00"))).where(
                        PaymentHoldModel.wallet_id == w.id,
                        PaymentHoldModel.status == "ACTIVE",
                    )
                )
                or ZERO_EGP
            )
            drift = abs(held - active_holds_sum)
            total_drift += drift
            if avail < ZERO_EGP:
                anomalies.append(
                    {
                        "wallet_id": str(w.id),
                        "issue": "NEGATIVE_AVAILABLE",
                        "available": format_egp(avail),
                    }
                )
            if drift != ZERO_EGP:
                anomalies.append(
                    {
                        "wallet_id": str(w.id),
                        "issue": "HELD_MISMATCH",
                        "held_ledger": format_egp(held),
                        "active_holds": format_egp(active_holds_sum),
                    }
                )

        return {
            "status": "VERIFIED" if not anomalies else "DRIFT_DETECTED",
            "wallets_checked": len(wallets),
            "total_drift_egp": format_egp(total_drift),
            "anomalies": anomalies,
        }
