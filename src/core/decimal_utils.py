"""Pure exact-decimal monetary helpers (Section 2.6: never floating point)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

TWO_PLACES = Decimal("0.01")
ZERO_EGP = Decimal("0.00")


def quantize_egp(value: Decimal | int | str) -> Decimal:
    """Convert exact numeric input to EGP Decimal(2) with ROUND_HALF_UP.

    Strictly rejects binary floats and booleans to enforce zero floating-point drift.
    """
    if isinstance(value, bool):
        raise ValueError("Boolean values are not valid monetary amounts.")
    if isinstance(value, float):
        raise TypeError(
            "Floating-point monetary values are strictly prohibited; use Decimal or str."
        )
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal monetary value: {value!r}") from exc
    if not dec.is_finite():
        raise ValueError("Monetary values must be finite (NaN/Infinity prohibited).")
    return dec.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def parse_strict_egp_input(value: object) -> Decimal:
    """Validate untrusted API monetary input (rejects >2 decimals, NaN, Inf, overflow, bool)."""
    if isinstance(value, bool):
        raise ValueError("Monetary amount cannot be a boolean.")
    if isinstance(value, float):
        # Reject huge/non-finite floats or floats with >2 decimal precision
        if value != value or value in (float("inf"), float("-inf")) or abs(value) > 1e11:
            raise ValueError("Monetary amount out of valid numeric bounds.")
        raw_str = format(value, "f").rstrip("0").rstrip(".") or "0"
    elif isinstance(value, int | Decimal):
        if isinstance(value, Decimal) and not value.is_finite():
            raise ValueError("Monetary amount must be finite.")
        raw_str = str(value)
    elif isinstance(value, str):
        raw_str = value.strip()
        if not raw_str:
            raise ValueError("Monetary amount cannot be empty.")
        lowered = raw_str.lower()
        if lowered in {"nan", "inf", "-inf", "+inf", "infinity", "-infinity", "+infinity"}:
            raise ValueError("Non-finite monetary amounts are prohibited.")
    else:
        raise ValueError(f"Unsupported monetary input type: {type(value).__name__}")

    try:
        dec = Decimal(raw_str)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal amount: {value!r}") from exc

    if not dec.is_finite():
        raise ValueError("Monetary amount must be finite.")
    if abs(dec) > Decimal("999999999999.99"):
        raise ValueError("Monetary amount exceeds NUMERIC(14,2) bounds.")

    exp = dec.normalize().as_tuple().exponent
    if isinstance(exp, int) and exp < -2:
        raise ValueError("Monetary amount cannot exceed 2 decimal places.")

    return dec.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def format_egp(value: Decimal) -> str:
    """Format an exact Decimal as a 2-decimal EGP string (e.g., '350.00')."""
    return f"{quantize_egp(value):.2f}"
