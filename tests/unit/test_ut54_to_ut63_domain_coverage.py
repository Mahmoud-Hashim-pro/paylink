"""Unit tests UT-54..UT-65 covering core decimal parsing, Argon2id/JWT/HMAC security, validators & reconciliation models."""

from __future__ import annotations

import base64
import json
from decimal import Decimal

import pytest
from src.core.decimal_utils import parse_strict_egp_input, quantize_egp
from src.core.exceptions import AuthenticationError, ValidationDomainError
from src.core.security import (
    compute_hmac_sha256,
    compute_sha256_hex,
    create_jwt_token,
    decode_jwt_token,
    hash_password,
    verify_hmac_sha256,
    verify_password,
)
from src.modules.biller_catalog.domain.validators import (
    validate_biller_inputs,
    validate_egyptian_national_id,
    validate_egyptian_phone,
)
from src.modules.reconciliation.domain.models import (
    DiscrepancyType,
    ResolutionStatus,
    SettlementRow,
)

TEST_SECRET = "unit-test-jwt-secret-key-32bytes-minimum!"


def test_ut54_quantize_egp_rejects_bool_invalid_and_non_finite() -> None:
    with pytest.raises(ValueError):
        quantize_egp(True)
    with pytest.raises(ValueError):
        quantize_egp("not-a-number")
    with pytest.raises(ValueError):
        quantize_egp(Decimal("NaN"))
    with pytest.raises(ValueError):
        quantize_egp(Decimal("Infinity"))


def test_ut55_parse_strict_egp_input_valid_types() -> None:
    assert parse_strict_egp_input("250.5") == Decimal("250.50")
    assert parse_strict_egp_input(100) == Decimal("100.00")
    assert parse_strict_egp_input(Decimal("12.34")) == Decimal("12.34")
    assert parse_strict_egp_input(19.99) == Decimal("19.99")
    assert parse_strict_egp_input(0.0) == Decimal("0.00")


@pytest.mark.parametrize(
    "bad_val",
    [
        False,
        "",
        "   ",
        "NaN",
        "Infinity",
        "-inf",
        "abc",
        "10.123",
        "1000000000000.00",
        Decimal("NaN"),
        Decimal("10.001"),
        float("nan"),
        float("inf"),
        1e12,
        object(),
    ],
)
def test_ut56_parse_strict_egp_input_rejects_invalid(bad_val: object) -> None:
    with pytest.raises(ValueError):
        parse_strict_egp_input(bad_val)


def test_ut57_argon2id_hash_and_verify() -> None:
    with pytest.raises(ValueError):
        hash_password("short")
    hashed = hash_password("StrongPass#2026")
    assert hashed.startswith("$argon2id$")
    assert verify_password("StrongPass#2026", hashed) is True
    assert verify_password("WrongPass#2026", hashed) is False
    assert verify_password("StrongPass#2026", "md5$fakehash") is False
    assert verify_password("StrongPass#2026", "$argon2id$corrupted") is False


def test_ut58_jwt_create_and_decode_happy_path() -> None:
    tok = create_jwt_token(
        subject="11111111-2222-3333-4444-555555555555",
        role="CUSTOMER",
        token_type="access",
        secret_key=TEST_SECRET,
        expires_minutes=15,
        extra_claims={"tier": "BASIC"},
    )
    claims = decode_jwt_token(tok, TEST_SECRET, expected_type="access")
    assert claims["sub"] == "11111111-2222-3333-4444-555555555555"
    assert claims["tier"] == "BASIC"


def test_ut59_jwt_rejects_malformed_alg_none_expired_and_wrong_type() -> None:
    with pytest.raises(AuthenticationError):
        decode_jwt_token("not-a-jwt", TEST_SECRET)
    with pytest.raises(AuthenticationError):
        decode_jwt_token("!!!.@@@.###", TEST_SECRET)

    # alg=none forgery
    hdr = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).rstrip(b"=")
    pay = base64.urlsafe_b64encode(json.dumps({"sub": "x", "role": "ADMIN"}).encode()).rstrip(b"=")
    with pytest.raises(AuthenticationError):
        decode_jwt_token(f"{hdr.decode()}.{pay.decode()}.", TEST_SECRET)

    # Expired token
    expired = create_jwt_token(
        subject="u1",
        role="CUSTOMER",
        token_type="access",
        secret_key=TEST_SECRET,
        expires_minutes=-5,
    )
    with pytest.raises(AuthenticationError):
        decode_jwt_token(expired, TEST_SECRET)

    # Wrong signature
    valid = create_jwt_token(
        subject="u1",
        role="CUSTOMER",
        token_type="refresh",
        secret_key=TEST_SECRET,
        expires_minutes=10,
    )
    with pytest.raises(AuthenticationError):
        decode_jwt_token(valid, "another-secret-key-at-least-32-bytes!!")
    with pytest.raises(AuthenticationError):
        decode_jwt_token(valid, TEST_SECRET, expected_type="access")


def test_ut60_sha256_and_hmac_helpers() -> None:
    digest = compute_sha256_hex(b"paylink")
    assert len(digest) == 64
    sig = compute_hmac_sha256("sec", b"payload")
    assert verify_hmac_sha256("sec", b"payload", sig) is True
    assert verify_hmac_sha256("sec", b"payload", f"sha256={sig.upper()}") is True
    assert verify_hmac_sha256("sec", b"payload", "") is False
    assert verify_hmac_sha256("sec", b"payload", "deadbeef") is False


def test_ut61_egyptian_national_id_and_phone_validators() -> None:
    assert validate_egyptian_national_id(" 29905120101234 ") == "29905120101234"
    with pytest.raises(ValidationDomainError):
        validate_egyptian_national_id("19905120101234")
    with pytest.raises(ValidationDomainError):
        validate_egyptian_national_id("29905")

    assert validate_egyptian_phone(" +201012345678 ") == "+201012345678"
    assert validate_egyptian_phone("+201512345678") == "+201512345678"
    with pytest.raises(ValidationDomainError):
        validate_egyptian_phone("+201912345678")


def test_ut62_biller_input_schema_validation() -> None:
    schema = {"meter_number": {"regex": r"^\d{8,10}$"}, "branch": r"^[A-Z]{2}$"}
    ok = validate_biller_inputs(
        required_input_fields=schema,
        provided_inputs={"meter_number": " 123456789 ", "branch": "EG"},
    )
    assert ok == {"meter_number": "123456789", "branch": "EG"}

    with pytest.raises(ValidationDomainError):
        validate_biller_inputs(required_input_fields=schema, provided_inputs={"branch": "EG"})
    with pytest.raises(ValidationDomainError):
        validate_biller_inputs(
            required_input_fields=schema,
            provided_inputs={"meter_number": "ABC", "branch": "EG"},
        )


def test_ut63_reconciliation_domain_models() -> None:
    row = SettlementRow(
        payment_reference="PAY-001",
        biller_reference="ELC-001",
        amount=Decimal("200"),
    )
    assert row.amount == Decimal("200.00")
    assert row.status == "PAID"
    assert DiscrepancyType.PAID_AT_BILLER_FAILED_INTERNAL == "PAID_AT_BILLER_FAILED_INTERNAL"
    assert ResolutionStatus.OPEN == "OPEN"
