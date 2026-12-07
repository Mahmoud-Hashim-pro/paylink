"""Fees & Commissions Application Service: runtime config-driven Strategy + Decorator + Commission."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.decimal_utils import format_egp, quantize_egp
from src.infrastructure.models import SystemConfigurationModel, UserModel
from src.modules.accounts_wallet.infrastructure.auth_deps import write_audit_log
from src.modules.fees_commissions.domain.strategies import (
    CommissionCalculator,
    FeeContext,
    build_fee_strategy,
)


def load_config_map(db: Session) -> dict[str, str]:
    rows = list(db.scalars(select(SystemConfigurationModel)))
    return {row.config_key: row.config_value for row in rows}


class FeeCommissionService:
    def calculate_fee(
        self,
        db: Session,
        *,
        biller_code: str,
        category: str,
        bill_amount: Decimal,
        now: datetime | None = None,
    ) -> Decimal:
        cfg = load_config_map(db)
        strategy = build_fee_strategy(category=category, config_values=cfg)
        ctx = FeeContext(
            biller_code=biller_code,
            category=category,
            now=now or datetime.now(UTC),
        )
        return strategy.calculate(quantize_egp(bill_amount), ctx)

    def calculate_commission(self, db: Session, *, actual_service_fee: Decimal) -> Decimal:
        cfg = load_config_map(db)
        rate = Decimal(cfg.get("agent_commission_rate", "0.40"))
        return CommissionCalculator(rate).calculate_agent_commission(actual_service_fee)

    def update_business_rules(
        self,
        db: Session,
        *,
        updates: dict[str, str],
        actor: UserModel,
        reason: str,
        correlation_id: str,
    ) -> dict[str, Any]:
        """FR-24: Update fee, limit, or promo values at runtime without redeploying."""
        before: dict[str, str] = {}
        after: dict[str, str] = {}

        for key, raw_val in updates.items():
            val = str(raw_val).strip()
            existing = db.get(SystemConfigurationModel, key)
            if existing is not None:
                before[key] = existing.config_value
                existing.config_value = val
                existing.updated_by_admin_id = actor.id
            else:
                before[key] = ""
                db.add(
                    SystemConfigurationModel(
                        config_key=key,
                        config_value=val,
                        value_type="STRING",
                        updated_by_admin_id=actor.id,
                    )
                )
            after[key] = val

        write_audit_log(
            db,
            actor_id=actor.id,
            actor_role=actor.role,
            action_type="CONFIG_UPDATE",
            entity_type="system_configurations",
            entity_id=None,
            reason=reason or "Admin runtime business rules update",
            before_state=before,
            after_state=after,
            correlation_id=correlation_id,
        )
        db.commit()
        return {"status": "UPDATED", "updated_keys": after}

    def quote_breakdown(
        self,
        db: Session,
        *,
        biller_code: str,
        category: str,
        bill_amount: Decimal,
    ) -> dict[str, str]:
        bill = quantize_egp(bill_amount)
        fee = self.calculate_fee(db, biller_code=biller_code, category=category, bill_amount=bill)
        total = quantize_egp(bill + fee)
        return {
            "bill_amount": format_egp(bill),
            "service_fee": format_egp(fee),
            "total_amount": format_egp(total),
        }
