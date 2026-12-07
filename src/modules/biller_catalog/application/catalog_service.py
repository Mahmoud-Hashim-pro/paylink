"""Biller Catalog Application Service: CRUD billers/services and SEO JSON-LD public discovery."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from src.core.decimal_utils import format_egp, quantize_egp
from src.core.exceptions import BillerNotFoundError, DuplicateResourceError
from src.infrastructure.models import BillerModel, BillerServiceModel, FeeRuleModel, UserModel
from src.modules.accounts_wallet.infrastructure.auth_deps import write_audit_log


class BillerCatalogService:
    def list_active_billers(self, db: Session) -> list[dict[str, Any]]:
        billers = list(
            db.scalars(
                select(BillerModel)
                .options(joinedload(BillerModel.services))
                .where(BillerModel.is_active.is_(True))
                .order_by(BillerModel.code)
            ).unique()
        )
        return [self._serialize_biller(b) for b in billers]

    def create_biller(
        self,
        db: Session,
        *,
        code: str,
        name: str,
        category: str,
        protocol_type: str,
        endpoint_url: str,
        active_api_version: str,
        service_code: str,
        service_display_name: str,
        required_input_fields: dict[str, Any],
        min_amount: Decimal,
        max_amount: Decimal,
        actor: UserModel,
        correlation_id: str,
    ) -> dict[str, Any]:
        norm_code = code.upper().strip()
        if db.scalar(select(BillerModel).where(BillerModel.code == norm_code)) is not None:
            raise DuplicateResourceError(
                "BILLER_ALREADY_EXISTS", f"Biller '{norm_code}' already exists."
            )

        biller = BillerModel(
            id=uuid.uuid4(),
            code=norm_code,
            name=name.strip(),
            category=category.upper().strip(),
            protocol_type=protocol_type.upper().strip(),
            active_api_version=active_api_version.lower().strip(),
            endpoint_url=endpoint_url.strip(),
            is_active=True,
        )
        db.add(biller)
        db.flush()

        service = BillerServiceModel(
            id=uuid.uuid4(),
            biller_id=biller.id,
            service_code=service_code.upper().strip(),
            display_name=service_display_name.strip(),
            min_amount=quantize_egp(min_amount),
            max_amount=quantize_egp(max_amount),
            required_input_fields=required_input_fields,
            is_active=True,
        )
        db.add(service)
        db.flush()

        db.add(
            FeeRuleModel(
                id=uuid.uuid4(),
                biller_service_id=service.id,
                strategy_type="FIXED",
                strategy_params={"fixed_fee": "2.50"},
                is_active=True,
            )
        )
        write_audit_log(
            db,
            actor_id=actor.id,
            actor_role=actor.role,
            action_type="BILLER_CREATE",
            entity_type="biller",
            entity_id=biller.id,
            reason=f"Admin onboarded biller {norm_code}",
            after_state={"code": norm_code, "service_code": service.service_code},
            correlation_id=correlation_id,
        )
        db.commit()
        db.refresh(biller)
        return self._serialize_biller(biller)

    def update_biller(
        self,
        db: Session,
        *,
        biller_code: str,
        updates: dict[str, Any],
        actor: UserModel,
        correlation_id: str,
    ) -> dict[str, Any]:
        biller = db.scalar(
            select(BillerModel)
            .options(joinedload(BillerModel.services))
            .where(BillerModel.code == biller_code.upper().strip())
        )
        if biller is None:
            raise BillerNotFoundError(biller_code)

        before = {
            "is_active": biller.is_active,
            "active_api_version": biller.active_api_version,
            "endpoint_url": biller.endpoint_url,
            "name": biller.name,
        }
        for field in ("is_active", "active_api_version", "endpoint_url", "name"):
            if field in updates and updates[field] is not None:
                setattr(biller, field, updates[field])

        after = {
            "is_active": biller.is_active,
            "active_api_version": biller.active_api_version,
            "endpoint_url": biller.endpoint_url,
            "name": biller.name,
        }
        write_audit_log(
            db,
            actor_id=actor.id,
            actor_role=actor.role,
            action_type="BILLER_EDIT",
            entity_type="biller",
            entity_id=biller.id,
            reason=f"Admin updated biller {biller.code}",
            before_state=before,
            after_state=after,
            correlation_id=correlation_id,
        )
        db.commit()
        return self._serialize_biller(biller)

    def build_seo_jsonld_catalog(self, db: Session, *, base_url: str) -> dict[str, Any]:
        """FR-39 / AT-49 / ST-45: Valid schema.org/PaymentService JSON-LD public catalog."""
        active = self.list_active_billers(db)
        return {
            "@context": "https://schema.org",
            "@type": "PaymentService",
            "name": "PayLink Egypt Utility Bill-Payment Catalog",
            "url": f"{base_url.rstrip('/')}/catalog",
            "areaServed": {"@type": "Country", "name": "Egypt"},
            "currenciesAccepted": "EGP",
            "provider": {"@type": "Organization", "name": "PayLink"},
            "hasOfferCatalog": {
                "@type": "OfferCatalog",
                "name": "Supported Egyptian Utility Billers",
                "itemListElement": [
                    {
                        "@type": "Offer",
                        "itemOffered": {
                            "@type": "Service",
                            "name": b["name"],
                            "serviceType": b["category"],
                            "identifier": b["code"],
                        },
                    }
                    for b in active
                ],
            },
            "billers": active,
        }

    @staticmethod
    def _serialize_biller(biller: BillerModel) -> dict[str, Any]:
        return {
            "id": str(biller.id),
            "code": biller.code,
            "name": biller.name,
            "category": biller.category,
            "protocol_type": biller.protocol_type,
            "active_api_version": biller.active_api_version,
            "is_active": biller.is_active,
            "services": [
                {
                    "id": str(s.id),
                    "service_code": s.service_code,
                    "display_name": s.display_name,
                    "min_amount": format_egp(s.min_amount),
                    "max_amount": format_egp(s.max_amount),
                    "required_input_fields": s.required_input_fields,
                    "is_active": s.is_active,
                }
                for s in biller.services
                if s.is_active
            ],
        }
