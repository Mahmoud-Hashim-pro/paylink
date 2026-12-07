"""Fraud Checks Application Service: loads live DB daily usage & 60s velocity window into Chain of Responsibility."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.core.decimal_utils import ZERO_EGP, quantize_egp
from src.infrastructure.models import PaymentModel, UserModel
from src.modules.accounts_wallet.domain.entities import AccountStatus, VerificationLevel
from src.modules.accounts_wallet.infrastructure.auth_deps import write_audit_log
from src.modules.fees_commissions.application.fee_service import load_config_map
from src.modules.fraud_checks.domain.rules import (
    FraudCheckContext,
    FraudCheckResult,
    build_default_fraud_chain,
)

# Ambiguity Decision #1: Completed + active held in-flight states count toward daily limit
_DAILY_QUOTA_STATUSES = ("FundsHeld", "SentToBiller", "Unknown", "Completed")


class FraudEvaluationService:
    def evaluate(
        self,
        db: Session,
        *,
        user: UserModel,
        bill_amount: Decimal,
        correlation_id: str,
        now: datetime | None = None,
    ) -> FraudCheckResult:
        current_time = now or datetime.now(UTC)
        cfg = load_config_map(db)

        day_start = current_time.replace(hour=0, minute=0, second=0, microsecond=0)
        daily_used = quantize_egp(
            db.scalar(
                select(func.coalesce(func.sum(PaymentModel.bill_amount), Decimal("0.00"))).where(
                    PaymentModel.customer_id == user.id,
                    PaymentModel.created_at >= day_start,
                    PaymentModel.status.in_(_DAILY_QUOTA_STATUSES),
                )
            )
            or ZERO_EGP
        )

        window_sec = int(cfg.get("velocity_window_sec", "60"))
        window_start = current_time - timedelta(seconds=window_sec)
        # Ambiguity Decision #2: Every initiated attempt within 60s counts toward velocity cap
        attempts_in_window = int(
            db.scalar(
                select(func.count(PaymentModel.id)).where(
                    PaymentModel.customer_id == user.id,
                    PaymentModel.created_at >= window_start,
                )
            )
            or 0
        )

        ctx = FraudCheckContext(
            user_id=user.id,
            account_status=AccountStatus(user.status),
            verification_level=VerificationLevel(user.verification_level),
            blocked_until=user.blocked_until,
            bill_amount=quantize_egp(bill_amount),
            daily_used_egp=daily_used,
            attempts_in_window=attempts_in_window,
            now=current_time,
            single_min_egp=Decimal(cfg.get("single_payment_min_egp", "5.00")),
            single_max_egp=Decimal(cfg.get("single_payment_max_egp", "10000.00")),
            basic_daily_limit_egp=Decimal(cfg.get("daily_limit_basic_egp", "5000.00")),
            verified_daily_limit_egp=Decimal(cfg.get("daily_limit_verified_egp", "30000.00")),
            velocity_max_count=int(cfg.get("velocity_max_count", "5")),
            velocity_block_minutes=int(cfg.get("velocity_block_min", "10")),
        )

        chain = build_default_fraud_chain()
        result = chain.handle(ctx)

        if result.should_freeze_account and result.freeze_until is not None:
            user.blocked_until = result.freeze_until
            write_audit_log(
                db,
                actor_id=user.id,
                actor_role=user.role,
                action_type="VELOCITY_AUTO_BLOCK",
                entity_type="user",
                entity_id=user.id,
                reason=result.reason,
                after_state={"blocked_until": result.freeze_until.isoformat()},
                correlation_id=correlation_id,
            )

        return result
