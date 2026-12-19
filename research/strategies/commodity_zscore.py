"""
Single-commodity price z-score strategy.

One ticker at a time — not the Brent–WTI pair. Mean-reversion fades the
contract's own API price; momentum follows it. This module returns target
positions only and never sends orders. The live runner may work those
targets after the usual production gates.

Signal is the z-score of that API price on **1-minute marks** (last mark in
each 60s bucket), not every tick. ``lookback`` is that many minute bars
(default 20). A tick inside the current minute only replaces that bar's close.

While a position is open, hold it. A sign change in z does not flip the side,
and z does not flatten the position (``signal_exit`` / ``--signal-exit`` is
accepted and ignored). Exits are take-profit, stop-loss, halt, and the Friday
flatten. The next entry waits until this strategy is flat and the book has no
position, and it does not re-enter on the same 1-minute bar that just entered
or exited.

Exit distances are dollars per API contract (the Kalshi price), locked at
entry. Priority for each side:

1. ``--take-profit`` / ``--stop-loss`` dollars, used unchanged. If a percent
   flag is also set, the dollar value wins and that is logged once.
2. ``--take-profit-pct`` / ``--stop-loss-pct``: percent of the entry mark.
   3 means 3 percent, 5 means 5 percent.
   dollars = (pct / 100) * entry_mark
3. Otherwise, realized vol of one-minute mark returns (not tick changes):

    C_t = last mark in each ``vol_bar_seconds`` bucket (default 60s)
    r_t = (C_t - C_{t-1}) / C_{t-1}
    σ_r = population stdev of the last ``vol_lookback`` returns (default 60)
    σ   = σ_r * |entry_mark|          # dollars per API contract
    stop        = stop_vol_mult * σ         # default 1
    take_profit = take_profit_vol_mult * σ  # default 2

If a vol level is smaller than one tick or a round-trip taker fee, it is
raised to max(tick, 2 * taker_fee_rate * |entry_mark|) and that floor is
logged. The strategy refuses to open only when a vol side needs more
one-minute bars than it has. It does not log on every book update.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from decimal import Decimal
from statistics import mean, pstdev
from typing import Deque, Literal, Sequence

import config
from logging_.structured_logger import logger
from research.fees import DEFAULT_TAKER_FEE_RATE
from research.strategies.base import StrategyContext
from research.strategies.overlays import apply_friday_flatten
from research.types import MarketEvent, StrategyIntent

_ZERO = Decimal("0")
_LEVEL_QUANT = Decimal("0.00000001")
_HUNDRED = Decimal("100")
_TWO = Decimal("2")
Mode = Literal["mean_reversion", "momentum"]
ExitSource = Literal["pct", "dollar", "vol"]

# Energy universe. Anything else is rejected here; a listed name the host does
# not have still 404s on GET /margin/markets/{ticker} in paper/run.
ALLOWED_TICKERS = config.ENERGY_TICKERS

# Energy contracts quote at 0.0001 (see recorded market snapshots).
DEFAULT_TICK_SIZE = Decimal("0.0001")
_BAR_MS = 60_000
DEFAULT_VOL_LOOKBACK = 60
DEFAULT_VOL_BAR_SECONDS = 60
DEFAULT_STOP_VOL_MULT = Decimal("1")
DEFAULT_TAKE_PROFIT_VOL_MULT = Decimal("2")

VOL_EXIT_FORMULA = (
    "one-minute simple returns r=(C_t-C_{t-1})/C_{t-1}; "
    "sigma = pstdev(last vol_lookback returns) * abs(entry mark), "
    "dollars per API contract (default 60 bars of 60s, not tick changes); "
    "stop = 1*sigma, take-profit = 2*sigma, floored up to max(tick, round-trip taker fee). "
    "A dollar flag wins over a percent flag. Percent is percent of the entry mark "
    "(3 means 3%)."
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


def _population_stdev(values: Sequence[Decimal]) -> Decimal:
    if len(values) < 2:
        raise ValueError("need at least 2 observations for population stdev")
    mu = sum(values, _ZERO) / Decimal(len(values))
    var = sum((d - mu) ** 2 for d in values) / Decimal(len(values))
    if var == 0:
        return _ZERO
    return var.sqrt()


def minute_return_vol_dollars(
    closes: Sequence[Decimal | float | str],
    lookback: int,
    entry_mark: Decimal,
) -> Decimal | None:
    """Dollar vol from the last ``lookback`` one-minute simple returns.

    σ = pstdev(r) * |entry_mark|, with r_t = (C_t - C_{t-1}) / C_{t-1}.
    Returns None when fewer than ``lookback`` returns with a positive previous
    close are available. Returns 0 when those returns are identical.
    """
    if lookback < 2:
        raise ValueError("vol_lookback must be at least 2 one-minute bars")
    window = [_as_decimal(x) for x in list(closes)[-(lookback + 1) :]]
    if len(window) < lookback + 1:
        return None
    returns: list[Decimal] = []
    for i in range(1, len(window)):
        prev = window[i - 1]
        if prev <= 0:
            return None
        returns.append((window[i] - prev) / prev)
    if len(returns) < lookback:
        return None
    return _population_stdev(returns) * abs(entry_mark)


def round_trip_taker_fee(entry_mark: Decimal, taker_fee_rate: Decimal) -> Decimal:
    """Dollars per API contract to cross the book in and out as a taker.

    Each side costs ``taker_fee_rate * |mark|`` (rate is a fraction of notional).
    """
    if taker_fee_rate <= 0:
        return _ZERO
    return _TWO * taker_fee_rate * abs(entry_mark)


def vol_exit_floor(entry_mark: Decimal, *, tick_size: Decimal, taker_fee_rate: Decimal) -> Decimal:
    """max(one tick, round-trip taker fee), in dollars per API contract."""
    tick = tick_size if tick_size > 0 else DEFAULT_TICK_SIZE
    return max(tick, round_trip_taker_fee(entry_mark, taker_fee_rate))


@dataclass(frozen=True)
class ExitLevels:
    """Levels locked for one position, in dollars per API contract."""

    take_profit: Decimal
    stop_loss: Decimal
    take_profit_source: ExitSource
    stop_loss_source: ExitSource
    take_profit_pct: Decimal | None
    stop_loss_pct: Decimal | None
    dollar_overrides_percent: bool
    realized_vol: Decimal | None
    take_profit_floored: bool
    stop_loss_floored: bool
    floor: Decimal | None


@dataclass(frozen=True)
class CommodityZScoreConfig:
    ticker: str = "KXWTIFUTURE"
    target_contracts: Decimal = Decimal("10")
    mode: Mode = "mean_reversion"
    lookback: int = 20
    z_enter: Decimal = Decimal("2")
    # Accepted for CLI compatibility. Does not flatten or gate the next entry.
    z_exit: Decimal = Decimal("0.5")
    # Accepted for CLI compatibility. An open position is not flattened on z.
    signal_exit: bool = False
    # Dollars per API contract. Wins over the percent flags when both are set.
    take_profit: Decimal | None = None
    stop_loss: Decimal | None = None
    # Percent of the entry mark. 3 means 3%, 5 means 5%.
    take_profit_pct: Decimal | None = None
    stop_loss_pct: Decimal | None = None
    vol_lookback: int = DEFAULT_VOL_LOOKBACK
    vol_bar_seconds: int = DEFAULT_VOL_BAR_SECONDS
    stop_vol_mult: Decimal = DEFAULT_STOP_VOL_MULT
    take_profit_vol_mult: Decimal = DEFAULT_TAKE_PROFIT_VOL_MULT
    tick_size: Decimal = DEFAULT_TICK_SIZE
    taker_fee_rate: Decimal = DEFAULT_TAKER_FEE_RATE
    friday_flatten: bool = True
    friday_flatten_minutes: float = 30.0
    skip_on_halt: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "ticker", normalize_energy_ticker(self.ticker))
        if self.take_profit is not None and self.take_profit <= 0:
            raise ValueError("take_profit must be a positive number of dollars per API contract")
        if self.stop_loss is not None and self.stop_loss <= 0:
            raise ValueError("stop_loss must be a positive number of dollars per API contract")
        if self.take_profit_pct is not None and self.take_profit_pct <= 0:
            raise ValueError("take_profit_pct must be a positive percent of the entry mark (3 means 3%)")
        if self.stop_loss_pct is not None and self.stop_loss_pct <= 0:
            raise ValueError("stop_loss_pct must be a positive percent of the entry mark (5 means 5%)")
        if self.vol_lookback < 2:
            raise ValueError("vol_lookback must be at least 2 one-minute bars")
        if self.vol_bar_seconds < 1:
            raise ValueError("vol_bar_seconds must be at least 1")
        if self.stop_vol_mult <= 0:
            raise ValueError("stop_vol_mult must be a positive multiplier")
        if self.take_profit_vol_mult <= 0:
            raise ValueError("take_profit_vol_mult must be a positive multiplier")
        if self.tick_size <= 0:
            raise ValueError("tick_size must be a positive number of dollars per API contract")
        if self.taker_fee_rate < 0:
            raise ValueError("taker_fee_rate must be >= 0")
        if self.mode not in ("mean_reversion", "momentum"):
            raise ValueError(f"mode must be mean_reversion or momentum, got {self.mode!r}")


class CommodityZScoreStrategy:
    """Own-price z-score. Returns target positions only."""

    name = "commodity_zscore"

    def __init__(self, config: CommodityZScoreConfig | None = None) -> None:
        self.config = config or CommodityZScoreConfig()
        self._history: Deque[Decimal | float] = deque(maxlen=max(5, self.config.lookback))
        self._minute_closes: Deque[tuple[int, Decimal]] = deque(maxlen=self.config.vol_lookback + 1)
        self._bar_bucket: int | None = None
        self._blocked_bucket: int | None = None
        self._side: int = 0  # +1 long, -1 short, 0 flat
        self._entry_price: Decimal | None = None
        self._entry_z: Decimal | None = None
        self._active_take_profit: Decimal | None = None
        self._active_stop_loss: Decimal | None = None
        self._tp_source: ExitSource | None = None
        self._sl_source: ExitSource | None = None
        self._tp_pct: Decimal | None = None
        self._sl_pct: Decimal | None = None
        self._entry_vol: Decimal | None = None
        self._tp_floored: bool = False
        self._sl_floored: bool = False
        self._exit_floor: Decimal | None = None
        self._dollar_overrides_percent: bool = False
        self._tick_size: Decimal = self.config.tick_size
        self._last_refusal: str | None = None
        self._logged_refusal: bool = False
        self._logged_entry: bool = False

    def on_event(self, event: MarketEvent, ctx: StrategyContext) -> StrategyIntent | None:
        cfg = self.config
        if event.ticker and event.ticker != cfg.ticker:
            return None
        self._note_market_facts(event)

        if cfg.skip_on_halt and ctx.halt_sources:
            self._blocked_bucket = self._bucket(event.ts_ms)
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
            self._observe_z_bar(event.ts_ms, mark)
            self._observe_minute(event.ts_ms, mark)
            z = self._zscore()
            intent = self._risk_exit(mark, event.ts_ms)
            # Flat book and flat strategy: z can open. It cannot flip or exit.
            if intent is None and self._side == 0 and ctx.position == _ZERO and z is not None:
                intent = self._signal(z, mark, event.ts_ms)

        intent = apply_friday_flatten(
            intent,
            ctx,
            flatten_minutes_before_close=cfg.friday_flatten_minutes,
            enabled=cfg.friday_flatten,
        )
        if intent is not None and intent.target_position == _ZERO:
            if "friday_flatten" in intent.reason or "session_closed" in intent.reason:
                self._blocked_bucket = self._bucket(event.ts_ms)
                self._clear_position_state()
        return intent

    def _note_market_facts(self, event: MarketEvent) -> None:
        payload = event.payload if isinstance(event.payload, dict) else {}
        market = payload.get("market") if isinstance(payload.get("market"), dict) else None
        raw = None
        if market is not None and market.get("tick_size") is not None:
            raw = market.get("tick_size")
        elif payload.get("tick_size") is not None:
            raw = payload.get("tick_size")
        if raw is None:
            return
        try:
            tick = Decimal(str(raw))
        except Exception:
            return
        if tick > 0:
            self._tick_size = tick

    def _bucket(self, ts_ms: int) -> int:
        ts = int(ts_ms)
        return (ts // _BAR_MS) * _BAR_MS

    def _observe_z_bar(self, ts_ms: int, mark: Decimal) -> None:
        """Keep one price per 1-minute bucket. Ticks replace that bar's close."""
        bucket = self._bucket(ts_ms)
        value = float(mark)
        if self._bar_bucket == bucket and self._history:
            self._history[-1] = value
            return
        self._history.append(value)
        self._bar_bucket = bucket

    def _observe_minute(self, ts_ms: int, mark: Decimal) -> None:
        bar_ms = self.config.vol_bar_seconds * 1000
        bucket = (int(ts_ms) // bar_ms) * bar_ms
        if self._minute_closes and self._minute_closes[-1][0] == bucket:
            self._minute_closes[-1] = (bucket, mark)
            return
        self._minute_closes.append((bucket, mark))

    def _zscore(self) -> Decimal | None:
        """Population z of the 1-minute marks. Lookback is in bars."""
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

    def _minute_close_prices(self) -> list[Decimal]:
        return [px for _, px in self._minute_closes]

    def _resolve_exits(self, entry: Decimal) -> ExitLevels | str:
        cfg = self.config
        need_vol = (cfg.take_profit is None and cfg.take_profit_pct is None) or (
            cfg.stop_loss is None and cfg.stop_loss_pct is None
        )
        sigma: Decimal | None = None
        floor: Decimal | None = None
        if need_vol:
            closes = self._minute_close_prices()
            sigma = minute_return_vol_dollars(closes, cfg.vol_lookback, entry)
            have = max(0, len(closes) - 1)
            if sigma is None:
                return (
                    f"refusing entry: not enough one-minute bars for realized vol "
                    f"(have {have} returns, need {cfg.vol_lookback}). "
                    f"Not using tick-to-tick changes. {VOL_EXIT_FORMULA}"
                )
            floor = vol_exit_floor(entry, tick_size=self._tick_size, taker_fee_rate=cfg.taker_fee_rate)

        tp_res = self._one_level(
            dollar=cfg.take_profit,
            pct=cfg.take_profit_pct,
            entry=entry,
            sigma=sigma,
            mult=cfg.take_profit_vol_mult,
            floor=floor,
        )
        if isinstance(tp_res, str):
            return tp_res
        sl_res = self._one_level(
            dollar=cfg.stop_loss,
            pct=cfg.stop_loss_pct,
            entry=entry,
            sigma=sigma,
            mult=cfg.stop_vol_mult,
            floor=floor,
        )
        if isinstance(sl_res, str):
            return sl_res
        tp, tp_src, tp_pct, tp_over, tp_floor = tp_res
        sl, sl_src, sl_pct, sl_over, sl_floor = sl_res
        return ExitLevels(
            take_profit=tp,
            stop_loss=sl,
            take_profit_source=tp_src,
            stop_loss_source=sl_src,
            take_profit_pct=tp_pct,
            stop_loss_pct=sl_pct,
            dollar_overrides_percent=tp_over or sl_over,
            realized_vol=sigma,
            take_profit_floored=tp_floor,
            stop_loss_floored=sl_floor,
            floor=floor if (tp_floor or sl_floor) else None,
        )

    def _one_level(
        self,
        *,
        dollar: Decimal | None,
        pct: Decimal | None,
        entry: Decimal,
        sigma: Decimal | None,
        mult: Decimal,
        floor: Decimal | None,
    ) -> tuple[Decimal, ExitSource, Decimal | None, bool, bool] | str:
        if dollar is not None:
            return dollar, "dollar", None, pct is not None, False
        if pct is not None:
            level = (pct / _HUNDRED) * entry
            if level <= 0:
                return (
                    "refusing entry: percent of a non-positive entry mark is not a "
                    "positive dollar take-profit or stop-loss."
                )
            return level, "pct", pct, False, False
        assert sigma is not None and floor is not None
        raw = (mult * sigma).quantize(_LEVEL_QUANT)
        if raw < floor:
            return floor, "vol", None, False, True
        return raw, "vol", None, False, False

    def _note_refusal(self, message: str) -> None:
        """Say why an entry was skipped. Once, not on every later book update."""
        self._last_refusal = message
        if self._logged_refusal:
            return
        self._logged_refusal = True
        logger.warning(
            "commodity_zscore " + message,
            ticker=self.config.ticker,
            minute_returns=max(0, len(self._minute_closes) - 1),
            vol_lookback=self.config.vol_lookback,
            units="dollars_per_api_contract",
        )

    def _log_levels(self, levels: ExitLevels) -> None:
        if self._logged_entry:
            return
        self._logged_entry = True
        logger.info(
            "commodity_zscore exits",
            ticker=self.config.ticker,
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
            units="dollars_per_api_contract",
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
            realized_vol=format(levels.realized_vol, "f") if levels.realized_vol is not None else None,
            floored=levels.take_profit_floored or levels.stop_loss_floored,
            take_profit_floored=levels.take_profit_floored,
            stop_loss_floored=levels.stop_loss_floored,
            floor=format(levels.floor, "f") if levels.floor is not None else None,
            tick_size=format(self._tick_size, "f"),
            round_trip_taker_fee=format(
                round_trip_taker_fee(self._entry_price or _ZERO, self.config.taker_fee_rate),
                "f",
            ),
            vol_lookback=self.config.vol_lookback,
            vol_bar_seconds=self.config.vol_bar_seconds,
        )

    def _lock_levels(self, levels: ExitLevels) -> None:
        self._active_take_profit = levels.take_profit
        self._active_stop_loss = levels.stop_loss
        self._tp_source = levels.take_profit_source
        self._sl_source = levels.stop_loss_source
        self._tp_pct = levels.take_profit_pct
        self._sl_pct = levels.stop_loss_pct
        self._entry_vol = levels.realized_vol
        self._tp_floored = levels.take_profit_floored
        self._sl_floored = levels.stop_loss_floored
        self._exit_floor = levels.floor
        self._dollar_overrides_percent = levels.dollar_overrides_percent
        self._last_refusal = None
        self._logged_refusal = False
        # One record per new position. Book updates do not lock again.
        self._logged_entry = False
        self._log_levels(levels)

    def _level_reason(self) -> str:
        tp_pct = f" {self._tp_pct}%" if self._tp_pct is not None else ""
        sl_pct = f" {self._sl_pct}%" if self._sl_pct is not None else ""
        return (
            f"take_profit={self._active_take_profit} ({self._tp_source}{tp_pct}) "
            f"stop_loss={self._active_stop_loss} ({self._sl_source}{sl_pct}) "
            "$/API contract"
        )

    def _risk_exit(self, mark: Decimal, ts_ms: int) -> StrategyIntent | None:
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
            self._blocked_bucket = self._bucket(ts_ms)
            self._clear_position_state()
            return StrategyIntent(_ZERO, reason, reduce_only=True)
        if pnl <= -self._active_stop_loss:
            reason = (
                f"stop_loss pnl={pnl} <= -{self._active_stop_loss} "
                f"$/API contract ({self._sl_source})"
            )
            self._blocked_bucket = self._bucket(ts_ms)
            self._clear_position_state()
            return StrategyIntent(_ZERO, reason, reduce_only=True)
        return None

    def _signal(self, z: Decimal, mark: Decimal, ts_ms: int) -> StrategyIntent | None:
        """Open a new position from z. Never called while a position is open."""
        cfg = self.config
        if self._side != 0:
            return None
        bucket = self._bucket(ts_ms)
        if self._blocked_bucket is not None and bucket == self._blocked_bucket:
            return None
        desired = self._desired_side(z)
        if desired == 0:
            return None

        resolved = self._resolve_exits(mark)
        if isinstance(resolved, str):
            self._note_refusal(resolved)
            return None

        reason = "momentum" if cfg.mode == "momentum" else "mean_reversion"
        self._side = desired
        self._entry_price = mark
        self._entry_z = z
        self._blocked_bucket = bucket
        self._lock_levels(resolved)
        qty = abs(cfg.target_contracts) * Decimal(desired)
        return StrategyIntent(qty, f"{reason} z={z} entry={mark} {self._level_reason()}")

    def _desired_side(self, z: Decimal) -> int:
        """Entry side from z when flat. An open position stays put."""
        if self._side != 0:
            return self._side
        cfg = self.config
        if abs(z) >= cfg.z_enter:
            if cfg.mode == "momentum":
                return 1 if z > 0 else -1
            return -1 if z > 0 else 1
        return 0

    def _clear_position_state(self) -> None:
        self._side = 0
        self._entry_price = None
        self._entry_z = None
        self._active_take_profit = None
        self._active_stop_loss = None
        self._tp_source = None
        self._sl_source = None
        self._tp_pct = None
        self._sl_pct = None
        self._entry_vol = None
        self._tp_floored = False
        self._sl_floored = False
        self._exit_floor = None
        self._dollar_overrides_percent = False
        # Allow the next entry to log once. Do not log the clear itself.
        self._logged_entry = False


def _mark_from_ctx(ctx: StrategyContext) -> Decimal | None:
    if ctx.mark is not None:
        return ctx.mark
    if ctx.best_bid is not None and ctx.best_ask is not None:
        return (ctx.best_bid + ctx.best_ask) / Decimal("2")
    return None
