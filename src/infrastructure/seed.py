"""Idempotent database seeder for Section 2.4 billers, Section 2.6 config rules, and system accounts."""

from __future__ import annotations

import os
import uuid
from decimal import Decimal
from functools import lru_cache

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.core.security import hash_password, verify_password
from src.infrastructure.models import (
    AgentModel,
    BillerModel,
    BillerServiceModel,
    FeeRuleModel,
    SystemConfigurationModel,
    UserModel,
    WalletModel,
)


@lru_cache(maxsize=8)
def _cached_seed_hash(password: str) -> str:
    return hash_password(password)


PAYLINK_REVENUE_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
PAYLINK_REVENUE_WALLET_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")


def seed_initial_data(db: Session) -> None:
    """Seed all 4 default billers, services, fee rules, business config keys, and operational accounts."""
    settings = get_settings()
    mock_base = settings.mock_billers_url.rstrip("/")

    # 1. System Revenue Account + Operational Accounts (Admin, Support, Agent)
    default_admin_pw = os.getenv("SEED_ADMIN_PASSWORD", "PayLinkAdmin#2026")
    default_support_pw = os.getenv("SEED_SUPPORT_PASSWORD", "PayLinkSupport#2026")
    default_agent_pw = os.getenv("SEED_AGENT_PASSWORD", "PayLinkAgent#2026")
    owner_admin_email = (
        os.getenv("SEED_OWNER_ADMIN_EMAIL", "modihashim2006@gmail.com").strip().lower()
    )
    team_admin_pw = os.getenv("SEED_OWNER_ADMIN_PASSWORD", default_admin_pw)

    _ensure_user_with_wallet(
        db,
        user_id=PAYLINK_REVENUE_USER_ID,
        wallet_id=PAYLINK_REVENUE_WALLET_ID,
        national_id="29001010000001",
        full_name="PayLink Platform Admin",
        email="admin@paylink.eg",
        phone_number="+201000000001",
        password=default_admin_pw,
        role="ADMIN",
        verification_level="VERIFIED",
    )
    for nid, name, email, phone in (
        ("30601010000009", "Mahmoud Hashim (Admin)", owner_admin_email, "+201000000009"),
        ("30001010000010", "Mohamed Tamer (Admin)", "medotemo2000@gmail.com", "+201000000010"),
        ("30001010000011", "John Sameh (Admin)", "johnsameh1448@gmail.com", "+201000000011"),
    ):
        _ensure_user_with_wallet(
            db,
            national_id=nid,
            full_name=name,
            email=email,
            phone_number=phone,
            password=team_admin_pw,
            role="ADMIN",
            verification_level="VERIFIED",
            sync_credentials=True,
        )
    _ensure_user_with_wallet(
        db,
        national_id="29001010000002",
        full_name="PayLink Support Officer",
        email="support@paylink.eg",
        phone_number="+201000000002",
        password=default_support_pw,
        role="SUPPORT",
        verification_level="VERIFIED",
    )
    agent_user = _ensure_user_with_wallet(
        db,
        national_id="29001010000003",
        full_name="Cairo Retail Agent",
        email="agent@paylink.eg",
        phone_number="+201000000003",
        password=default_agent_pw,
        role="AGENT",
        verification_level="VERIFIED",
    )
    if db.get(AgentModel, agent_user.id) is None:
        db.add(
            AgentModel(
                user_id=agent_user.id,
                terminal_id="TERM-CAIRO-001",
                shop_name="Al-Nour PayLink POS",
                is_active=True,
            )
        )

    # 2. Section 2.6 Business Rules stored in system_configurations (never hardcoded)
    default_configs = [
        (
            "daily_limit_basic_egp",
            str(settings.daily_limit_basic_egp),
            "DECIMAL",
            "Basic KYC daily payment cap",
        ),
        (
            "daily_limit_verified_egp",
            str(settings.daily_limit_verified_egp),
            "DECIMAL",
            "Verified KYC daily cap",
        ),
        (
            "single_payment_min_egp",
            str(settings.single_payment_min_egp),
            "DECIMAL",
            "Minimum single bill payment",
        ),
        (
            "single_payment_max_egp",
            str(settings.single_payment_max_egp),
            "DECIMAL",
            "Maximum single bill payment",
        ),
        (
            "fee_utility_fixed_egp",
            str(settings.fee_utility_fixed_egp),
            "DECIMAL",
            "Electricity & water fixed fee",
        ),
        (
            "fee_mobile_pct",
            str(settings.fee_mobile_pct),
            "DECIMAL",
            "Mobile top-up percentage rate",
        ),
        (
            "fee_mobile_min_egp",
            str(settings.fee_mobile_min_egp),
            "DECIMAL",
            "Mobile top-up minimum fee",
        ),
        (
            "fee_internet_threshold_egp",
            str(settings.fee_internet_threshold_egp),
            "DECIMAL",
            "Internet tier threshold",
        ),
        (
            "fee_internet_low_egp",
            str(settings.fee_internet_low_egp),
            "DECIMAL",
            "Internet fee <= threshold",
        ),
        (
            "fee_internet_high_egp",
            str(settings.fee_internet_high_egp),
            "DECIMAL",
            "Internet fee > threshold",
        ),
        (
            "agent_commission_rate",
            str(settings.agent_commission_rate),
            "DECIMAL",
            "Agent 40% share of service fee",
        ),
        (
            "velocity_max_count",
            str(settings.velocity_max_count),
            "INTEGER",
            "Max payments per velocity window",
        ),
        (
            "velocity_window_sec",
            str(settings.velocity_window_sec),
            "INTEGER",
            "Rolling velocity window seconds",
        ),
        (
            "velocity_block_min",
            str(settings.velocity_block_min),
            "INTEGER",
            "Velocity freeze duration minutes",
        ),
        (
            "live_biller_timeout_sec",
            str(settings.live_biller_timeout_sec),
            "DECIMAL",
            "Live biller timeout seconds",
        ),
        (
            "notification_max_retries",
            str(settings.notification_max_retries),
            "INTEGER",
            "Notification max retry count",
        ),
        ("promo_biller_code", "", "STRING", "Active promotional zero-fee biller code"),
        ("promo_valid_from", "", "DATETIME", "Promotion start ISO-8601 UTC timestamp"),
        ("promo_valid_until", "", "DATETIME", "Promotion end ISO-8601 UTC timestamp"),
    ]
    for key, val, vtype, desc in default_configs:
        if db.get(SystemConfigurationModel, key) is None:
            db.add(
                SystemConfigurationModel(
                    config_key=key,
                    config_value=val,
                    value_type=vtype,
                    description=desc,
                )
            )

    # 3. Section 2.4 Default Billers & Services
    biller_specs = [
        {
            "code": "ELECTROCO",
            "name": "ElectroCo Electricity",
            "category": "ELECTRICITY",
            "protocol_type": "REST_JSON",
            "active_api_version": settings.electroco_api_version,
            "endpoint_url": f"{mock_base}/electroco",
            "service_code": "ELECTROCO_BILL",
            "display_name": "ElectroCo Monthly Electricity Bill",
            "required_input_fields": {
                "meter_number": {"regex": r"^\d{6,14}$", "label": "Meter Number"}
            },
            "strategy_type": "FIXED",
            "strategy_params": {"fixed_fee": "2.50"},
        },
        {
            "code": "AQUACO",
            "name": "AquaCo Water Utility",
            "category": "WATER",
            "protocol_type": "SOAP_XML",
            "active_api_version": "v1",
            "endpoint_url": f"{mock_base}/aquaco/soap",
            "service_code": "AQUACO_WATER",
            "display_name": "AquaCo Water Bill",
            "required_input_fields": {
                "account_number": {"regex": r"^[A-Z0-9\-]{5,20}$", "label": "Water Account"}
            },
            "strategy_type": "FIXED",
            "strategy_params": {"fixed_fee": "2.50"},
        },
        {
            "code": "TOPUPNET",
            "name": "TopUpNet Mobile Operator",
            "category": "MOBILE",
            "protocol_type": "ASYNC_WEBHOOK",
            "active_api_version": "v1",
            "endpoint_url": f"{mock_base}/topupnet",
            "service_code": "TOPUPNET_RECHARGE",
            "display_name": "TopUpNet Mobile Top-Up",
            "required_input_fields": {
                "phone_number": {"regex": r"^\+201[0125]\d{8}$", "label": "Mobile Number"}
            },
            "strategy_type": "PERCENTAGE_MIN",
            "strategy_params": {"rate": "0.015", "min_fee": "1.00"},
        },
        {
            "code": "NETCO",
            "name": "NetCo Home Internet",
            "category": "INTERNET",
            "protocol_type": "BATCH_CSV",
            "active_api_version": "v1",
            "endpoint_url": f"{mock_base}/netco",
            "service_code": "NETCO_DSL",
            "display_name": "NetCo Monthly Internet Subscription",
            "required_input_fields": {
                "subscriber_id": {"regex": r"^[A-Z0-9\-]{5,20}$", "label": "Subscriber ID"}
            },
            "strategy_type": "TIERED",
            "strategy_params": {"threshold": "200.00", "low_fee": "2.00", "high_fee": "4.00"},
        },
    ]

    for spec in biller_specs:
        biller = db.scalar(select(BillerModel).where(BillerModel.code == spec["code"]))
        if biller is None:
            biller = BillerModel(
                code=spec["code"],
                name=spec["name"],
                category=spec["category"],
                protocol_type=spec["protocol_type"],
                active_api_version=spec["active_api_version"],
                endpoint_url=spec["endpoint_url"],
                is_active=True,
            )
            db.add(biller)
            db.flush()

        service = db.scalar(
            select(BillerServiceModel).where(
                BillerServiceModel.service_code == spec["service_code"]
            )
        )
        if service is None:
            service = BillerServiceModel(
                biller_id=biller.id,
                service_code=spec["service_code"],
                display_name=spec["display_name"],
                min_amount=Decimal("5.00"),
                max_amount=Decimal("10000.00"),
                required_input_fields=spec["required_input_fields"],
                is_active=True,
            )
            db.add(service)
            db.flush()

            db.add(
                FeeRuleModel(
                    biller_service_id=service.id,
                    strategy_type=spec["strategy_type"],
                    strategy_params=spec["strategy_params"],
                    is_active=True,
                )
            )

    db.commit()


def _sync_existing_seeded_user(
    db: Session,
    user: UserModel,
    *,
    clean_email: str | None,
    password: str,
    role: str,
    verification_level: str,
    sync_credentials: bool,
) -> None:
    changed = False
    if clean_email and not user.email:
        user.email = clean_email
        changed = True
    if sync_credentials:
        if (
            user.role != role
            or user.verification_level != verification_level
            or user.status != "ACTIVE"
        ):
            user.role = role
            user.verification_level = verification_level
            user.status = "ACTIVE"
            changed = True
        if not verify_password(password, user.password_hash):
            user.password_hash = _cached_seed_hash(password)
            changed = True
    if changed:
        db.flush()


def _ensure_user_with_wallet(
    db: Session,
    *,
    national_id: str,
    full_name: str,
    phone_number: str,
    password: str,
    role: str,
    verification_level: str,
    email: str | None = None,
    user_id: uuid.UUID | None = None,
    wallet_id: uuid.UUID | None = None,
    sync_credentials: bool = False,
) -> UserModel:
    clean_email = email.strip().lower() if email else None
    user = db.scalar(select(UserModel).where(UserModel.phone_number == phone_number))
    if user is None and clean_email:
        user = db.scalar(select(UserModel).where(func.lower(UserModel.email) == clean_email))
    if user is None:
        user = UserModel(
            id=user_id or uuid.uuid4(),
            national_id=national_id,
            full_name=full_name,
            email=clean_email,
            phone_number=phone_number,
            password_hash=_cached_seed_hash(password),
            role=role,
            status="ACTIVE",
            verification_level=verification_level,
        )
        db.add(user)
        db.flush()
    else:
        _sync_existing_seeded_user(
            db,
            user,
            clean_email=clean_email,
            password=password,
            role=role,
            verification_level=verification_level,
            sync_credentials=sync_credentials,
        )

    wallet = db.scalar(select(WalletModel).where(WalletModel.user_id == user.id))
    if wallet is None:
        db.add(
            WalletModel(
                id=wallet_id or uuid.uuid4(),
                user_id=user.id,
                currency="EGP",
            )
        )
        db.flush()
    return user
