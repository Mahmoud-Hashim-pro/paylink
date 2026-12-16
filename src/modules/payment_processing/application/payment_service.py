"""Payment Processing Application Service: Section 2.2 Orchestrator, Idempotency, Callbacks, Disputes & Reports."""

from __future__ import annotations

import csv
import io
import json
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from src.core.config import get_settings
from src.core.decimal_utils import ZERO_EGP, format_egp, quantize_egp
from src.core.exceptions import (
    AuthorizationError,
    BillerDisabledError,
    BillerNotFoundError,
    FraudCheckRejectedError,
    IdempotencyConflictError,
    InsufficientFundsError,
    NotFoundError,
    PayLinkError,
    ValidationDomainError,
)
from src.core.security import compute_sha256_hex
from src.infrastructure.models import (
    AuditLogModel,
    BillerModel,
    BillerServiceModel,
    IdempotencyKeyModel,
    LedgerEntryModel,
    NotificationModel,
    PaymentModel,
    PaymentStateTransitionModel,
    ReconciliationDiscrepancyModel,
    RefundRequestModel,
    UserModel,
    WalletModel,
)
from src.modules.accounts_wallet.application.wallet_service import (
    AccountsWalletService,
    compute_wallet_balances,
    wallet_mutex,
)
from src.modules.accounts_wallet.infrastructure.auth_deps import write_audit_log
from src.modules.biller_catalog.domain.validators import validate_biller_inputs
from src.modules.biller_integration.application.factory import (
    BillerAdapterFactory,
    RequeryUnknownPaymentCommand,
)
from src.modules.biller_integration.domain.dtos import BillerOutcome, BillerPaymentRequest
from src.modules.biller_integration.infrastructure.adapters import (
    NetCoBatchCsvAdapter,
    TopUpNetAsyncAdapter,
)
from src.modules.fees_commissions.application.fee_service import (
    FeeCommissionService,
    load_config_map,
)
from src.modules.fraud_checks.application.fraud_service import FraudEvaluationService
from src.modules.notifications.domain.observer_command import (
    IDomainEventBus,
    PaymentCompletedEvent,
    PaymentFailedAndRefundedEvent,
)
from src.modules.payment_processing.domain.payment import Payment


class PaymentProcessingService:
    def __init__(
        self,
        *,
        wallet_service: AccountsWalletService,
        fee_service: FeeCommissionService,
        fraud_service: FraudEvaluationService,
        adapter_factory: BillerAdapterFactory,
        event_bus: IDomainEventBus,
    ) -> None:
        self._wallet = wallet_service
        self._fees = fee_service
        self._fraud = fraud_service
        self._factory = adapter_factory
        self._bus = event_bus

    def _resolve_biller_and_service(
        self, db: Session, biller_code: str, service_code: str | None = None
    ) -> tuple[BillerModel, BillerServiceModel]:
        biller = db.scalar(
            select(BillerModel)
            .options(joinedload(BillerModel.services))
            .where(BillerModel.code == biller_code.upper().strip())
        )
        if biller is None:
            raise BillerNotFoundError(biller_code)
        if not biller.is_active:
            raise BillerDisabledError(biller.code)

        active_services = [s for s in biller.services if s.is_active]
        if service_code:
            match = next(
                (s for s in active_services if s.service_code == service_code.upper().strip()), None
            )
            if match is None:
                raise NotFoundError(
                    "BILLER_SERVICE_NOT_FOUND", f"Service '{service_code}' not found."
                )
            return biller, match
        if not active_services:
            raise BillerDisabledError(biller.code)
        return biller, active_services[0]

    @staticmethod
    def _record_transition(
        db: Session,
        *,
        payment_id: uuid.UUID,
        from_state: str,
        to_state: str,
        trigger_event: str,
        actor_type: str,
        correlation_id: str,
        latency_ms: int = 0,
        error_code: str | None = None,
    ) -> None:
        db.add(
            PaymentStateTransitionModel(
                id=uuid.uuid4(),
                payment_id=payment_id,
                from_state=from_state,
                to_state=to_state,
                trigger_event=trigger_event,
                actor_type=actor_type,
                latency_ms=latency_ms,
                error_code=error_code,
                correlation_id=correlation_id,
            )
        )

    @staticmethod
    def _rehydrate_domain_payment(row: PaymentModel) -> Payment:
        return Payment.rehydrate(
            status=row.status,
            id=row.id,
            reference_number=row.reference_number,
            idempotency_key=row.idempotency_key,
            customer_id=row.customer_id,
            agent_id=row.agent_id,
            biller_service_id=row.biller_service_id,
            bill_amount=row.bill_amount,
            service_fee=row.service_fee,
            total_amount=row.total_amount,
            agent_commission=row.agent_commission,
            biller_reference=row.biller_reference,
            failure_reason=row.failure_reason,
            retry_count=row.retry_count,
            correlation_id=row.correlation_id,
        )

    def inquire_bill(
        self,
        db: Session,
        *,
        biller_code: str,
        customer_inputs: dict[str, Any],
        service_code: str | None = None,
        quote_amount: Decimal | None = None,
        correlation_id: str = "",
    ) -> dict[str, Any]:
        biller, service = self._resolve_biller_and_service(db, biller_code, service_code)
        validated_inputs = validate_biller_inputs(
            required_input_fields=service.required_input_fields,
            provided_inputs=customer_inputs,
        )

        # For quote preview on internet/mobile when explicit quote_amount provided, still enforce ISP for NetCo unless quote_only
        cfg = load_config_map(db)
        timeout_sec = Decimal(cfg.get("live_biller_timeout_sec", "10.00"))

        if quote_amount is not None and biller.protocol_type == "BATCH_CSV":
            # Allow explicit fee preview for batch biller only if requested explicitly with quote_amount (PT-23/24)
            amount_due = quantize_egp(quote_amount)
            inquiry_ref = f"QUOTE-{biller.code}-{uuid.uuid4().hex[:6].upper()}"
            customer_name = "Internet Subscriber"
        else:
            adapter = self._factory.get_inquiry_adapter(
                biller_code=biller.code,
                api_version=biller.active_api_version,
                endpoint_url=biller.endpoint_url,
                timeout_sec=timeout_sec,
            )
            inq = adapter.inquire_bill(validated_inputs, correlation_id=correlation_id)
            amount_due = quantize_egp(quote_amount) if quote_amount is not None else inq.amount_due
            inquiry_ref = inq.inquiry_reference
            customer_name = inq.customer_name

        fee = self._fees.calculate_fee(
            db, biller_code=biller.code, category=biller.category, bill_amount=amount_due
        )
        total = quantize_egp(amount_due + fee)
        return {
            "biller_code": biller.code,
            "biller_name": biller.name,
            "service_code": service.service_code,
            "category": biller.category,
            "customer_name": customer_name,
            "inquiry_reference": inquiry_ref,
            "bill_amount": format_egp(amount_due),
            "service_fee": format_egp(fee),
            "total_amount": format_egp(total),
            "currency": "EGP",
        }

    @staticmethod
    def _resolve_payer_and_wallet(
        db: Session,
        actor: UserModel,
        customer_id_override: uuid.UUID | None,
    ) -> tuple[UserModel, WalletModel, uuid.UUID | None]:
        if actor.role == "AGENT":
            agent_id: uuid.UUID | None = actor.id
            payer_user = (
                db.get(UserModel, customer_id_override)
                if customer_id_override is not None
                else actor
            )
            if payer_user is None:
                raise NotFoundError("CUSTOMER_NOT_FOUND", "Target customer not found.")
        else:
            agent_id = None
            payer_user = actor

        payer_wallet = db.scalar(select(WalletModel).where(WalletModel.user_id == payer_user.id))
        if payer_wallet is None:
            raise NotFoundError("WALLET_NOT_FOUND", "Customer wallet not found.")
        return payer_user, payer_wallet, agent_id

    def _reject_payment_in_tx(
        self,
        db: Session,
        *,
        payment_row: PaymentModel,
        domain_pay: Payment,
        idem_row: IdempotencyKeyModel | None,
        code: str,
        reason: str,
        trigger_event: str,
        http_status: int,
        correlation_id: str,
    ) -> None:
        domain_pay.reject(code)
        payment_row.status = domain_pay.status.value
        payment_row.failure_reason = reason
        self._record_transition(
            db,
            payment_id=payment_row.id,
            from_state="Initiated",
            to_state="Rejected",
            trigger_event=trigger_event,
            actor_type="SYSTEM",
            correlation_id=correlation_id,
            error_code=code,
        )
        self._finalize_idempotency(
            db,
            idem_row,
            http_status=http_status,
            payload={"error": {"code": code, "message": reason}},
        )
        db.commit()

    def _apply_biller_outcome_in_tx(
        self,
        db: Session,
        *,
        payment_row: PaymentModel,
        domain_pay: Payment,
        biller: BillerModel,
        payer_user: UserModel,
        actor: UserModel,
        agent_id: uuid.UUID | None,
        service_fee: Decimal,
        total_amount: Decimal,
        agent_commission: Decimal,
        biller_resp: Any,
        call_latency_ms: int,
        correlation_id: str,
    ) -> tuple[int, Any | None]:
        payment_id = payment_row.id
        pay_ref = payment_row.reference_number

        if biller_resp.outcome == BillerOutcome.CONFIRMED:
            domain_pay.confirm_completed(biller_resp.biller_reference or f"REF-{pay_ref}")
            payment_row.status = domain_pay.status.value
            payment_row.biller_reference = domain_pay.biller_reference
            self._wallet.capture_hold_and_settle_in_tx(
                db,
                payment_id=payment_id,
                reference_id=pay_ref,
                service_fee=service_fee,
                agent_id=agent_id,
                agent_commission=agent_commission,
                actor_id=actor.id,
                actor_role=actor.role,
                correlation_id=correlation_id,
            )
            self._record_transition(
                db,
                payment_id=payment_id,
                from_state="SentToBiller",
                to_state="Completed",
                trigger_event="BILLER_CONFIRMED",
                actor_type="SYSTEM",
                latency_ms=call_latency_ms,
                correlation_id=correlation_id,
            )
            return 200, PaymentCompletedEvent(
                event_type="PaymentCompleted",
                correlation_id=correlation_id,
                payment_id=payment_id,
                user_id=payer_user.id,
                recipient_phone=payer_user.phone_number,
                reference_number=pay_ref,
                biller_name=biller.name,
                bill_amount=payment_row.bill_amount,
                service_fee=service_fee,
                total_amount=total_amount,
                biller_reference=payment_row.biller_reference or "",
                locale=payer_user.locale,
            )

        if biller_resp.outcome == BillerOutcome.REFUSED:
            reason = biller_resp.message or biller_resp.error_code or "BILLER_REFUSED"
            domain_pay.mark_failed(reason)
            payment_row.status = domain_pay.status.value
            payment_row.failure_reason = reason
            self._record_transition(
                db,
                payment_id=payment_id,
                from_state="SentToBiller",
                to_state="Failed",
                trigger_event="BILLER_REFUSED",
                actor_type="SYSTEM",
                latency_ms=call_latency_ms,
                error_code=biller_resp.error_code,
                correlation_id=correlation_id,
            )
            self._wallet.release_hold_in_tx(
                db,
                payment_id=payment_id,
                reference_id=pay_ref,
                reason=f"Biller refused: {reason}",
                actor_id=actor.id,
                actor_role="SYSTEM",
                correlation_id=correlation_id,
            )
            domain_pay.mark_refunded()
            payment_row.status = domain_pay.status.value
            self._record_transition(
                db,
                payment_id=payment_id,
                from_state="Failed",
                to_state="Refunded",
                trigger_event="HOLD_RELEASED",
                actor_type="SYSTEM",
                correlation_id=correlation_id,
            )
            return 422, PaymentFailedAndRefundedEvent(
                event_type="PaymentFailedAndRefunded",
                correlation_id=correlation_id,
                payment_id=payment_id,
                user_id=payer_user.id,
                recipient_phone=payer_user.phone_number,
                reference_number=pay_ref,
                biller_name=biller.name,
                total_amount=total_amount,
                reason=reason,
                locale=payer_user.locale,
            )

        if biller_resp.outcome == BillerOutcome.TIMEOUT_UNKNOWN:
            # CRITICAL RULE (Section 2.5): NEVER auto-refund while Unknown! Funds stay HELD.
            domain_pay.mark_timeout_unknown()
            payment_row.status = domain_pay.status.value
            payment_row.failure_reason = biller_resp.message or "Payment is being processed"
            self._record_transition(
                db,
                payment_id=payment_id,
                from_state="SentToBiller",
                to_state="Unknown",
                trigger_event="BILLER_TIMEOUT",
                actor_type="SYSTEM",
                latency_ms=call_latency_ms,
                error_code=biller_resp.error_code or "BILLER_TIMEOUT",
                correlation_id=correlation_id,
            )
            write_audit_log(
                db,
                actor_id=actor.id,
                actor_role="SYSTEM",
                action_type="PAYMENT_TIMEOUT_UNKNOWN",
                entity_type="payment",
                entity_id=payment_id,
                reason="Biller exceeded timeout; funds kept held pending retries/reconciliation",
                after_state={"status": "Unknown", "held_amount": format_egp(total_amount)},
                correlation_id=correlation_id,
            )
            return 202, None

        # ACCEPTED_ASYNC (TopUpNet) or PENDING_BATCH (NetCo): keep SentToBiller & funds HELD
        payment_row.biller_reference = biller_resp.biller_reference
        return 202, None

    def pay_bill(
        self,
        db: Session,
        *,
        actor: UserModel,
        idempotency_key: str | None,
        biller_code: str,
        bill_amount: Decimal,
        customer_inputs: dict[str, Any],
        service_code: str | None = None,
        customer_id_override: uuid.UUID | None = None,
        correlation_id: str,
    ) -> tuple[dict[str, Any], int]:
        if not idempotency_key or not idempotency_key.strip():
            raise PayLinkError(
                "MISSING_IDEMPOTENCY_KEY", "Idempotency-Key header is required.", 400
            )
        idem_key = idempotency_key.strip()
        bill_dec = quantize_egp(bill_amount)

        payer_user, payer_wallet, agent_id = self._resolve_payer_and_wallet(
            db, actor, customer_id_override
        )

        biller, service = self._resolve_biller_and_service(db, biller_code, service_code)
        validated_inputs = validate_biller_inputs(
            required_input_fields=service.required_input_fields,
            provided_inputs=customer_inputs,
        )

        # Canonical payload SHA-256 (deliberately excludes any client-tampered fee fields)
        canonical_req = {
            "biller_code": biller.code,
            "service_code": service.service_code,
            "bill_amount": format_egp(bill_dec),
            "customer_inputs": validated_inputs,
            "customer_id": str(payer_user.id),
        }
        req_sha = compute_sha256_hex(json.dumps(canonical_req, sort_keys=True).encode("utf-8"))

        # Step 1: Idempotency check / atomic reservation (Hard Case #1, AT-26, IT-02, ST-33, ST-34)
        idem_row, cached_resp = self._acquire_idempotency_slot(
            db, user_id=actor.id, idem_key=idem_key, req_sha=req_sha
        )
        if cached_resp is not None:
            return cached_resp

        # Step 2: Authoritative server-side fee calculation (AT-27, ST-27)
        service_fee = self._fees.calculate_fee(
            db, biller_code=biller.code, category=biller.category, bill_amount=bill_dec
        )
        total_amount = quantize_egp(bill_dec + service_fee)
        agent_commission = (
            self._fees.calculate_commission(db, actual_service_fee=service_fee)
            if agent_id is not None
            else ZERO_EGP
        )

        pay_ref = f"PAY-{datetime.now(UTC).strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"
        t0 = time.perf_counter()

        # Step 3: TX 1 — Atomic Fraud Check + Pessimistic Wallet Lock + Hold + SentToBiller
        payment_id = uuid.uuid4()
        cfg = load_config_map(db)
        timeout_sec = Decimal(cfg.get("live_biller_timeout_sec", "10.00"))

        with wallet_mutex(db, payer_wallet.id):
            db.refresh(payer_user)
            fraud_res = self._fraud.evaluate(
                db, user=payer_user, bill_amount=bill_dec, correlation_id=correlation_id
            )

            payment_row = PaymentModel(
                id=payment_id,
                reference_number=pay_ref,
                idempotency_key=idem_key,
                customer_id=payer_user.id,
                agent_id=agent_id,
                biller_service_id=service.id,
                customer_biller_inputs=validated_inputs,
                bill_amount=bill_dec,
                service_fee=service_fee,
                total_amount=total_amount,
                agent_commission=agent_commission,
                status="Initiated",
                correlation_id=correlation_id,
            )
            db.add(payment_row)
            db.flush()

            domain_pay = self._rehydrate_domain_payment(payment_row)
            self._record_transition(
                db,
                payment_id=payment_id,
                from_state="START",
                to_state="Initiated",
                trigger_event="PAYMENT_SUBMITTED",
                actor_type=actor.role,
                correlation_id=correlation_id,
            )

            if not fraud_res.passed:
                self._reject_payment_in_tx(
                    db,
                    payment_row=payment_row,
                    domain_pay=domain_pay,
                    idem_row=idem_row,
                    code=fraud_res.code,
                    reason=fraud_res.reason,
                    trigger_event="FRAUD_CHECK_REJECTED",
                    http_status=fraud_res.http_status,
                    correlation_id=correlation_id,
                )
                raise FraudCheckRejectedError(
                    fraud_res.code, fraud_res.reason, http_status=fraud_res.http_status
                )

            try:
                self._wallet.place_hold_in_tx(
                    db,
                    wallet_id=payer_wallet.id,
                    payment_id=payment_id,
                    total_amount=total_amount,
                    reference_id=pay_ref,
                    actor_id=actor.id,
                    actor_role=actor.role,
                    correlation_id=correlation_id,
                )
            except InsufficientFundsError as exc:
                self._reject_payment_in_tx(
                    db,
                    payment_row=payment_row,
                    domain_pay=domain_pay,
                    idem_row=idem_row,
                    code="INSUFFICIENT_FUNDS",
                    reason=exc.message,
                    trigger_event="INSUFFICIENT_FUNDS",
                    http_status=422,
                    correlation_id=correlation_id,
                )
                raise

            domain_pay.hold_funds()
            payment_row.status = domain_pay.status.value
            self._record_transition(
                db,
                payment_id=payment_id,
                from_state="Initiated",
                to_state="FundsHeld",
                trigger_event="HOLD_PLACED",
                actor_type="SYSTEM",
                correlation_id=correlation_id,
            )

            domain_pay.mark_sent_to_biller()
            payment_row.status = domain_pay.status.value
            self._record_transition(
                db,
                payment_id=payment_id,
                from_state="FundsHeld",
                to_state="SentToBiller",
                trigger_event="DISPATCH_TO_BILLER",
                actor_type="SYSTEM",
                correlation_id=correlation_id,
            )
            db.commit()

        # Step 4: Call External Biller Adapter (OUTSIDE DB lock — Hard Case #2 & NFR-3 safe!)
        adapter = self._factory.get_payment_adapter(
            biller_code=biller.code,
            api_version=biller.active_api_version,
            endpoint_url=biller.endpoint_url,
            timeout_sec=timeout_sec,
        )
        t_call = time.perf_counter()
        biller_resp = adapter.pay_bill(
            BillerPaymentRequest(
                payment_reference=pay_ref,
                biller_code=biller.code,
                service_code=service.service_code,
                bill_amount=bill_dec,
                customer_inputs=validated_inputs,
                correlation_id=correlation_id,
            )
        )
        call_latency_ms = int((time.perf_counter() - t_call) * 1000)

        # Step 5: TX 2 — Finalize Outcome Under Wallet Mutex
        event_to_publish = None
        http_status = 200

        with wallet_mutex(db, payer_wallet.id):
            payment_row = db.get(PaymentModel, payment_id)
            assert payment_row is not None
            domain_pay = self._rehydrate_domain_payment(payment_row)

            http_status, event_to_publish = self._apply_biller_outcome_in_tx(
                db,
                payment_row=payment_row,
                domain_pay=domain_pay,
                biller=biller,
                payer_user=payer_user,
                actor=actor,
                agent_id=agent_id,
                service_fee=service_fee,
                total_amount=total_amount,
                agent_commission=agent_commission,
                biller_resp=biller_resp,
                call_latency_ms=call_latency_ms,
                correlation_id=correlation_id,
            )

            db.flush()
            avail_after, held_after = compute_wallet_balances(db, payer_wallet.id)
            receipt_payload: dict[str, Any] = {
                "payment_id": str(payment_row.id),
                "reference_number": payment_row.reference_number,
                "status": payment_row.status,
                "biller_code": biller.code,
                "biller_reference": payment_row.biller_reference,
                "bill_amount": format_egp(payment_row.bill_amount),
                "service_fee": format_egp(payment_row.service_fee),
                "total_amount": format_egp(payment_row.total_amount),
                "agent_commission": format_egp(payment_row.agent_commission),
                "failure_reason": payment_row.failure_reason,
                "message": (
                    "Payment is being processed; funds are safely held pending biller confirmation."
                    if payment_row.status in {"Unknown", "SentToBiller"}
                    else (payment_row.failure_reason or "Payment completed successfully.")
                ),
                "wallet_available_balance": format_egp(avail_after),
                "wallet_held_balance": format_egp(held_after),
                "correlation_id": correlation_id,
                "elapsed_ms": int((time.perf_counter() - t0) * 1000),
            }
            self._finalize_idempotency(
                db, idem_row, http_status=http_status, payload=receipt_payload
            )
            db.commit()

        # Step 6: Publish Domain Event OUTSIDE DB transaction (Hard Case #5 isolation!)
        if event_to_publish is not None:
            self._bus.publish(event_to_publish)

        return receipt_payload, http_status

    def _acquire_idempotency_slot(
        self,
        db: Session,
        *,
        user_id: uuid.UUID,
        idem_key: str,
        req_sha: str,
    ) -> tuple[IdempotencyKeyModel | None, tuple[dict[str, Any], int] | None]:
        for attempt in range(40):
            existing = db.scalar(
                select(IdempotencyKeyModel).where(
                    IdempotencyKeyModel.user_id == user_id,
                    IdempotencyKeyModel.idempotency_key == idem_key,
                )
            )
            if existing is not None:
                if existing.request_sha256 != req_sha:
                    raise IdempotencyConflictError()
                if (
                    existing.processing_status == "COMPLETED"
                    and existing.response_payload is not None
                ):
                    return None, (existing.response_payload, existing.http_status_code or 200)
                # Another thread is currently processing the exact same key; brief safe wait then 409
                if attempt < 10:
                    db.expire_all()
                    time.sleep(0.05)
                    continue
                raise IdempotencyConflictError(
                    "IDEMPOTENCY_IN_PROGRESS",
                    "A request with this Idempotency-Key is currently being processed.",
                )

            slot = IdempotencyKeyModel(
                id=uuid.uuid4(),
                user_id=user_id,
                idempotency_key=idem_key,
                endpoint_path="/api/v1/payments",
                request_sha256=req_sha,
                processing_status="IN_PROGRESS",
                expires_at=datetime.now(UTC) + timedelta(hours=24),
            )
            db.add(slot)
            try:
                db.commit()
                return slot, None
            except IntegrityError:
                db.rollback()
                time.sleep(0.05)
        raise IdempotencyConflictError(
            "IDEMPOTENCY_IN_PROGRESS", "Concurrent duplicate in progress."
        )

    @staticmethod
    def _finalize_idempotency(
        db: Session,
        idem_row: IdempotencyKeyModel | None,
        *,
        http_status: int,
        payload: dict[str, Any],
    ) -> None:
        if idem_row is None:
            return
        managed = db.get(IdempotencyKeyModel, idem_row.id)
        if managed is not None:
            managed.processing_status = "COMPLETED"
            managed.http_status_code = http_status
            managed.response_payload = payload

    def handle_topupnet_callback(
        self,
        db: Session,
        *,
        raw_body: bytes,
        signature: str | None,
        timestamp_header: str | None,
        payload: dict[str, Any],
        correlation_id: str,
    ) -> dict[str, Any]:
        """FR-14 / Hard Case #6 / IT-14..IT-16 / IT-21: Verified async webhook ingestion."""
        settings = get_settings()
        adapter = TopUpNetAsyncAdapter(
            base_url=f"{settings.mock_billers_url}/topupnet",
            webhook_secret=settings.topupnet_webhook_secret,
            replay_window_sec=settings.webhook_replay_window_sec,
        )
        cb = adapter.verify_and_parse_callback(
            raw_body=raw_body,
            signature=signature,
            timestamp_header=timestamp_header,
            payload={k: str(v) for k, v in payload.items()},
        )

        payment_row = db.scalar(
            select(PaymentModel).where(PaymentModel.reference_number == cb.payment_reference)
        )
        if payment_row is None:
            raise NotFoundError("PAYMENT_NOT_FOUND", f"Payment '{cb.payment_reference}' not found.")

        payer_wallet = db.scalar(
            select(WalletModel).where(WalletModel.user_id == payment_row.customer_id)
        )
        payer_user = db.get(UserModel, payment_row.customer_id)
        service = db.get(BillerServiceModel, payment_row.biller_service_id)
        biller = db.get(BillerModel, service.biller_id) if service else None
        assert payer_wallet is not None and payer_user is not None

        event_to_publish = None
        with wallet_mutex(db, payer_wallet.id):
            db.refresh(payment_row)

            # Hard Case #6: Duplicate success callback when already Completed
            if payment_row.status == "Completed" and cb.status == "success":
                write_audit_log(
                    db,
                    actor_id=None,
                    actor_role="BILLER_CALLBACK",
                    action_type="DUPLICATE_CALLBACK_IGNORED",
                    entity_type="payment",
                    entity_id=payment_row.id,
                    reason="Ignored duplicate TopUpNet success webhook on Completed payment",
                    after_state={"biller_reference": cb.biller_reference},
                    correlation_id=correlation_id,
                )
                db.commit()
                return {
                    "status": "IGNORED_DUPLICATE",
                    "payment_reference": payment_row.reference_number,
                    "payment_status": payment_row.status,
                }

            # Ambiguity Decision #6 / IT-21: Late success callback after Refunded (final state)
            if payment_row.status == "Refunded" and cb.status == "success":
                disc = ReconciliationDiscrepancyModel(
                    id=uuid.uuid4(),
                    batch_id=None,
                    payment_id=payment_row.id,
                    biller_reference=cb.biller_reference or payment_row.reference_number,
                    discrepancy_type="LATE_CALLBACK_ON_FINAL",
                    internal_amount=payment_row.bill_amount,
                    biller_amount=payment_row.bill_amount,
                    resolution_status="OPEN",
                    support_notes="TopUpNet sent late success callback after payment was already Refunded.",
                )
                db.add(disc)
                write_audit_log(
                    db,
                    actor_id=None,
                    actor_role="BILLER_CALLBACK",
                    action_type="LATE_CALLBACK_ON_FINAL",
                    entity_type="payment",
                    entity_id=payment_row.id,
                    reason="Rejected late TopUpNet callback on final Refunded payment; discrepancy flagged",
                    after_state={"discrepancy_id": str(disc.id)},
                    correlation_id=correlation_id,
                )
                db.commit()
                return {
                    "status": "FLAGGED_LATE_CALLBACK",
                    "payment_reference": payment_row.reference_number,
                    "payment_status": payment_row.status,
                    "discrepancy_id": str(disc.id),
                }

            domain_pay = self._rehydrate_domain_payment(payment_row)
            prev_status = payment_row.status

            if cb.status == "success":
                domain_pay.confirm_completed(
                    cb.biller_reference or f"TOP-{payment_row.reference_number}"
                )
                payment_row.status = domain_pay.status.value
                payment_row.biller_reference = domain_pay.biller_reference
                self._wallet.capture_hold_and_settle_in_tx(
                    db,
                    payment_id=payment_row.id,
                    reference_id=payment_row.reference_number,
                    service_fee=payment_row.service_fee,
                    agent_id=payment_row.agent_id,
                    agent_commission=payment_row.agent_commission,
                    actor_id=None,
                    actor_role="BILLER_CALLBACK",
                    correlation_id=correlation_id,
                )
                self._record_transition(
                    db,
                    payment_id=payment_row.id,
                    from_state=prev_status,
                    to_state="Completed",
                    trigger_event="TOPUPNET_CALLBACK_SUCCESS",
                    actor_type="BILLER_CALLBACK",
                    correlation_id=correlation_id,
                )
                event_to_publish = PaymentCompletedEvent(
                    event_type="PaymentCompleted",
                    correlation_id=correlation_id,
                    payment_id=payment_row.id,
                    user_id=payer_user.id,
                    recipient_phone=payer_user.phone_number,
                    reference_number=payment_row.reference_number,
                    biller_name=biller.name if biller else "TopUpNet",
                    bill_amount=payment_row.bill_amount,
                    service_fee=payment_row.service_fee,
                    total_amount=payment_row.total_amount,
                    biller_reference=payment_row.biller_reference or "",
                    locale=payer_user.locale,
                )
            else:
                reason = cb.reason or "TOPUPNET_CALLBACK_FAILED"
                domain_pay.mark_failed(reason)
                payment_row.status = domain_pay.status.value
                payment_row.failure_reason = reason
                self._record_transition(
                    db,
                    payment_id=payment_row.id,
                    from_state=prev_status,
                    to_state="Failed",
                    trigger_event="TOPUPNET_CALLBACK_FAILED",
                    actor_type="BILLER_CALLBACK",
                    error_code="TOPUP_FAILED",
                    correlation_id=correlation_id,
                )
                self._wallet.release_hold_in_tx(
                    db,
                    payment_id=payment_row.id,
                    reference_id=payment_row.reference_number,
                    reason=f"TopUpNet callback failed: {reason}",
                    actor_id=None,
                    actor_role="BILLER_CALLBACK",
                    correlation_id=correlation_id,
                )
                domain_pay.mark_refunded()
                payment_row.status = domain_pay.status.value
                self._record_transition(
                    db,
                    payment_id=payment_row.id,
                    from_state="Failed",
                    to_state="Refunded",
                    trigger_event="HOLD_RELEASED",
                    actor_type="BILLER_CALLBACK",
                    correlation_id=correlation_id,
                )
                event_to_publish = PaymentFailedAndRefundedEvent(
                    event_type="PaymentFailedAndRefunded",
                    correlation_id=correlation_id,
                    payment_id=payment_row.id,
                    user_id=payer_user.id,
                    recipient_phone=payer_user.phone_number,
                    reference_number=payment_row.reference_number,
                    biller_name=biller.name if biller else "TopUpNet",
                    total_amount=payment_row.total_amount,
                    reason=reason,
                    locale=payer_user.locale,
                )

            db.commit()

        if event_to_publish is not None:
            self._bus.publish(event_to_publish)

        return {
            "status": "PROCESSED",
            "payment_reference": payment_row.reference_number,
            "payment_status": payment_row.status,
        }

    def requery_unknown_payment(
        self, db: Session, *, reference_number: str, correlation_id: str
    ) -> dict[str, Any]:
        """FR-13 / IT-04..IT-06: Execute one RequeryUnknownPaymentCommand retry (max 3: 1m, 5m, 15m)."""
        payment_row = db.scalar(
            select(PaymentModel).where(PaymentModel.reference_number == reference_number)
        )
        if payment_row is None:
            raise NotFoundError("PAYMENT_NOT_FOUND", "Payment not found.")
        if payment_row.status != "Unknown":
            return {
                "reference_number": reference_number,
                "status": payment_row.status,
                "retry_count": payment_row.retry_count,
            }

        service = db.get(BillerServiceModel, payment_row.biller_service_id)
        biller = db.get(BillerModel, service.biller_id) if service else None
        payer_wallet = db.scalar(
            select(WalletModel).where(WalletModel.user_id == payment_row.customer_id)
        )
        payer_user = db.get(UserModel, payment_row.customer_id)
        assert biller is not None and payer_wallet is not None and payer_user is not None

        adapter = self._factory.get_payment_adapter(
            biller_code=biller.code,
            api_version=biller.active_api_version,
            endpoint_url=biller.endpoint_url,
        )
        cmd = RequeryUnknownPaymentCommand(
            payment_reference=payment_row.reference_number,
            adapter=adapter,
            current_retry_count=payment_row.retry_count,
        )
        if not cmd.can_retry():
            return {
                "reference_number": reference_number,
                "status": "Unknown",
                "retry_count": payment_row.retry_count,
                "message": "3 retries exhausted; awaiting nightly reconciliation.",
            }

        resp = cmd.execute_once()
        event_to_publish = None
        with wallet_mutex(db, payer_wallet.id):
            db.refresh(payment_row)
            payment_row.retry_count = cmd.current_retry_count
            domain_pay = self._rehydrate_domain_payment(payment_row)

            if resp.outcome == BillerOutcome.CONFIRMED:
                domain_pay.confirm_completed(
                    resp.biller_reference or f"RETRY-{payment_row.reference_number}"
                )
                payment_row.status = domain_pay.status.value
                payment_row.biller_reference = domain_pay.biller_reference
                self._wallet.capture_hold_and_settle_in_tx(
                    db,
                    payment_id=payment_row.id,
                    reference_id=payment_row.reference_number,
                    service_fee=payment_row.service_fee,
                    agent_id=payment_row.agent_id,
                    agent_commission=payment_row.agent_commission,
                    actor_id=None,
                    actor_role="SYSTEM",
                    correlation_id=correlation_id,
                )
                self._record_transition(
                    db,
                    payment_id=payment_row.id,
                    from_state="Unknown",
                    to_state="Completed",
                    trigger_event=f"REQUERY_CONFIRMED_ATTEMPT_{cmd.current_retry_count}",
                    actor_type="SYSTEM",
                    correlation_id=correlation_id,
                )
                event_to_publish = PaymentCompletedEvent(
                    event_type="PaymentCompleted",
                    correlation_id=correlation_id,
                    payment_id=payment_row.id,
                    user_id=payer_user.id,
                    recipient_phone=payer_user.phone_number,
                    reference_number=payment_row.reference_number,
                    biller_name=biller.name,
                    bill_amount=payment_row.bill_amount,
                    service_fee=payment_row.service_fee,
                    total_amount=payment_row.total_amount,
                    biller_reference=payment_row.biller_reference or "",
                    locale=payer_user.locale,
                )
            elif resp.outcome == BillerOutcome.REFUSED:
                reason = resp.message or resp.error_code or "REQUERY_REFUSED"
                domain_pay.mark_failed(reason)
                payment_row.status = domain_pay.status.value
                payment_row.failure_reason = reason
                self._record_transition(
                    db,
                    payment_id=payment_row.id,
                    from_state="Unknown",
                    to_state="Failed",
                    trigger_event=f"REQUERY_REFUSED_ATTEMPT_{cmd.current_retry_count}",
                    actor_type="SYSTEM",
                    error_code=resp.error_code,
                    correlation_id=correlation_id,
                )
                self._wallet.release_hold_in_tx(
                    db,
                    payment_id=payment_row.id,
                    reference_id=payment_row.reference_number,
                    reason=f"Biller confirmed refusal on retry #{cmd.current_retry_count}",
                    actor_id=None,
                    actor_role="SYSTEM",
                    correlation_id=correlation_id,
                )
                domain_pay.mark_refunded()
                payment_row.status = domain_pay.status.value
                self._record_transition(
                    db,
                    payment_id=payment_row.id,
                    from_state="Failed",
                    to_state="Refunded",
                    trigger_event="HOLD_RELEASED",
                    actor_type="SYSTEM",
                    correlation_id=correlation_id,
                )
                event_to_publish = PaymentFailedAndRefundedEvent(
                    event_type="PaymentFailedAndRefunded",
                    correlation_id=correlation_id,
                    payment_id=payment_row.id,
                    user_id=payer_user.id,
                    recipient_phone=payer_user.phone_number,
                    reference_number=payment_row.reference_number,
                    biller_name=biller.name,
                    total_amount=payment_row.total_amount,
                    reason=reason,
                    locale=payer_user.locale,
                )
            db.commit()

        if event_to_publish is not None:
            self._bus.publish(event_to_publish)

        return {
            "reference_number": payment_row.reference_number,
            "status": payment_row.status,
            "retry_count": payment_row.retry_count,
            "biller_reference": payment_row.biller_reference,
        }

    def get_payment_receipt(
        self, db: Session, *, reference_number: str, actor: UserModel
    ) -> dict[str, Any]:
        row = db.scalar(
            select(PaymentModel).where(PaymentModel.reference_number == reference_number)
        )
        if row is None:
            raise NotFoundError("PAYMENT_NOT_FOUND", "Payment not found.")
        if (
            actor.role not in {"SUPPORT", "ADMIN"}
            and row.customer_id != actor.id
            and row.agent_id != actor.id
        ):
            raise AuthorizationError("FORBIDDEN", "You may only view your own payment receipts.")
        return {
            "payment_id": str(row.id),
            "reference_number": row.reference_number,
            "status": row.status,
            "bill_amount": format_egp(row.bill_amount),
            "service_fee": format_egp(row.service_fee),
            "total_amount": format_egp(row.total_amount),
            "agent_commission": format_egp(row.agent_commission),
            "biller_reference": row.biller_reference,
            "failure_reason": row.failure_reason,
            "retry_count": row.retry_count,
            "correlation_id": row.correlation_id,
            "created_at": row.created_at.isoformat(),
        }

    def get_support_payment_forensics(
        self, db: Session, *, reference_number: str
    ) -> dict[str, Any]:
        """FR-20 / AT-38: Full forensic history for Support (transitions, ledger, notifications)."""
        row = db.scalar(
            select(PaymentModel).where(PaymentModel.reference_number == reference_number)
        )
        if row is None:
            raise NotFoundError("PAYMENT_NOT_FOUND", "Payment not found.")
        transitions = list(
            db.scalars(
                select(PaymentStateTransitionModel)
                .where(PaymentStateTransitionModel.payment_id == row.id)
                .order_by(PaymentStateTransitionModel.transitioned_at)
            )
        )
        ledger = list(
            db.scalars(
                select(LedgerEntryModel)
                .where(LedgerEntryModel.reference_id == row.reference_number)
                .order_by(LedgerEntryModel.created_at)
            )
        )
        notifs = list(
            db.scalars(
                select(NotificationModel)
                .where(NotificationModel.payment_id == row.id)
                .order_by(NotificationModel.created_at)
            )
        )
        return {
            "payment": {
                "id": str(row.id),
                "reference_number": row.reference_number,
                "status": row.status,
                "bill_amount": format_egp(row.bill_amount),
                "service_fee": format_egp(row.service_fee),
                "total_amount": format_egp(row.total_amount),
                "biller_reference": row.biller_reference,
                "failure_reason": row.failure_reason,
                "retry_count": row.retry_count,
                "correlation_id": row.correlation_id,
            },
            "state_transitions": [
                {
                    "from_state": t.from_state,
                    "to_state": t.to_state,
                    "trigger_event": t.trigger_event,
                    "actor_type": t.actor_type,
                    "latency_ms": t.latency_ms,
                    "error_code": t.error_code,
                    "correlation_id": t.correlation_id,
                    "transitioned_at": t.transitioned_at.isoformat(),
                }
                for t in transitions
            ],
            "ledger_entries": [
                {
                    "id": str(e.id),
                    "bucket": e.ledger_bucket,
                    "entry_type": e.entry_type,
                    "amount": format_egp(e.amount),
                    "correlation_id": e.correlation_id,
                }
                for e in ledger
            ],
            "notifications": [
                {
                    "id": str(n.id),
                    "channel": n.channel,
                    "delivery_status": n.delivery_status,
                    "attempt_count": n.attempt_count,
                    "rendered_message": n.rendered_message,
                    "last_error": n.last_error,
                }
                for n in notifs
            ],
        }

    def create_refund_request(
        self,
        db: Session,
        *,
        payment_id: uuid.UUID,
        actor: UserModel,
        reason: str,
        correlation_id: str,
    ) -> dict[str, Any]:
        """FR-27: Post-completion dispute refund request (Payment.status stays Completed!)."""
        payment = db.get(PaymentModel, payment_id)
        if payment is None:
            raise NotFoundError("PAYMENT_NOT_FOUND", "Payment not found.")
        if payment.customer_id != actor.id and actor.role != "ADMIN":
            raise AuthorizationError(
                "FORBIDDEN", "Cannot open refund request for another customer's payment."
            )
        if payment.status != "Completed":
            raise ValidationDomainError(
                "ONLY_COMPLETED_REFUNDABLE",
                "Post-completion refund requests are only permitted for Completed payments.",
            )
        if not reason.strip():
            raise ValidationDomainError("REASON_REQUIRED", "Refund reason is required.")

        req = RefundRequestModel(
            id=uuid.uuid4(),
            payment_id=payment.id,
            requested_by_user_id=actor.id,
            status="PENDING",
            reason=reason.strip(),
        )
        db.add(req)
        write_audit_log(
            db,
            actor_id=actor.id,
            actor_role=actor.role,
            action_type="REFUND_REQUEST_CREATED",
            entity_type="refund_request",
            entity_id=req.id,
            reason=req.reason,
            after_state={"payment_id": str(payment.id), "status": "PENDING"},
            correlation_id=correlation_id,
        )
        db.commit()
        return {
            "refund_request_id": str(req.id),
            "payment_id": str(payment.id),
            "payment_status": payment.status,
            "status": req.status,
            "reason": req.reason,
        }

    def approve_refund_request(
        self,
        db: Session,
        *,
        request_id: uuid.UUID,
        actor: UserModel,
        notes: str,
        correlation_id: str,
    ) -> dict[str, Any]:
        """FR-27 / Ambiguity #8: Compensating DISPUTE_REFUND ledger credit while Payment stays Completed."""
        req = db.get(RefundRequestModel, request_id)
        if req is None:
            raise NotFoundError("REFUND_REQUEST_NOT_FOUND", "Refund request not found.")
        if req.status != "PENDING":
            raise ValidationDomainError(
                "ALREADY_REVIEWED", f"Refund request is already {req.status}."
            )

        payment = db.get(PaymentModel, req.payment_id)
        assert payment is not None
        wallet = db.scalar(select(WalletModel).where(WalletModel.user_id == payment.customer_id))
        assert wallet is not None

        with wallet_mutex(db, wallet.id):
            req.status = "APPROVED"
            req.reviewed_by_support_id = actor.id
            req.reviewed_at = datetime.now(UTC)

            db.add(
                LedgerEntryModel(
                    id=uuid.uuid4(),
                    wallet_id=wallet.id,
                    ledger_bucket="AVAILABLE",
                    entry_type="DISPUTE_REFUND",
                    amount=payment.total_amount,
                    reference_id=payment.reference_number,
                    correlation_id=correlation_id,
                )
            )
            write_audit_log(
                db,
                actor_id=actor.id,
                actor_role=actor.role,
                action_type="DISPUTE_REFUND_APPROVED",
                entity_type="refund_request",
                entity_id=req.id,
                reason=notes or "Support approved post-completion dispute refund",
                after_state={
                    "payment_status": payment.status,
                    "credited_amount": format_egp(payment.total_amount),
                },
                correlation_id=correlation_id,
            )
            db.commit()
            avail, held = compute_wallet_balances(db, wallet.id)

        return {
            "refund_request_id": str(req.id),
            "status": req.status,
            "payment_id": str(payment.id),
            "payment_status": payment.status,
            "credited_amount": format_egp(payment.total_amount),
            "wallet_available_balance": format_egp(avail),
            "wallet_held_balance": format_egp(held),
        }

    def export_netco_batch(self, db: Session) -> dict[str, Any]:
        """FR-30 / IT-40: Export pending NetCo SentToBiller payments as sanitized daily CSV."""
        netco = db.scalar(select(BillerModel).where(BillerModel.code == "NETCO"))
        if netco is None:
            raise BillerNotFoundError("NETCO")
        svc_ids = [
            s.id
            for s in db.scalars(
                select(BillerServiceModel).where(BillerServiceModel.biller_id == netco.id)
            )
        ]
        rows = list(
            db.scalars(
                select(PaymentModel).where(
                    PaymentModel.biller_service_id.in_(svc_ids),
                    PaymentModel.status.in_(("SentToBiller", "Unknown")),
                )
            )
        )
        adapter = NetCoBatchCsvAdapter()
        csv_content = adapter.export_daily_csv(
            [
                {
                    "payment_reference": p.reference_number,
                    "subscriber_id": str(p.customer_biller_inputs.get("subscriber_id", "")),
                    "amount_egp": format_egp(p.bill_amount),
                    "service_code": "NETCO_DSL",
                }
                for p in rows
            ]
        )
        return {"exported_count": len(rows), "csv_content": csv_content}

    def ingest_netco_results(
        self, db: Session, *, csv_text: str, correlation_id: str
    ) -> dict[str, Any]:
        """FR-30 / IT-40: Ingest NetCo next-morning result CSV (PAID -> Completed, FAILED -> Refunded)."""
        reader = csv.DictReader(io.StringIO(csv_text.strip()))
        completed = 0
        refunded = 0
        for row in reader:
            ref = (row.get("payment_reference") or "").strip()
            status = (row.get("status") or "").strip().upper()
            bref = (row.get("biller_reference") or f"NETCO-{ref}").strip()
            payment_row = db.scalar(
                select(PaymentModel).where(PaymentModel.reference_number == ref)
            )
            if payment_row is None or payment_row.status not in {"SentToBiller", "Unknown"}:
                continue
            wallet = db.scalar(
                select(WalletModel).where(WalletModel.user_id == payment_row.customer_id)
            )
            assert wallet is not None
            with wallet_mutex(db, wallet.id):
                domain_pay = self._rehydrate_domain_payment(payment_row)
                prev = payment_row.status
                if status == "PAID":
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
                        actor_id=None,
                        actor_role="SYSTEM",
                        correlation_id=correlation_id,
                    )
                    self._record_transition(
                        db,
                        payment_id=payment_row.id,
                        from_state=prev,
                        to_state="Completed",
                        trigger_event="NETCO_BATCH_CONFIRMED",
                        actor_type="RECONCILIATION",
                        correlation_id=correlation_id,
                    )
                    completed += 1
                else:
                    domain_pay.mark_failed("NETCO_BATCH_REJECTED")
                    payment_row.status = domain_pay.status.value
                    payment_row.failure_reason = "NETCO_BATCH_REJECTED"
                    self._record_transition(
                        db,
                        payment_id=payment_row.id,
                        from_state=prev,
                        to_state="Failed",
                        trigger_event="NETCO_BATCH_REJECTED",
                        actor_type="RECONCILIATION",
                        correlation_id=correlation_id,
                    )
                    self._wallet.release_hold_in_tx(
                        db,
                        payment_id=payment_row.id,
                        reference_id=payment_row.reference_number,
                        reason="NetCo morning result rejected payment",
                        actor_id=None,
                        actor_role="SYSTEM",
                        correlation_id=correlation_id,
                    )
                    domain_pay.mark_refunded()
                    payment_row.status = domain_pay.status.value
                    self._record_transition(
                        db,
                        payment_id=payment_row.id,
                        from_state="Failed",
                        to_state="Refunded",
                        trigger_event="HOLD_RELEASED",
                        actor_type="RECONCILIATION",
                        correlation_id=correlation_id,
                    )
                    refunded += 1
                db.commit()
        return {"completed_count": completed, "refunded_count": refunded}

    def get_daily_totals(self, db: Session, *, target_date: date | None = None) -> dict[str, Any]:
        """FR-28 / AT-45 / IT-47: Exact NUMERIC(14,2) daily volume, fees, commissions & per-biller breakdown."""
        day = target_date or datetime.now(UTC).date()
        start = datetime(day.year, day.month, day.day, tzinfo=UTC)
        end = start + timedelta(days=1)

        payments = list(
            db.scalars(
                select(PaymentModel).where(
                    PaymentModel.created_at >= start,
                    PaymentModel.created_at < end,
                )
            )
        )
        services = {s.id: s for s in db.scalars(select(BillerServiceModel))}
        billers = {b.id: b for b in db.scalars(select(BillerModel))}

        total_volume = ZERO_EGP
        total_fees = ZERO_EGP
        total_commissions = ZERO_EGP
        per_biller: dict[str, dict[str, int]] = {}

        for p in payments:
            svc = services.get(p.biller_service_id)
            code = billers[svc.biller_id].code if svc and svc.biller_id in billers else "UNKNOWN"
            stats = per_biller.setdefault(
                code, {"Completed": 0, "Failed": 0, "Refunded": 0, "Unknown": 0, "Rejected": 0}
            )
            if p.status in stats:
                stats[p.status] += 1
            if p.status == "Completed":
                total_volume += p.bill_amount
                total_fees += p.service_fee
                total_commissions += p.agent_commission

        return {
            "date": day.isoformat(),
            "total_payments": len(payments),
            "total_volume_egp": format_egp(total_volume),
            "total_fees_earned_egp": format_egp(total_fees),
            "total_commissions_paid_egp": format_egp(total_commissions),
            "per_biller": per_biller,
        }

    def query_audit_logs(
        self,
        db: Session,
        *,
        action_type: str | None = None,
        actor_id: uuid.UUID | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        stmt = select(AuditLogModel).order_by(desc(AuditLogModel.created_at)).limit(min(limit, 500))
        if action_type:
            stmt = stmt.where(AuditLogModel.action_type == action_type.upper().strip())
        if actor_id:
            stmt = stmt.where(AuditLogModel.actor_id == actor_id)
        rows = list(db.scalars(stmt))
        return {
            "count": len(rows),
            "audit_logs": [
                {
                    "id": str(r.id),
                    "actor_id": str(r.actor_id) if r.actor_id else None,
                    "actor_role": r.actor_role,
                    "action_type": r.action_type,
                    "entity_type": r.entity_type,
                    "entity_id": str(r.entity_id) if r.entity_id else None,
                    "reason": r.reason,
                    "before_state": r.before_state,
                    "after_state": r.after_state,
                    "correlation_id": r.correlation_id,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ],
        }
