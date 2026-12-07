"""Biller Catalog pure domain validators (input regex validation, Egyptian National ID & E.164 phone)."""

from __future__ import annotations

import re
from typing import Any

from src.core.exceptions import ValidationDomainError

EGYPTIAN_NATIONAL_ID_RE = re.compile(r"^[23]\d{13}$")
EGYPTIAN_PHONE_RE = re.compile(r"^\+201[0125]\d{8}$")


def validate_egyptian_national_id(national_id: str) -> str:
    cleaned = national_id.strip()
    if not EGYPTIAN_NATIONAL_ID_RE.match(cleaned):
        raise ValidationDomainError(
            "INVALID_NATIONAL_ID",
            "Egyptian National ID must be exactly 14 digits starting with 2 or 3.",
        )
    return cleaned


def validate_egyptian_phone(phone_number: str) -> str:
    cleaned = phone_number.strip()
    if not EGYPTIAN_PHONE_RE.match(cleaned):
        raise ValidationDomainError(
            "INVALID_PHONE_NUMBER",
            "Phone number must be valid E.164 Egyptian mobile format (+201XXXXXXXXX).",
        )
    return cleaned


def validate_biller_inputs(
    *,
    required_input_fields: dict[str, Any],
    provided_inputs: dict[str, Any],
) -> dict[str, str]:
    """Validate customer inputs against service required_input_fields regex schemas before calling billers."""
    validated: dict[str, str] = {}
    for field_name, rules in required_input_fields.items():
        if field_name not in provided_inputs or provided_inputs[field_name] is None:
            raise ValidationDomainError(
                "MISSING_BILLER_INPUT",
                f"Required biller input field '{field_name}' is missing.",
            )
        raw_val = str(provided_inputs[field_name]).strip()
        pattern = rules.get("regex") if isinstance(rules, dict) else str(rules)
        if pattern and not re.fullmatch(pattern, raw_val):
            raise ValidationDomainError(
                "INVALID_BILLER_INPUT",
                f"Input field '{field_name}' does not match required format '{pattern}'.",
            )
        validated[field_name] = raw_val
    return validated
