"""
Single-commodity price z-score strategy (research / paper only).

One ticker at a time — not the Brent–WTI pair. Mean-reversion fades the
contract's own API price; momentum follows it. Never sends orders.

Take-profit and stop-loss are dollars per API contract (the Kalshi price),
not a percent and not cents. An explicit level is used unchanged. When a
level is omitted it is set from recent realized volatility of that ticker's
mark (or bid/ask mid), locked at entry:

    Δ_i = P_i - P_{i-1}
    σ   = population stdev of the last ``vol_lookback`` changes
          (statistics.pstdev: divide by N, not N-1)
    stop_loss   = stop_vol_mult * σ          # default vol_lookback 10, mult 1
    take_profit = take_profit_vol_mult * σ   # default mult 2

σ is in the same units as P. If fewer than ``vol_lookback`` changes exist,
or σ is 0, the strategy does not open or flip a position and logs why.
It does not substitute a made-up level. Signal exit and Friday flatten
still apply. An open position keeps the levels it locked at entry.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from statistics import mean, pstdev
from typing import Deque, Literal, Sequence

import config
from logging_.structured_logger import logger
from research.strategies.base import StrategyContext
from research.strategies.overlays import apply_friday_flatten
from research.types import MarketEvent, StrategyIntent

_ZERO = Decimal("0")
_LEVEL_QUANT = Decimal("0.00000001")
Mode = Literal["mean_reversion", "momentum"]
ExitSource = Literal["flag", "vol"]

# Energy universe. Anything else is rejected here; a listed name the host does
# not have still 404s on GET /margin/markets/{ticker} in paper/run.
ALLOWED_TICKERS = config.ENERGY_TICKERS

DEFAULT_VOL_LOOKBACK = 10
DEFAULT_STOP_VOL_MULT = Decimal("1")
DEFAULT_TAKE_PROFIT_VOL_MULT = Decimal("2")

VOL_EXIT_FORMULA = (
    "sigma = population stdev of the last vol_lookback mark-to-mark changes, "
    "in dollars per API contract; "
    "stop_loss = stop_vol_mult * sigma (default lookback 10, multiplier 1); "
    "take_profit = take_profit_vol_mult * sigma (default multiplier 2). "
    "An explicit take-profit or stop-loss is used unchanged and is not scaled."
)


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


def _as_decimal(value: Decimal | float | str) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def realized_vol_dollars(marks: Sequence[Decimal | float | str], lookback: int) -> Decimal | None:
    """Population stdev of the last ``lookback`` mark-to-mark changes.

    Units are dollars per API contract, the same units as the marks. This is
    not a percent return and not an annualized volatility.

    Returns None when fewer than ``lookback`` changes are available (that is
    fewer than ``lookback + 1`` marks). Returns 0 when every change in the
    window is identical, including a flat market.
    """
    if lookback < 2:
        raise ValueError("vol_lookback must be at least 2 mark changes")
    if len(marks) < lookback + 1:
        return None
    window = [_as_decimal(x) for x in list(marks)[-(lookback + 1) :]]
    diffs = [window[i] - window[i - 1] for i in range(1, len(window))]
    mu = sum(diffs, _ZERO) / Decimal(len(diffs))
    var = sum((d - mu) ** 2 for d in diffs) / Decimal(len(diffs))
    if var == 0:
        return _ZERO
    return var.sqrt()


@dataclass(frozen=True)
class ExitLevels:
    """Levels locked for one position, in dollars per API contract."""

    take_profit: Decimal
    stop_loss: Decimal
    take_profit_source: ExitSource
    stop_loss_source: ExitSource
    realized_vol: Decimal | None


@dataclass(frozen=True)
class CommodityZScoreConfig:
    ticker: str = "KXWTIFUTURE"
    target_contracts: Decimal = Decimal("10")
    mode: Mode = "mean_reversion"
    lookback: int = 20
    z_enter: Decimal = Decimal("2")
    z_exit: Decimal = Decimal("0.5")
    # Dollars per API contract (same units as the Kalshi price, e.g. 0.01 = $0.01).
    # None → set from realized vol at entry. A number is used unchanged.
    take_profit: Decimal | None = None
    stop_loss: Decimal | None = None
    vol_lookback: int = DEFAULT_VOL_LOOKBACK
    stop_vol_mult: Decimal = DEFAULT_STOP_VOL_MULT
    take_profit_vol_mult: Decimal = DEFAULT_TAKE_PROFIT_VOL_MULT
    friday_flatten: bool = True
    friday_flatten_minutes: float = 30.0
    skip_on_halt: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "ticker", normalize_energy_ticker(self.ticker))
        if self.take_profit is not None and self.take_profit <= 0:
            raise ValueError("take_profit must be a positive number of dollars per API contract")
        if self.stop_loss is not None and self.stop_loss <= 0:
            raise ValueError("stop_loss must be a positive number of dollars per API contract")
        if self.vol_lookback < 2:
            raise ValueError("vol_lookback must be at least 2 mark changes")
        if self.stop_vol_mult <= 0:
            raise ValueError("stop_vol_mult must be a positive multiplier")
        if self.take_profit_vol_mult <= 0:
            raise ValueError("take_profit_vol_mult must be a positive multiplier")
        if self.mode not in ("mean_reversion", "momentum"):
            raise ValueError(f"mode must be mean_reversion or momentum, got {self.mode!r}")


class CommodityZScoreStrategy:
    """Own-price z-score. Returns target positions only."""

    name = "commodity_zscore"

    def __init__(self, config: CommodityZScoreConfig | None = None) -> None:
        self.config = config or CommodityZScoreConfig()
        self._history: Deque[Decimal | float] = deque(
            maxlen=max(5, self.config.lookback, self.config.vol_lookback + 1)
        )
        self._side: int = 0  # +1 long, -1 short, 0 flat
        self._entry_price: Decimal | None = None
        # After TP/SL, wait until |z| falls back inside z_exit before re-entering.
        self._block_reentry: bool = False
        self._active_take_profit: Decimal | None = None
        self._active_stop_loss: Decimal | None = None
        self._tp_source: ExitSource | None = None
        self._sl_source: ExitSource | None = None
        self._entry_vol: Decimal | None = None
        self._last_refusal: str | None = None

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
            self._history.append(mark)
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
        vals = [float(x) for x in self._history]
        mu = mean(vals)
        sigma = pstdev(vals)
        if sigma == 0:
            return Decimal("0")
        last = vals[-1]
        return Decimal(str(round((last - mu) / sigma, 6)))

    def _resolve_exits(self) -> ExitLevels | str:
        """Flag levels unchanged. Omitted levels are multiplier × σ. Else a reason."""
        cfg = self.config
        sigma: Decimal | None = None
        if cfg.take_profit is None or cfg.stop_loss is None:
            sigma = realized_vol_dollars(self._history, cfg.vol_lookback)
            have = max(0, len(self._history) - 1)
            if sigma is None:
                return (
                    f"refusing entry: not enough mark history for realized vol "
                    f"(have {have} changes, need {cfg.vol_lookback}). "
                    f"Not inventing a take-profit or stop-loss. {VOL_EXIT_FORMULA}"
                )
            if sigma <= 0:
                return (
                    "refusing entry: realized vol is 0 dollars per API contract. "
                    "Not inventing a take-profit or stop-loss. "
                    f"{VOL_EXIT_FORMULA}"
                )

        if cfg.take_profit is not None:
            take_profit: Decimal = cfg.take_profit
            tp_source: ExitSource = "flag"
        else:
            assert sigma is not None
            take_profit = (cfg.take_profit_vol_mult * sigma).quantize(_LEVEL_QUANT)
            tp_source = "vol"
        if cfg.stop_loss is not None:
            stop_loss: Decimal = cfg.stop_loss
            sl_source: ExitSource = "flag"
        else:
            assert sigma is not None
            stop_loss = (cfg.stop_vol_mult * sigma).quantize(_LEVEL_QUANT)
            sl_source = "vol"
        if take_profit <= 0 or stop_loss <= 0:
            return (
                "refusing entry: realized vol rounds to 0 dollars per API contract. "
                "Not inventing a take-profit or stop-loss."
            )
        return ExitLevels(take_profit, stop_loss, tp_source, sl_source, sigma)

    def _note_refusal(self, message: str) -> None:
        if message == self._last_refusal:
            return
        self._last_refusal = message
        logger.warning(
            "commodity_zscore " + message,
            ticker=self.config.ticker,
            have_changes=max(0, len(self._history) - 1),
            vol_lookback=self.config.vol_lookback,
            units="dollars_per_api_contract",
        )

    def _log_levels(self, levels: ExitLevels) -> None:
        logger.info(
            "commodity_zscore exits",
            ticker=self.config.ticker,
            take_profit=format(levels.take_profit, "f"),
            take_profit_source=levels.take_profit_source,
            stop_loss=format(levels.stop_loss, "f"),
            stop_loss_source=levels.stop_loss_source,
            realized_vol=format(levels.realized_vol, "f") if levels.realized_vol is not None else None,
            vol_lookback=self.config.vol_lookback,
            stop_vol_mult=format(self.config.stop_vol_mult, "f"),
            take_profit_vol_mult=format(self.config.take_profit_vol_mult, "f"),
            units="dollars_per_api_contract",
            formula=VOL_EXIT_FORMULA,
        )

    def _lock_levels(self, levels: ExitLevels) -> None:
        self._active_take_profit = levels.take_profit
        self._active_stop_loss = levels.stop_loss
        self._tp_source = levels.take_profit_source
        self._sl_source = levels.stop_loss_source
        self._entry_vol = levels.realized_vol
        self._last_refusal = None
        self._log_levels(levels)

    def _level_reason(self) -> str:
        return (
            f"take_profit={self._active_take_profit} ({self._tp_source}) "
            f"stop_loss={self._active_stop_loss} ({self._sl_source}) "
            "$/API contract"
        )

    def _risk_exit(self, mark: Decimal) -> StrategyIntent | None:
        """Take-profit / stop-loss in dollars per API contract, locked at entry."""
        if self._side == 0 or self._entry_price is None:
            return None
        if self._active_take_profit is None or self._active_stop_loss is None:
            return None
        if self._side > 0:
            pnl = mark - self._entry_price
        else:
            pnl = self._entry_price - mark
        if pnl >= self._active_take_profit:
            reason = (
                f"take_profit pnl={pnl} >= {self._active_take_profit} "
                f"$/API contract ({self._tp_source})"
            )
            self._clear_position_state()
            self._block_reentry = True
            return StrategyIntent(_ZERO, reason, reduce_only=True)
        if pnl <= -self._active_stop_loss:
            reason = (
                f"stop_loss pnl={pnl} <= -{self._active_stop_loss} "
                f"$/API contract ({self._sl_source})"
            )
            self._clear_position_state()
            self._block_reentry = True
            return StrategyIntent(_ZERO, reason, reduce_only=True)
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

        resolved = self._resolve_exits()
        if isinstance(resolved, str):
            self._note_refusal(resolved)
            return None

        reason = "signal_flip" if self._side != 0 else (
            "momentum" if cfg.mode == "momentum" else "mean_reversion"
        )
        self._side = desired
        self._entry_price = mark
        self._block_reentry = False
        self._lock_levels(resolved)
        qty = abs(cfg.target_contracts) * Decimal(desired)
        return StrategyIntent(qty, f"{reason} z={z} entry={mark} {self._level_reason()}")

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
        self._active_take_profit = None
        self._active_stop_loss = None
        self._tp_source = None
        self._sl_source = None
        self._entry_vol = None


def _mark_from_ctx(ctx: StrategyContext) -> Decimal | None:
    if ctx.mark is not None:
        return ctx.mark
    if ctx.best_bid is not None and ctx.best_ask is not None:
        return (ctx.best_bid + ctx.best_ask) / Decimal("2")
    return None
