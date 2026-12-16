"""
Brent–WTI notional-neutral spread (strategy doc §2).

Research / paper only — returns MultiLegIntent targets; never sends orders.

Modes:
  - mean_reversion (default): fade z-score of Brent−WTI underlying spread
  - momentum: follow z-score sign when |z| > entry
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from statistics import mean, pstdev
from typing import Deque, Literal

from research.hedge import (
    SPREAD_ASSUMPTIONS,
    default_crude_facts,
    notional_neutral_sizes,
    underlying_from_facts,
)
from research.strategies.overlays import apply_friday_flatten_multileg
from research.types import MarketEvent, MultiLegIntent

_ZERO = Decimal("0")

Mode = Literal["mean_reversion", "momentum"]


@dataclass(frozen=True)
class BrentWtiSpreadConfig:
    brent_ticker: str = "KXBRENTFUTURE"
    wti_ticker: str = "KXWTIFUTURE"
    # Target gross notional on the Brent leg (USD); WTI sized to match × hedge_ratio.
    base_notional_usd: Decimal = Decimal("10")
    hedge_ratio: Decimal = Decimal("1.0")
    mode: Mode = "mean_reversion"
    lookback: int = 20
    z_enter: Decimal = Decimal("2.0")
    z_exit: Decimal = Decimal("0.5")
    use_ratio: bool = False  # if True, signal on Brent/WTI ratio instead of difference
    friday_flatten: bool = True
    friday_flatten_minutes: float = 30.0
    skip_on_halt: bool = True
    # Require both legs' marks before entering.
    require_both_marks: bool = True


@dataclass
class PortfolioStrategyContext:
    """Multi-ticker context for spread strategies."""

    cash: Decimal
    equity: Decimal
    positions: dict[str, Decimal]
    marks: dict[str, Decimal | None]
    best_bids: dict[str, Decimal | None]
    best_asks: dict[str, Decimal | None]
    session_open: bool
    ts_ms: int
    tickers: tuple[str, ...]
    funding_rates: dict[str, Decimal | None]
    halt_sources: dict[str, list]
    mid_brent: Decimal | None = None
    mid_wti: Decimal | None = None


class BrentWtiSpreadStrategy:
    """Two-leg Brent/WTI spread — never imports margin.trading."""

    name = "brent_wti_spread"

    def __init__(self, config: BrentWtiSpreadConfig | None = None) -> None:
        self.config = config or BrentWtiSpreadConfig()
        self._history: Deque[float] = deque(maxlen=max(5, self.config.lookback))
        self._side: int = 0  # +1 long Brent/short WTI; -1 opposite; 0 flat

    @property
    def tickers(self) -> tuple[str, str]:
        return (self.config.brent_ticker, self.config.wti_ticker)

    def on_portfolio_event(
        self,
        event: MarketEvent,
        ctx: PortfolioStrategyContext,
    ) -> MultiLegIntent | None:
        cfg = self.config
        flat = MultiLegIntent(
            targets={cfg.brent_ticker: _ZERO, cfg.wti_ticker: _ZERO},
            reason="flat",
            reduce_only=True,
        )

        # Halt on either leg → flatten.
        if cfg.skip_on_halt:
            for t in self.tickers:
                if ctx.halt_sources.get(t):
                    return apply_friday_flatten_multileg(
                        MultiLegIntent(
                            targets={cfg.brent_ticker: _ZERO, cfg.wti_ticker: _ZERO},
                            reason="halt_sources",
                            reduce_only=True,
                        ),
                        ctx,
                        flatten_minutes_before_close=cfg.friday_flatten_minutes,
                        enabled=cfg.friday_flatten,
                    )

        mid_b = ctx.mid_brent or ctx.marks.get(cfg.brent_ticker)
        mid_w = ctx.mid_wti or ctx.marks.get(cfg.wti_ticker)

        intent: MultiLegIntent | None = None
        if mid_b is not None and mid_w is not None and mid_w != _ZERO:
            signal = self._update_signal(mid_b, mid_w)
            intent = self._decide(signal, mid_b, mid_w, ctx)
        elif cfg.require_both_marks:
            # Missing one leg — hold existing if any, else flat; do not open new.
            if self._side != 0:
                intent = None  # leave unchanged until both marks return
            else:
                intent = None

        return apply_friday_flatten_multileg(
            intent,
            ctx,
            flatten_minutes_before_close=cfg.friday_flatten_minutes,
            enabled=cfg.friday_flatten,
        )

    def _update_signal(self, mid_b: Decimal, mid_w: Decimal) -> Decimal | None:
        cfg = self.config
        facts_b = default_crude_facts(cfg.brent_ticker, reference_price=mid_b)
        facts_w = default_crude_facts(cfg.wti_ticker, reference_price=mid_w)
        u_b = underlying_from_facts(mid_b, facts_b)
        u_w = underlying_from_facts(mid_w, facts_w)
        level = (u_b / u_w) if cfg.use_ratio and u_w != _ZERO else (u_b - u_w)
        self._history.append(float(level))
        if len(self._history) < max(5, min(10, cfg.lookback // 2)):
            return None
        mu = mean(self._history)
        sigma = pstdev(self._history)
        if sigma == 0:
            return Decimal("0")
        return Decimal(str(round((float(level) - mu) / sigma, 6)))

    def _decide(
        self,
        z: Decimal | None,
        mid_b: Decimal,
        mid_w: Decimal,
        ctx: PortfolioStrategyContext,
    ) -> MultiLegIntent | None:
        cfg = self.config
        if z is None:
            return None

        # Exit
        if self._side != 0 and abs(z) < cfg.z_exit:
            self._side = 0
            return MultiLegIntent(
                targets={cfg.brent_ticker: _ZERO, cfg.wti_ticker: _ZERO},
                reason=f"spread_exit |z|={z} < {cfg.z_exit}",
                reduce_only=True,
            )

        # Entry / flip
        if abs(z) < cfg.z_enter:
            return None

        if cfg.mode == "mean_reversion":
            # Fade: z>0 (Brent rich) → short Brent / long WTI
            side = -1 if z > 0 else 1
            reason = f"mean_reversion fade z={z}"
        else:
            # Momentum: follow
            side = 1 if z > 0 else -1
            reason = f"momentum follow z={z}"

        if side == self._side:
            return None  # already on side

        sizes = notional_neutral_sizes(
            mark_brent=mid_b,
            mark_wti=mid_w,
            base_notional_usd=cfg.base_notional_usd,
            hedge_ratio=cfg.hedge_ratio,
            side_brent=side,
        )
        if not sizes.ok:
            return MultiLegIntent(
                targets={cfg.brent_ticker: _ZERO, cfg.wti_ticker: _ZERO},
                reason=f"size_failed: {sizes.detail}",
                reduce_only=True,
            )

        self._side = side
        return MultiLegIntent(
            targets={
                cfg.brent_ticker: sizes.qty_brent,
                cfg.wti_ticker: sizes.qty_wti,
            },
            reason=f"{reason} hedge={sizes.hedge_ratio} ({sizes.detail})",
            prefer_maker=True,
        )


# Re-export assumptions for README / validate.
BRENT_WTI_ASSUMPTIONS = SPREAD_ASSUMPTIONS + (
    "Default lookback=20, z_enter=2, z_exit=0.5 on underlying $/bbl spread.",
    "Friday flatten / session-closed overlay applies to both legs.",
)
