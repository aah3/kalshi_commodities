"""
Notional-neutral / barrel-neutral hedge sizing for multi-leg research.

Uses Phase 3 ``margin.sizing`` (API ``contract_size`` vs reporting size).
Never places orders.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from margin.client import MarketFacts, MarketSchedule
from margin.decimal_util import to_decimal
from margin.sizing import (
    order_quantum,
    round_down_to_quantum,
    size_from_notional,
)

_ZERO = Decimal("0")
_ONE = Decimal("1")

# Prod energy crude geometry (Phase 1/2 probe) — used when MarketFacts unavailable.
DEFAULT_CRUDE_CONTRACT_SIZE = Decimal("0.01")
DEFAULT_CRUDE_MULTIPLIER = Decimal("1")
DEFAULT_CRUDE_MIN_QTY = Decimal("1")
DEFAULT_REPORTING_SIZE = Decimal("100")


SPREAD_ASSUMPTIONS = (
    "Notional-neutral default: |Q_brent × mark_brent| ≈ |Q_wti × mark_wti| × hedge_ratio.",
    "hedge_ratio=1.0 means dollar-notional match; barrel-neutral uses equal |qty| when marks≈equal.",
    "Underlying $/bbl U = API_price / (contract_size × underlying_multiplier).",
    "Spread S = U_brent − U_wti (or ratio mode). Kalshi S ≠ ICE/NYMEX calendar without VERIFY.",
    "Two-leg IM offsets are UNVERIFIED LIVE — research sums gross per-leg IM (assume_im_offsets=False).",
)


def default_crude_facts(ticker: str, *, reference_price: Decimal | None = None) -> MarketFacts:
    """Synthetic MarketFacts for WTI/Brent when backtesting without live ensure_known_ticker."""
    return MarketFacts(
        ticker=ticker,
        contract_size=str(DEFAULT_CRUDE_CONTRACT_SIZE),
        underlying_multiplier=str(DEFAULT_CRUDE_MULTIPLIER),
        tick_size="0.0001",
        fractional_trading_enabled=False,
        status="active",
        schedule=MarketSchedule(is_open=True, next_open_ts=None, next_close_ts=None),
        reference_price=reference_price,
        minimum_quantity=str(DEFAULT_CRUDE_MIN_QTY),
        reporting_contract_size=str(DEFAULT_REPORTING_SIZE),
    )


def underlying_price(
    api_price: Decimal,
    *,
    contract_size: Decimal = DEFAULT_CRUDE_CONTRACT_SIZE,
    underlying_multiplier: Decimal = DEFAULT_CRUDE_MULTIPLIER,
) -> Decimal:
    """Convert API contract price → underlying $/unit (e.g. $/bbl)."""
    denom = abs(contract_size) * abs(underlying_multiplier)
    if denom == _ZERO:
        raise ValueError("contract_size × underlying_multiplier is zero")
    return api_price / denom


def underlying_from_facts(api_price: Decimal, facts: MarketFacts) -> Decimal:
    size = to_decimal(facts.contract_size) or DEFAULT_CRUDE_CONTRACT_SIZE
    mult = to_decimal(facts.underlying_multiplier) or DEFAULT_CRUDE_MULTIPLIER
    return underlying_price(api_price, contract_size=size, underlying_multiplier=mult)


@dataclass(frozen=True)
class HedgeSizes:
    qty_brent: Decimal  # signed API contracts
    qty_wti: Decimal
    notional_brent: Decimal
    notional_wti: Decimal
    hedge_ratio: Decimal
    ok: bool
    detail: str


def notional_neutral_sizes(
    *,
    mark_brent: Decimal,
    mark_wti: Decimal,
    base_notional_usd: Decimal,
    hedge_ratio: Decimal = _ONE,
    side_brent: int = 1,
    facts_brent: MarketFacts | None = None,
    facts_wti: MarketFacts | None = None,
) -> HedgeSizes:
    """
    Size a notional-neutral Brent/WTI book.

    ``side_brent``: +1 long Brent / short WTI; −1 short Brent / long WTI.
    ``hedge_ratio``: scales WTI notional relative to Brent (1.0 = match).
    """
    if mark_brent == _ZERO or mark_wti == _ZERO:
        return HedgeSizes(
            qty_brent=_ZERO,
            qty_wti=_ZERO,
            notional_brent=_ZERO,
            notional_wti=_ZERO,
            hedge_ratio=hedge_ratio,
            ok=False,
            detail="mark_zero",
        )
    fb = facts_brent or default_crude_facts("KXBRENTFUTURE", reference_price=mark_brent)
    fw = facts_wti or default_crude_facts("KXWTIFUTURE", reference_price=mark_wti)

    # Brent leg sized from base notional; WTI matched to |N_b| × hedge_ratio.
    brent_res = size_from_notional(fb, abs(base_notional_usd), price_per_contract=abs(mark_brent))
    if not brent_res.ok or brent_res.contracts is None:
        return HedgeSizes(
            qty_brent=_ZERO,
            qty_wti=_ZERO,
            notional_brent=_ZERO,
            notional_wti=_ZERO,
            hedge_ratio=hedge_ratio,
            ok=False,
            detail=brent_res.reason or "brent size failed",
        )

    target_wti_notional = abs(brent_res.contracts * mark_brent) * abs(hedge_ratio)
    wti_res = size_from_notional(fw, target_wti_notional, price_per_contract=abs(mark_wti))
    if not wti_res.ok or wti_res.contracts is None:
        # Fall back: round raw notional/mark without min check for research continuity.
        raw = target_wti_notional / abs(mark_wti)
        q = round_down_to_quantum(raw, order_quantum(fw))
        if q <= _ZERO:
            return HedgeSizes(
                qty_brent=_ZERO,
                qty_wti=_ZERO,
                notional_brent=_ZERO,
                notional_wti=_ZERO,
                hedge_ratio=hedge_ratio,
                ok=False,
                detail=wti_res.reason or "wti size failed",
            )
        wti_contracts = q
        wti_ok_detail = f"wti rounded fallback ({wti_res.reason})"
    else:
        wti_contracts = wti_res.contracts
        wti_ok_detail = "ok"

    sign_b = Decimal(1 if side_brent >= 0 else -1)
    sign_w = -sign_b  # opposite leg
    qb = sign_b * brent_res.contracts
    qw = sign_w * wti_contracts
    return HedgeSizes(
        qty_brent=qb,
        qty_wti=qw,
        notional_brent=abs(qb * mark_brent),
        notional_wti=abs(qw * mark_wti),
        hedge_ratio=hedge_ratio,
        ok=True,
        detail=wti_ok_detail,
    )


def barrel_neutral_sizes(
    *,
    qty_api: Decimal,
    side_brent: int = 1,
) -> HedgeSizes:
    """Equal |API qty| both legs (same contract_size on WTI/Brent)."""
    q = abs(qty_api)
    sign_b = Decimal(1 if side_brent >= 0 else -1)
    return HedgeSizes(
        qty_brent=sign_b * q,
        qty_wti=(-sign_b) * q,
        notional_brent=_ZERO,
        notional_wti=_ZERO,
        hedge_ratio=_ONE,
        ok=q > _ZERO,
        detail="barrel_neutral",
    )
