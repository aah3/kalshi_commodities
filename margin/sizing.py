"""
margin/sizing.py

Convert underlying units or USD notional into API contract counts.

Kalshi prices are dollars per *API* contract. Exposure:

    underlying_units = contracts × underlying_multiplier × contract_size
    price_per_contract ≈ underlying_index × underlying_multiplier × contract_size

Prod WTI example (Phase 1 probe):
    contract_size=0.010000          # 1 API contract = 0.01 barrel
    reporting_contract_size=100     # CFTC/reporting "whole" contract = 100 barrels
    minimum_quantity=1.00           # min order = 1 API contract = 0.01 barrel
    fractional_trading_enabled=false

So product copy that says "1 contract = 100 barrels" refers to the *reporting*
contract; order entry uses API contracts sized by ``contract_size``.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
from typing import Literal

from margin.client import MarketFacts
from margin.decimal_util import dec, to_decimal

# FixedPointCount wire precision is 2 decimals.
_FP_QUANTUM = Decimal("0.01")
_ONE = Decimal("1")
_ZERO = Decimal("0")


class SizingError(ValueError):
    """Raised when sizing inputs or market facts are unusable."""


@dataclass(frozen=True)
class SizeResult:
    ok: bool
    contracts: Decimal | None
    underlying_units: Decimal | None
    notional_usd: Decimal | None
    quantum: Decimal
    minimum_quantity: Decimal
    contract_size: Decimal
    underlying_multiplier: Decimal
    reporting_contract_size: Decimal | None
    reason: str | None = None
    raw_contracts_before_round: Decimal | None = None


def order_quantum(facts: MarketFacts) -> Decimal:
    """
    Smallest allowed contract increment for order entry.

    Whole-contract markets → 1.00; fractional markets → 0.01 (API fp precision).
    """
    if facts.fractional_trading_enabled is False:
        return _ONE
    return _FP_QUANTUM


def minimum_order_quantity(facts: MarketFacts) -> Decimal:
    raw = to_decimal(facts.minimum_quantity)
    if raw is None or raw <= _ZERO:
        # Fall back to one quantum when API omits minimum.
        return order_quantum(facts)
    return raw


def units_per_api_contract(facts: MarketFacts) -> Decimal:
    """Underlying units represented by one API contract."""
    size = to_decimal(facts.contract_size)
    mult = to_decimal(facts.underlying_multiplier) or _ONE
    if size is None or size == _ZERO:
        raise SizingError(
            f"{facts.ticker}: missing/zero contract_size "
            f"(got {facts.contract_size!r})"
        )
    return abs(size) * abs(mult)


def round_down_to_quantum(contracts: Decimal, quantum: Decimal) -> Decimal:
    if quantum <= _ZERO:
        raise SizingError(f"invalid quantum {quantum}")
    # floor(contracts / quantum) * quantum
    steps = (contracts / quantum).to_integral_value(rounding=ROUND_DOWN)
    return steps * quantum


def size_from_underlying(
    facts: MarketFacts,
    underlying_units: Decimal | str | int,
) -> SizeResult:
    """
    Convert a desired quantity in underlying units (barrels / MMBtu / gallons)
    into API contracts. Absolute value is used for size; sign is not preserved
    (side is chosen separately on the order).
    """
    units = abs(dec(underlying_units))
    return _finalize(
        facts,
        raw_contracts=units / units_per_api_contract(facts),
        underlying_override=units,
        price_per_contract=None,
    )


def size_from_notional(
    facts: MarketFacts,
    notional_usd: Decimal | str | int,
    *,
    price_per_contract: Decimal | str | int | None = None,
) -> SizeResult:
    """
    Convert a USD notional into API contracts using dollars-per-API-contract.

    ``price_per_contract`` defaults to the market reference/mark price when set
    on ``facts.reference_price``. Negative prices (Henry Hub) use absolute value
    for sizing magnitude.
    """
    notional = abs(dec(notional_usd))
    px = to_decimal(price_per_contract)
    if px is None:
        px = facts.reference_price
    if px is None:
        return SizeResult(
            ok=False,
            contracts=None,
            underlying_units=None,
            notional_usd=notional,
            quantum=order_quantum(facts),
            minimum_quantity=minimum_order_quantity(facts),
            contract_size=dec(facts.contract_size or "0"),
            underlying_multiplier=to_decimal(facts.underlying_multiplier) or _ONE,
            reporting_contract_size=to_decimal(facts.reporting_contract_size),
            reason="price_per_contract required (pass --price or wait for reference_price)",
        )
    px_abs = abs(px)
    if px_abs == _ZERO:
        return SizeResult(
            ok=False,
            contracts=None,
            underlying_units=None,
            notional_usd=notional,
            quantum=order_quantum(facts),
            minimum_quantity=minimum_order_quantity(facts),
            contract_size=dec(facts.contract_size or "0"),
            underlying_multiplier=to_decimal(facts.underlying_multiplier) or _ONE,
            reporting_contract_size=to_decimal(facts.reporting_contract_size),
            reason="price_per_contract is zero",
        )
    return _finalize(
        facts,
        raw_contracts=notional / px_abs,
        underlying_override=None,
        price_per_contract=px_abs,
        notional_override=notional,
    )


def _finalize(
    facts: MarketFacts,
    *,
    raw_contracts: Decimal,
    underlying_override: Decimal | None,
    price_per_contract: Decimal | None,
    notional_override: Decimal | None = None,
) -> SizeResult:
    quantum = order_quantum(facts)
    minimum = minimum_order_quantity(facts)
    size = to_decimal(facts.contract_size) or _ZERO
    mult = to_decimal(facts.underlying_multiplier) or _ONE
    reporting = to_decimal(facts.reporting_contract_size)

    rounded = round_down_to_quantum(raw_contracts, quantum)
    upc = units_per_api_contract(facts)
    underlying = underlying_override if underlying_override is not None else rounded * upc
    if notional_override is not None:
        notional = notional_override
    elif price_per_contract is not None:
        notional = rounded * abs(price_per_contract)
    else:
        notional = None

    if rounded < minimum:
        return SizeResult(
            ok=False,
            contracts=rounded,
            underlying_units=underlying,
            notional_usd=notional,
            quantum=quantum,
            minimum_quantity=minimum,
            contract_size=size,
            underlying_multiplier=mult,
            reporting_contract_size=reporting,
            reason=(
                f"rounded size {rounded} is below minimum_quantity {minimum} "
                f"(raw={raw_contracts}, quantum={quantum})"
            ),
            raw_contracts_before_round=raw_contracts,
        )

    return SizeResult(
        ok=True,
        contracts=rounded,
        underlying_units=underlying if underlying_override is not None else rounded * upc,
        notional_usd=notional,
        quantum=quantum,
        minimum_quantity=minimum,
        contract_size=size,
        underlying_multiplier=mult,
        reporting_contract_size=reporting,
        reason=None,
        raw_contracts_before_round=raw_contracts,
    )


def format_fp_count(contracts: Decimal) -> str:
    """Wire FixedPointCount string (always 2 decimals)."""
    quantized = contracts.quantize(Decimal("0.01"))
    return format(quantized, "f")
