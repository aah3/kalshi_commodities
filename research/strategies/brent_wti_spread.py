"""
Brent–WTI notional-neutral spread (strategy doc §2).

Research / paper / gated live — returns MultiLegIntent targets; never sends orders.
The paper and live runners both call ``on_portfolio_event``.

One spread at a time. Both legs are sized together (existing notional-neutral
hedge ratio). The next entry waits until this strategy is flat and the book
has no position.

Signal is the z-score of the Brent−WTI spread on **1-minute bars** (last mark
in each 60s bucket), not every tick. Lookback is that many closed-or-forming
minute bars (default 20). A tick inside the current minute only replaces that
bar's close, so one tick cannot both enter and take the z-score back through
the old exit in the same second.

Modes:
  - mean_reversion (default): enter when ``|z| >= z_enter`` (default 2).
    Fade: short the rich leg, long the cheap leg.
  - momentum (``--momentum``): same threshold, opposite side, when the spread
    is widening.

After entry the position is held. ``|z| < z_exit`` does not flatten
(``z_exit`` is accepted and ignored). Exits are:

  - take-profit, default 3% of entry spread notional
  - stop-loss, default 5% of entry spread notional
  - Friday flatten / session closed (unchanged)

Spread notional is the gross entry notional of both legs,
``|Q_brent × mark_brent| + |Q_wti × mark_wti|`` in dollars.
Unrealized spread PnL is ``Q_b × (mark_b − entry_b) + Q_w × (mark_w − entry_w)``.

``--take-profit`` / ``--stop-loss`` are dollars of that PnL and win over the
percent flags when both are set. ``--take-profit-pct`` / ``--stop-loss-pct``
are percents of spread notional (3 means 3%). There is no re-entry on the
same 1-minute bar that just entered or exited.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from statistics import mean, pstdev
from typing import Deque, Literal

from logging_.structured_logger import logger
from research.hedge import (
    SPREAD_ASSUMPTIONS,
    default_crude_facts,
    notional_neutral_sizes,
    underlying_from_facts,
)
from research.strategies.overlays import apply_friday_flatten_multileg
from research.types import MarketEvent, MultiLegIntent

_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_BAR_MS = 60_000
DEFAULT_TAKE_PROFIT_PCT = Decimal("3")
DEFAULT_STOP_LOSS_PCT = Decimal("5")

Mode = Literal["mean_reversion", "momentum"]
ExitSource = Literal["pct", "dollar"]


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
    # Accepted for CLI compatibility. Does not flatten.
    z_exit: Decimal = Decimal("0.5")
    use_ratio: bool = False  # if True, signal on Brent/WTI ratio instead of difference
    # Dollars of spread PnL. Win over the percent fields when set.
    take_profit: Decimal | None = None
    stop_loss: Decimal | None = None
    # Percent of entry spread notional. None uses 3% and 5%.
    take_profit_pct: Decimal | None = None
    stop_loss_pct: Decimal | None = None
    friday_flatten: bool = True
    friday_flatten_minutes: float = 30.0
    skip_on_halt: bool = True
    # Require both legs' marks before entering.
    require_both_marks: bool = True

    def __post_init__(self) -> None:
        if self.take_profit is not None and self.take_profit <= 0:
            raise ValueError("take_profit must be a positive number of spread-pnl dollars")
        if self.stop_loss is not None and self.stop_loss <= 0:
            raise ValueError("stop_loss must be a positive number of spread-pnl dollars")
        if self.take_profit_pct is not None and self.take_profit_pct <= 0:
            raise ValueError("take_profit_pct must be a positive percent of spread notional (3 means 3%)")
        if self.stop_loss_pct is not None and self.stop_loss_pct <= 0:
            raise ValueError("stop_loss_pct must be a positive percent of spread notional (5 means 5%)")
        if self.mode not in ("mean_reversion", "momentum"):
            raise ValueError(f"mode must be mean_reversion or momentum, got {self.mode!r}")


@dataclass(frozen=True)
class _ExitLevels:
    take_profit: Decimal
    stop_loss: Decimal
    take_profit_source: ExitSource
    stop_loss_source: ExitSource
    take_profit_pct: Decimal | None
    stop_loss_pct: Decimal | None
    dollar_overrides_percent: bool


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
        self._bar_bucket: int | None = None
        self._blocked_bucket: int | None = None
        self._entry_z: Decimal | None = None
        self._current_z: Decimal | None = None
        self._entry_spread: Decimal | None = None
        self._entry_mark_brent: Decimal | None = None
        self._entry_mark_wti: Decimal | None = None
        self._qty_brent: Decimal | None = None
        self._qty_wti: Decimal | None = None
        self._spread_notional: Decimal | None = None
        self._unrealized_spread_pnl: Decimal | None = None
        self._active_take_profit: Decimal | None = None
        self._active_stop_loss: Decimal | None = None
        self._tp_source: ExitSource | None = None
        self._sl_source: ExitSource | None = None
        self._tp_pct: Decimal | None = None
        self._sl_pct: Decimal | None = None
        self._dollar_overrides_percent: bool = False
        self._logged_entry: bool = False

    @property
    def tickers(self) -> tuple[str, str]:
        return (self.config.brent_ticker, self.config.wti_ticker)

    def on_portfolio_event(
        self,
        event: MarketEvent,
        ctx: PortfolioStrategyContext,
    ) -> MultiLegIntent | None:
        cfg = self.config

        if cfg.skip_on_halt:
            for t in self.tickers:
                if ctx.halt_sources.get(t):
                    return apply_friday_flatten_multileg(
                        self._flatten(ctx.ts_ms, "halt_sources"),
                        ctx,
                        flatten_minutes_before_close=cfg.friday_flatten_minutes,
                        enabled=cfg.friday_flatten,
                    )

        mid_b = ctx.mid_brent or ctx.marks.get(cfg.brent_ticker)
        mid_w = ctx.mid_wti or ctx.marks.get(cfg.wti_ticker)

        intent: MultiLegIntent | None = None
        if mid_b is not None and mid_w is not None and mid_w != _ZERO:
            level = self._spread_level(mid_b, mid_w)
            self._observe_minute(ctx.ts_ms, level)
            z = self._zscore()
            self._current_z = z
            intent = self._decide(z, level, mid_b, mid_w, ctx)
        elif cfg.require_both_marks and self._side != 0:
            intent = None

        out = apply_friday_flatten_multileg(
            intent,
            ctx,
            flatten_minutes_before_close=cfg.friday_flatten_minutes,
            enabled=cfg.friday_flatten,
        )
        if out is not None and (
            "friday_flatten" in out.reason or "session_closed" in out.reason
        ):
            self._blocked_bucket = self._bucket(ctx.ts_ms)
            self._clear_position_state()
        return out

    def _bucket(self, ts_ms: int) -> int:
        ts = int(ts_ms)
        return (ts // _BAR_MS) * _BAR_MS

    def _observe_minute(self, ts_ms: int, level: Decimal) -> None:
        """Keep one spread mark per 1-minute bucket. Ticks replace that bar's close."""
        bucket = self._bucket(ts_ms)
        value = float(level)
        if self._bar_bucket == bucket and self._history:
            self._history[-1] = value
            return
        self._history.append(value)
        self._bar_bucket = bucket

    def _spread_level(self, mid_b: Decimal, mid_w: Decimal) -> Decimal:
        cfg = self.config
        facts_b = default_crude_facts(cfg.brent_ticker, reference_price=mid_b)
        facts_w = default_crude_facts(cfg.wti_ticker, reference_price=mid_w)
        u_b = underlying_from_facts(mid_b, facts_b)
        u_w = underlying_from_facts(mid_w, facts_w)
        if cfg.use_ratio and u_w != _ZERO:
            return u_b / u_w
        return u_b - u_w

    def _zscore(self) -> Decimal | None:
        """Population z of the 1-minute spread marks. Lookback is in bars."""
        need = max(5, min(10, self.config.lookback // 2))
        if len(self._history) < need:
            return None
        vals = list(self._history)
        mu = mean(vals)
        sigma = pstdev(vals)
        if sigma == 0:
            return Decimal("0")
        last = vals[-1]
        return Decimal(str(round((last - mu) / sigma, 6)))

    def _book_open(self, ctx: PortfolioStrategyContext) -> bool:
        return any(q != _ZERO for q in ctx.positions.values())

    def _decide(
        self,
        z: Decimal | None,
        level: Decimal,
        mid_b: Decimal,
        mid_w: Decimal,
        ctx: PortfolioStrategyContext,
    ) -> MultiLegIntent | None:
        cfg = self.config
        if self._side != 0:
            self._mark_pnl(mid_b, mid_w)
            return self._risk_exit(ctx.ts_ms)

        # Do not open another spread until the book is flat.
        if self._book_open(ctx):
            return None

        bucket = self._bucket(ctx.ts_ms)
        if self._blocked_bucket is not None and bucket == self._blocked_bucket:
            return None
        if z is None or abs(z) < cfg.z_enter:
            return None

        if cfg.mode == "mean_reversion":
            # Fade: z>0 (Brent rich) → short Brent / long WTI.
            side = -1 if z > 0 else 1
            reason = f"mean_reversion fade z={z}"
        else:
            side = 1 if z > 0 else -1
            reason = f"momentum follow z={z}"

        sizes = notional_neutral_sizes(
            mark_brent=mid_b,
            mark_wti=mid_w,
            base_notional_usd=cfg.base_notional_usd,
            hedge_ratio=cfg.hedge_ratio,
            side_brent=side,
        )
        if not sizes.ok:
            return None

        notional = sizes.notional_brent + sizes.notional_wti
        levels = self._resolve_exits(notional)
        if levels is None:
            return None

        self._side = side
        self._entry_z = z
        self._entry_spread = level
        self._entry_mark_brent = mid_b
        self._entry_mark_wti = mid_w
        self._qty_brent = sizes.qty_brent
        self._qty_wti = sizes.qty_wti
        self._spread_notional = notional
        self._unrealized_spread_pnl = _ZERO
        self._blocked_bucket = bucket
        self._lock_levels(levels)
        return MultiLegIntent(
            targets={
                cfg.brent_ticker: sizes.qty_brent,
                cfg.wti_ticker: sizes.qty_wti,
            },
            reason=(
                f"{reason} entry_spread={level} hedge={sizes.hedge_ratio} "
                f"({sizes.detail}) {self._level_reason()}"
            ),
            prefer_maker=True,
        )

    def _resolve_exits(self, spread_notional: Decimal) -> _ExitLevels | None:
        cfg = self.config
        tp_pct = cfg.take_profit_pct if cfg.take_profit_pct is not None else DEFAULT_TAKE_PROFIT_PCT
        sl_pct = cfg.stop_loss_pct if cfg.stop_loss_pct is not None else DEFAULT_STOP_LOSS_PCT
        tp = self._one_level(cfg.take_profit, tp_pct, cfg.take_profit_pct is not None, spread_notional)
        sl = self._one_level(cfg.stop_loss, sl_pct, cfg.stop_loss_pct is not None, spread_notional)
        if tp is None or sl is None:
            return None
        tp_dollars, tp_src, tp_used, tp_over = tp
        sl_dollars, sl_src, sl_used, sl_over = sl
        return _ExitLevels(
            take_profit=tp_dollars,
            stop_loss=sl_dollars,
            take_profit_source=tp_src,
            stop_loss_source=sl_src,
            take_profit_pct=tp_used,
            stop_loss_pct=sl_used,
            dollar_overrides_percent=tp_over or sl_over,
        )

    def _one_level(
        self,
        dollar: Decimal | None,
        pct: Decimal,
        pct_was_set: bool,
        spread_notional: Decimal,
    ) -> tuple[Decimal, ExitSource, Decimal | None, bool] | None:
        if dollar is not None:
            return dollar, "dollar", None, pct_was_set
        if spread_notional <= 0:
            return None
        level = (pct / _HUNDRED) * spread_notional
        if level <= 0:
            return None
        return level, "pct", pct, False

    def _lock_levels(self, levels: _ExitLevels) -> None:
        self._active_take_profit = levels.take_profit
        self._active_stop_loss = levels.stop_loss
        self._tp_source = levels.take_profit_source
        self._sl_source = levels.stop_loss_source
        self._tp_pct = levels.take_profit_pct
        self._sl_pct = levels.stop_loss_pct
        self._dollar_overrides_percent = levels.dollar_overrides_percent
        self._logged_entry = False
        self._log_levels(levels)

    def _log_levels(self, levels: _ExitLevels) -> None:
        if self._logged_entry:
            return
        self._logged_entry = True
        logger.info(
            "brent_wti_spread exits",
            take_profit=format(levels.take_profit, "f"),
            take_profit_source=levels.take_profit_source,
            take_profit_pct=(
                format(levels.take_profit_pct, "f") if levels.take_profit_pct is not None else None
            ),
            stop_loss=format(levels.stop_loss, "f"),
            stop_loss_source=levels.stop_loss_source,
            stop_loss_pct=(
                format(levels.stop_loss_pct, "f") if levels.stop_loss_pct is not None else None
            ),
            spread_notional=(
                format(self._spread_notional, "f") if self._spread_notional is not None else None
            ),
            units="dollars_of_spread_pnl",
            dollar_overrides_percent=levels.dollar_overrides_percent,
            ignored_take_profit_pct=(
                format(self.config.take_profit_pct, "f")
                if self.config.take_profit is not None and self.config.take_profit_pct is not None
                else None
            ),
            ignored_stop_loss_pct=(
                format(self.config.stop_loss_pct, "f")
                if self.config.stop_loss is not None and self.config.stop_loss_pct is not None
                else None
            ),
            entry_spread=format(self._entry_spread, "f") if self._entry_spread is not None else None,
            bar_seconds=60,
        )

    def _level_reason(self) -> str:
        tp_pct = f" {self._tp_pct}%" if self._tp_pct is not None else ""
        sl_pct = f" {self._sl_pct}%" if self._sl_pct is not None else ""
        return (
            f"take_profit={self._active_take_profit} ({self._tp_source}{tp_pct}) "
            f"stop_loss={self._active_stop_loss} ({self._sl_source}{sl_pct}) "
            f"spread_notional={self._spread_notional}"
        )

    def _mark_pnl(self, mid_b: Decimal, mid_w: Decimal) -> Decimal | None:
        if (
            self._qty_brent is None
            or self._qty_wti is None
            or self._entry_mark_brent is None
            or self._entry_mark_wti is None
        ):
            return None
        pnl = self._qty_brent * (mid_b - self._entry_mark_brent) + self._qty_wti * (
            mid_w - self._entry_mark_wti
        )
        self._unrealized_spread_pnl = pnl
        return pnl

    def _risk_exit(self, ts_ms: int) -> MultiLegIntent | None:
        """Hold through |z| < z_exit. Flatten on take-profit or stop-loss only."""
        pnl = self._unrealized_spread_pnl
        if pnl is None or self._active_take_profit is None or self._active_stop_loss is None:
            return None
        if pnl >= self._active_take_profit:
            return self._flatten(
                ts_ms,
                f"take_profit pnl={pnl} >= {self._active_take_profit} "
                f"spread pnl ({self._tp_source})",
            )
        if pnl <= -self._active_stop_loss:
            return self._flatten(
                ts_ms,
                f"stop_loss pnl={pnl} <= -{self._active_stop_loss} "
                f"spread pnl ({self._sl_source})",
            )
        return None

    def _flatten(self, ts_ms: int, reason: str) -> MultiLegIntent:
        cfg = self.config
        self._blocked_bucket = self._bucket(ts_ms)
        self._clear_position_state()
        return MultiLegIntent(
            targets={cfg.brent_ticker: _ZERO, cfg.wti_ticker: _ZERO},
            reason=reason,
            reduce_only=True,
        )

    def _clear_position_state(self) -> None:
        self._side = 0
        self._entry_z = None
        self._entry_spread = None
        self._entry_mark_brent = None
        self._entry_mark_wti = None
        self._qty_brent = None
        self._qty_wti = None
        self._spread_notional = None
        self._unrealized_spread_pnl = None
        self._active_take_profit = None
        self._active_stop_loss = None
        self._tp_source = None
        self._sl_source = None
        self._tp_pct = None
        self._sl_pct = None
        self._dollar_overrides_percent = False
        self._logged_entry = False


# Re-export assumptions for README / validate.
BRENT_WTI_ASSUMPTIONS = SPREAD_ASSUMPTIONS + (
    "Z-score uses 1-minute Brent−WTI spread bars (default lookback 20 bars, z_enter=2).",
    "|z| under 0.5 does not exit. Hold for 3% take-profit or 5% stop of spread notional, or Friday flatten.",
    "One spread at a time; both legs together; no re-entry on the same 1-minute bar.",
    "Friday flatten / session-closed overlay applies to both legs.",
)
