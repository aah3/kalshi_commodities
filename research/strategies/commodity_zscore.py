"""
Single-commodity price z-score strategy (research / paper only).

One ticker at a time — not the Brent–WTI pair. Mean-reversion fades the
contract's own API price; momentum follows it. Never sends orders.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from statistics import mean, pstdev
from typing import Deque, Literal

import config
from research.strategies.base import StrategyContext
from research.strategies.overlays import apply_friday_flatten
from research.types import MarketEvent, StrategyIntent

_ZERO = Decimal("0")
Mode = Literal["mean_reversion", "momentum"]

# Energy universe. Anything else is rejected here; a listed name the host does
# not have still 404s on GET /margin/markets/{ticker} in paper/run.
ALLOWED_TICKERS = config.ENERGY_TICKERS


def normalize_energy_ticker(ticker: str) -> str:
    text = ticker.strip().upper()
    if text not in ALLOWED_TICKERS:
        known = ", ".join(ALLOWED_TICKERS)
        raise ValueError(
            f"unknown ticker {ticker!r}; commodity_zscore supports {known}. "
            "A supported name the host does not list is rejected by the existing "
            "GET /margin/markets/{{ticker}} 404 path in paper and run."
        )
    return text


@dataclass(frozen=True)
class CommodityZScoreConfig:
    ticker: str = "KXWTIFUTURE"
    target_contracts: Decimal = Decimal("10")
    mode: Mode = "mean_reversion"
    lookback: int = 20
    z_enter: Decimal = Decimal("2")
    z_exit: Decimal = Decimal("0.5")
    # Dollars per API contract (same units as the Kalshi price, e.g. 0.01 = $0.01).
    # None → that exit is off; signal flip and Friday flatten still apply.
    take_profit: Decimal | None = None
    stop_loss: Decimal | None = None
    friday_flatten: bool = True
    friday_flatten_minutes: float = 30.0
    skip_on_halt: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "ticker", normalize_energy_ticker(self.ticker))
        if self.take_profit is not None and self.take_profit <= 0:
            raise ValueError("take_profit must be a positive number of dollars per API contract")
        if self.stop_loss is not None and self.stop_loss <= 0:
            raise ValueError("stop_loss must be a positive number of dollars per API contract")
        if self.mode not in ("mean_reversion", "momentum"):
            raise ValueError(f"mode must be mean_reversion or momentum, got {self.mode!r}")


class CommodityZScoreStrategy:
    """Own-price z-score. Returns target positions only."""

    name = "commodity_zscore"

    def __init__(self, config: CommodityZScoreConfig | None = None) -> None:
        self.config = config or CommodityZScoreConfig()
        self._history: Deque[float] = deque(maxlen=max(5, self.config.lookback))
        self._side: int = 0  # +1 long, -1 short, 0 flat
        self._entry_price: Decimal | None = None
        # After TP/SL, wait until |z| falls back inside z_exit before re-entering.
        self._block_reentry: bool = False

    def on_event(self, event: MarketEvent, ctx: StrategyContext) -> StrategyIntent | None:
        cfg = self.config
        if event.ticker and event.ticker != cfg.ticker:
            return None

        if cfg.skip_on_halt and ctx.halt_sources:
            self._clear_position_state()
            intent = StrategyIntent(_ZERO, "halt_sources", reduce_only=True)
            return apply_friday_flatten(
                intent,
                ctx,
                flatten_minutes_before_close=cfg.friday_flatten_minutes,
                enabled=cfg.friday_flatten,
            )

        mark = _mark_from_ctx(ctx)
        intent: StrategyIntent | None = None
        if mark is not None:
            self._history.append(float(mark))
            z = self._zscore()
            intent = self._risk_exit(mark)
            if intent is None and z is not None:
                intent = self._signal(z, mark)

        intent = apply_friday_flatten(
            intent,
            ctx,
            flatten_minutes_before_close=cfg.friday_flatten_minutes,
            enabled=cfg.friday_flatten,
        )
        if intent is not None and intent.target_position == _ZERO:
            if "friday_flatten" in intent.reason or "session_closed" in intent.reason:
                self._clear_position_state()
        return intent

    def _zscore(self) -> Decimal | None:
        need = max(5, min(10, self.config.lookback // 2))
        if len(self._history) < need:
            return None
        mu = mean(self._history)
        sigma = pstdev(self._history)
        if sigma == 0:
            return Decimal("0")
        last = self._history[-1]
        return Decimal(str(round((last - mu) / sigma, 6)))

    def _risk_exit(self, mark: Decimal) -> StrategyIntent | None:
        """Take-profit / stop-loss in dollars per API contract. Optional."""
        cfg = self.config
        if self._side == 0 or self._entry_price is None:
            return None
        if self._side > 0:
            pnl = mark - self._entry_price
        else:
            pnl = self._entry_price - mark
        if cfg.take_profit is not None and pnl >= cfg.take_profit:
            self._clear_position_state()
            self._block_reentry = True
            return StrategyIntent(
                _ZERO,
                f"take_profit pnl={pnl} >= {cfg.take_profit} $/API contract",
                reduce_only=True,
            )
        if cfg.stop_loss is not None and pnl <= -cfg.stop_loss:
            self._clear_position_state()
            self._block_reentry = True
            return StrategyIntent(
                _ZERO,
                f"stop_loss pnl={pnl} <= -{cfg.stop_loss} $/API contract",
                reduce_only=True,
            )
        return None

    def _signal(self, z: Decimal, mark: Decimal) -> StrategyIntent | None:
        cfg = self.config
        if self._block_reentry:
            if abs(z) < cfg.z_exit:
                self._block_reentry = False
            elif self._side == 0:
                return None

        desired = self._desired_side(z)
        if desired == self._side:
            return None
        if desired == 0:
            self._clear_position_state()
            return StrategyIntent(_ZERO, f"signal_exit z={z}", reduce_only=True)

        reason = "signal_flip" if self._side != 0 else (
            "momentum" if cfg.mode == "momentum" else "mean_reversion"
        )
        self._side = desired
        self._entry_price = mark
        self._block_reentry = False
        qty = abs(cfg.target_contracts) * Decimal(desired)
        return StrategyIntent(qty, f"{reason} z={z} entry={mark}")

    def _desired_side(self, z: Decimal) -> int:
        cfg = self.config
        if abs(z) >= cfg.z_enter:
            if cfg.mode == "momentum":
                return 1 if z > 0 else -1
            return -1 if z > 0 else 1
        if self._side != 0 and abs(z) < cfg.z_exit:
            return 0
        return self._side

    def _clear_position_state(self) -> None:
        self._side = 0
        self._entry_price = None


def _mark_from_ctx(ctx: StrategyContext) -> Decimal | None:
    if ctx.mark is not None:
        return ctx.mark
    if ctx.best_bid is not None and ctx.best_ask is not None:
        return (ctx.best_bid + ctx.best_ask) / Decimal("2")
    return None
