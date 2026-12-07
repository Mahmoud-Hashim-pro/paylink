"""Reconciliation Application Service: Nightly Settlement CSV Matching, Unknown Resolution & Discrepancies."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.decimal_utils import ZERO_EGP, format_egp, quantize_egp
from src.core.exceptions import (
    BillerNotFoundError,
    DuplicateResourceError,
    NotFoundError,
    ValidationDomainError,
)
from src.core.security import compute_sha256_hex
from src.infrastructure.models import (
    BillerModel,
    BillerServiceModel,
    PaymentModel,
    PaymentStateTransitionModel,
    ReconciliationDiscrepancyModel,
    SettlementBatchModel,
    UserModel,
    WalletModel,
)
from src.modules.accounts_wallet.application.wallet_service import (
    AccountsWalletService,
    wallet_mutex,
)
from src.modules.accounts_wallet.infrastructure.auth_deps import write_audit_log
from src.modules.notifications.domain.observer_command import (
    IDomainEventBus,
    PaymentCompletedEvent,
    PaymentFailedAndRefundedEvent,
)
from src.modules.payment_processing.domain.payment import Payment


class ReconciliationService:
    def __init__(
        self,
        *,
        wallet_service: AccountsWalletService,
        event_bus: IDomainEventBus,
    ) -> None:
        self._wallet = wallet_service
        self._bus = event_bus

    def run_reconciliation(
        self,
        db: Session,
        *,
        biller_code: str,
        file_name: str,
        csv_content: str,
        settlement_date: date | None,
        actor: UserModel,
        correlation_id: str,
    ) -> dict[str, Any]:
        biller = db.scalar(
            select(BillerModel).where(BillerModel.code == biller_code.upper().strip())
        )
        if biller is None:
            raise BillerNotFoundError(biller_code)

        file_sha = compute_sha256_hex(csv_content.encode("utf-8"))
        if (
            db.scalar(
                select(SettlementBatchModel).where(SettlementBatchModel.file_sha256 == file_sha)
            )
            is not None
        ):
            raise DuplicateResourceError(
                "DUPLICATE_SETTLEMENT_FILE",
                "This settlement CSV file (SHA-256) has already been processed.",
            )

        batch = SettlementBatchModel(
            id=uuid.uuid4(),
            biller_id=biller.id,
            settlement_date=settlement_date or datetime.now(UTC).date(),
            file_name=file_name,
            file_sha256=file_sha,
            status="PROCESSED",
        )
        db.add(batch)
        db.flush()

        reader = csv.DictReader(io.StringIO(csv_content.strip()))
        csv_rows = list(reader)
        seen_refs: set[str] = set()
        matched_count = 0
        resolved_unknown_completed = 0
        resolved_unknown_refunded = 0
        discrepancies_out: list[dict[str, Any]] = []
        total_settled = ZERO_EGP
        events_to_publish = []

        for row in csv_rows:
            ref = (row.get("payment_reference") or "").strip()
            bref = (row.get("biller_reference") or ref).strip()
            amt = quantize_egp(str(row.get("amount") or row.get("amount_egp") or "0.00"))
            total_settled += amt
            seen_refs.add(ref)

            payment_row = db.scalar(
                select(PaymentModel).where(PaymentModel.reference_number == ref)
            )
            if payment_row is None:
                disc = ReconciliationDiscrepancyModel(
                    id=uuid.uuid4(),
                    batch_id=batch.id,
                    payment_id=None,
                    biller_reference=bref,
                    discrepancy_type="MISSING_INTERNAL",
                    internal_amount=ZERO_EGP,
                    biller_amount=amt,
                    resolution_status="OPEN",
                )
                db.add(disc)
                discrepancies_out.append(self._serialize_disc(disc))
                continue

            if payment_row.status in {"Failed", "Refunded", "Rejected"}:
                # Hard Case #7 (IT-17): Settlement CSV lists a payment PayLink has as Failed/Refunded!
                disc = ReconciliationDiscrepancyModel(
                    id=uuid.uuid4(),
                    batch_id=batch.id,
                    payment_id=payment_row.id,
                    biller_reference=bref,
                    discrepancy_type="PAID_AT_BILLER_FAILED_INTERNAL",
                    internal_amount=payment_row.bill_amount,
                    biller_amount=amt,
                    resolution_status="OPEN",
                )
                db.add(disc)
                discrepancies_out.append(self._serialize_disc(disc))
                continue

            if payment_row.status == "Completed":
                if payment_row.bill_amount != amt:
                    disc = ReconciliationDiscrepancyModel(
                        id=uuid.uuid4(),
                        batch_id=batch.id,
                        payment_id=payment_row.id,
                        biller_reference=bref,
                        discrepancy_type="AMOUNT_MISMATCH",
                        internal_amount=payment_row.bill_amount,
                        biller_amount=amt,
                        resolution_status="OPEN",
                    )
                    db.add(disc)
                    discrepancies_out.append(self._serialize_disc(disc))
                else:
                    matched_count += 1
                continue

            if payment_row.status in {"Unknown", "SentToBiller"}:
                # IT-18: Unknown payment confirmed present in settlement CSV -> Completed & capture hold!
                wallet = db.scalar(
                    select(WalletModel).where(WalletModel.user_id == payment_row.customer_id)
                )
                user = db.get(UserModel, payment_row.customer_id)
                assert wallet is not None and user is not None
                with wallet_mutex(db, wallet.id):
                    domain_pay = Payment.rehydrate(
                        status=payment_row.status,
                        id=payment_row.id,
                        reference_number=payment_row.reference_number,
                        idempotency_key=payment_row.idempotency_key,
                        customer_id=payment_row.customer_id,
                        agent_id=payment_row.agent_id,
                        biller_service_id=payment_row.biller_service_id,
                        bill_amount=payment_row.bill_amount,
                        service_fee=payment_row.service_fee,
                        total_amount=payment_row.total_amount,
                        agent_commission=payment_row.agent_commission,
                    )
                    prev = payment_row.status
                    domain_pay.confirm_completed(bref)
                    payment_row.status = domain_pay.status.value
                    payment_row.biller_reference = bref
                    self._wallet.capture_hold_and_settle_in_tx(
                        db,
                        payment_id=payment_row.id,
                        reference_id=payment_row.reference_number,
                        service_fee=payment_row.service_fee,
                        agent_id=payment_row.agent_id,
                        agent_commission=payment_row.agent_commission,
                        actor_id=actor.id,
                        actor_role="RECONCILIATION",
                        correlation_id=correlation_id,
                    )
                    db.add(
                        PaymentStateTransitionModel(
                            id=uuid.uuid4(),
                            payment_id=payment_row.id,
                            from_state=prev,
                            to_state="Completed",
                            trigger_event="SETTLEMENT_FILE_CONFIRMED",
                            actor_type="RECONCILIATION",
                            correlation_id=correlation_id,
                        )
                    )
                    resolved_unknown_completed += 1
                    matched_count += 1
                    events_to_publish.append(
                        PaymentCompletedEvent(
                            event_type="PaymentCompleted",
                            correlation_id=correlation_id,
                            payment_id=payment_row.id,
                            user_id=user.id,
                            recipient_phone=user.phone_number,
                            reference_number=payment_row.reference_number,
                            biller_name=biller.name,
                            bill_amount=payment_row.bill_amount,
                            service_fee=payment_row.service_fee,
                            total_amount=payment_row.total_amount,
                            biller_reference=bref,
                            locale=user.locale,
                        )
                    )

        # IT-19: Remaining Unknown payments for this biller NOT present in settlement CSV -> Failed -> Refunded!
        svc_ids = [
            s.id
            for s in db.scalars(
                select(BillerServiceModel).where(BillerServiceModel.biller_id == biller.id)
            )
        ]
        unknown_rows = list(
            db.scalars(
                select(PaymentModel).where(
                    PaymentModel.biller_service_id.in_(svc_ids),
                    PaymentModel.status == "Unknown",
                )
            )
        )
        for u_pay in unknown_rows:
            if u_pay.reference_number in seen_refs:
                continue
            wallet = db.scalar(select(WalletModel).where(WalletModel.user_id == u_pay.customer_id))
            user = db.get(UserModel, u_pay.customer_id)
            assert wallet is not None and user is not None
            with wallet_mutex(db, wallet.id):
                domain_pay = Payment.rehydrate(
                    status=u_pay.status,
                    id=u_pay.id,
                    reference_number=u_pay.reference_number,
                    idempotency_key=u_pay.idempotency_key,
                    customer_id=u_pay.customer_id,
                    agent_id=u_pay.agent_id,
                    biller_service_id=u_pay.biller_service_id,
                    bill_amount=u_pay.bill_amount,
                    service_fee=u_pay.service_fee,
                    total_amount=u_pay.total_amount,
                    agent_commission=u_pay.agent_commission,
                )
                domain_pay.mark_failed("NOT_IN_SETTLEMENT_FILE")
                u_pay.status = domain_pay.status.value
                u_pay.failure_reason = "NOT_IN_SETTLEMENT_FILE"
                db.add(
                    PaymentStateTransitionModel(
                        id=uuid.uuid4(),
                        payment_id=u_pay.id,
                        from_state="Unknown",
                        to_state="Failed",
                        trigger_event="NOT_IN_SETTLEMENT_FILE",
                        actor_type="RECONCILIATION",
                        correlation_id=correlation_id,
                    )
                )
                self._wallet.release_hold_in_tx(
                    db,
                    payment_id=u_pay.id,
                    reference_id=u_pay.reference_number,
                    reason="Nightly reconciliation confirmed biller never received payment",
                    actor_id=actor.id,
                    actor_role="RECONCILIATION",
                    correlation_id=correlation_id,
                )
                domain_pay.mark_refunded()
                u_pay.status = domain_pay.status.value
                db.add(
                    PaymentStateTransitionModel(
                        id=uuid.uuid4(),
                        payment_id=u_pay.id,
                        from_state="Failed",
                        to_state="Refunded",
                        trigger_event="HOLD_RELEASED",
                        actor_type="RECONCILIATION",
                        correlation_id=correlation_id,
                    )
                )
                resolved_unknown_refunded += 1
                events_to_publish.append(
                    PaymentFailedAndRefundedEvent(
                        event_type="PaymentFailedAndRefunded",
                        correlation_id=correlation_id,
                        payment_id=u_pay.id,
                        user_id=user.id,
                        recipient_phone=user.phone_number,
                        reference_number=u_pay.reference_number,
                        biller_name=biller.name,
                        total_amount=u_pay.total_amount,
                        reason="NOT_IN_SETTLEMENT_FILE",
                        locale=user.locale,
                    )
                )

        batch.total_rows = len(csv_rows)
        batch.total_settled_amount = quantize_egp(total_settled)
        batch.matched_count = matched_count
        batch.discrepancy_count = len(discrepancies_out)

        write_audit_log(
            db,
            actor_id=actor.id,
            actor_role=actor.role,
            action_type="RECONCILIATION_RUN",
            entity_type="settlement_batch",
            entity_id=batch.id,
            reason=f"Processed settlement file {file_name} for {biller.code}",
            after_state={
                "matched_count": matched_count,
                "discrepancy_count": len(discrepancies_out),
                "resolved_unknown_completed": resolved_unknown_completed,
                "resolved_unknown_refunded": resolved_unknown_refunded,
            },
            correlation_id=correlation_id,
        )
        db.commit()

        for evt in events_to_publish:
            self._bus.publish(evt)

        return {
            "batch_id": str(batch.id),
            "biller_code": biller.code,
            "settlement_date": batch.settlement_date.isoformat(),
            "total_rows": batch.total_rows,
            "total_settled_amount": format_egp(batch.total_settled_amount),
            "matched_count": matched_count,
            "resolved_unknown_completed": resolved_unknown_completed,
            "resolved_unknown_refunded": resolved_unknown_refunded,
            "discrepancy_count": len(discrepancies_out),
            "discrepancies": discrepancies_out,
        }

    def resolve_discrepancy(
        self,
        db: Session,
        *,
        discrepancy_id: uuid.UUID,
        resolution_status: str,
        support_notes: str,
        actor: UserModel,
        correlation_id: str,
    ) -> dict[str, Any]:
        disc = db.get(ReconciliationDiscrepancyModel, discrepancy_id)
        if disc is None:
            raise NotFoundError("DISCREPANCY_NOT_FOUND", "Reconciliation discrepancy not found.")
        norm = resolution_status.upper().strip()
        if norm not in {"OPEN", "UNDER_REVIEW", "RESOLVED"}:
            raise ValidationDomainError(
                "INVALID_STATUS", "Status must be OPEN, UNDER_REVIEW, or RESOLVED."
            )

        before = {"resolution_status": disc.resolution_status, "support_notes": disc.support_notes}
        disc.resolution_status = norm
        disc.support_notes = support_notes.strip()
        disc.resolved_by_user_id = actor.id
        if norm == "RESOLVED":
            disc.resolved_at = datetime.now(UTC)

        write_audit_log(
            db,
            actor_id=actor.id,
            actor_role=actor.role,
            action_type="DISCREPANCY_RESOLVED",
            entity_type="reconciliation_discrepancy",
            entity_id=disc.id,
            reason=support_notes.strip() or f"Marked {norm}",
            before_state=before,
            after_state={"resolution_status": norm, "support_notes": disc.support_notes},
            correlation_id=correlation_id,
        )
        db.commit()
        return self._serialize_disc(disc)

    @staticmethod
    def _serialize_disc(disc: ReconciliationDiscrepancyModel) -> dict[str, Any]:
        return {
            "id": str(disc.id),
            "payment_id": str(disc.payment_id) if disc.payment_id else None,
            "biller_reference": disc.biller_reference,
            "discrepancy_type": disc.discrepancy_type,
            "internal_amount": format_egp(disc.internal_amount),
            "biller_amount": format_egp(disc.biller_amount),
            "resolution_status": disc.resolution_status,
            "support_notes": disc.support_notes,
        }
