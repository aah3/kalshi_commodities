"""Cost model for Phase 2 research. Decimal money; never sends orders."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from research.fees import DEFAULT_MAKER_FEE_RATE, DEFAULT_TAKER_FEE_RATE

_ZERO = Decimal("0")
_BPS = Decimal("10000")


def D(value: object) -> Decimal:
    return Decimal(str(value))


@dataclass(frozen=True)
class CostModel:
    taker_fee_rate: Decimal = DEFAULT_TAKER_FEE_RATE
    maker_fee_rate: Decimal = DEFAULT_MAKER_FEE_RATE
    half_spread_bps: Decimal = Decimal("5")
    unit_barrels: Decimal = Decimal("10")

    def trade_cost(self, quantity: Decimal, price: Decimal) -> Decimal:
        notional = abs(quantity) * abs(price)
        fee = notional * self.taker_fee_rate
        spread = notional * (self.half_spread_bps / _BPS)
        return fee + spread

    def round_trip_cost(self, price: Decimal, quantity: Decimal | None = None) -> Decimal:
        qty = self.unit_barrels if quantity is None else abs(quantity)
        return self.trade_cost(qty, price) * Decimal("2")

    def to_dict(self) -> dict[str, str]:
        return {
            "taker_fee_rate": str(self.taker_fee_rate),
            "maker_fee_rate": str(self.maker_fee_rate),
            "half_spread_bps": str(self.half_spread_bps),
            "unit_barrels": str(self.unit_barrels),
        }
