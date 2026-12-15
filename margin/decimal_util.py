"""Decimal helpers for margin prices and sizes (supports negatives / fractions)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any


def to_decimal(value: Any, *, default: Decimal | None = None) -> Decimal | None:
    """Parse API fixed-point strings / numbers into Decimal. None stays None."""
    if value is None:
        return default
    if isinstance(value, Decimal):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return default


def dec(value: Any) -> Decimal:
    """Required Decimal parse; raises ValueError on failure."""
    parsed = to_decimal(value)
    if parsed is None:
        raise ValueError(f"not a decimal: {value!r}")
    return parsed


def fmt_decimal(value: Decimal | None, *, placeholder: str = "—") -> str:
    if value is None:
        return placeholder
    # Normalize without scientific notation for CLI readability.
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"
