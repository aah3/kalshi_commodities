"""Event-by-event backtest for perps. Sends nothing anywhere.

A decision made at time T uses candles that closed by T. It trades at the open of
the next candle that has quotes: buys at the ask, sells at the bid. At each candle
the order of events is funding, contract rolls, orders, liquidation check, mark.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

LEVERAGE_LIMIT = 2.0
UNQUOTED_HALF_SPREAD = 0.0025  # charged when a liquidation finds no usable quote
FILL_COLUMNS = ["time", "market", "quantity", "mid", "price", "fee", "spread", "slippage", "reason"]
PAYMENT_COLUMNS = ["time", "market", "paid"]


@dataclass(frozen=True)
class Config:
    capital: float = 10_000.0
    max_leverage: float = LEVERAGE_LIMIT
    slippage_bp: float = 0.0  # a side, on top of the spread
    cost_multiplier: float = 1.0  # scales fees, spread and slippage together
    trim_band: float = 0.1  # cut back once drift passes the cap by this share

    def __post_init__(self):
        if not 0 < self.max_leverage <= LEVERAGE_LIMIT:
            raise ValueError(f"leverage must be above 0 and at most {LEVERAGE_LIMIT}")


@dataclass
class Market:
    """One market's candles and terms.

    bars: start, end, bid_open, ask_open, bid_close, ask_close, close (mid, for
    marking), low, high (worst marks inside the candle) and optionally roll.
    funding: time, rate and optionally mark and against. Positive means longs pay.
    funding_tick: Kalshi cuts each contract's payment down to $0.0001.
    """

    bars: pd.DataFrame
    taker_bp: float
    maintenance: float  # liquidated once equity falls to this share of notional
    funding: pd.DataFrame | None = None
    funding_tick: float = 0.0


@dataclass
class Result:
    equity: pd.Series  # after costs, marked at the mid, stamped at candle end
    fills: pd.DataFrame
    payments: pd.DataFrame  # funding; positive = paid out
    price_moves: float
    liquidations: int
    markets: list[str] = field(default_factory=list)

    def parts(self) -> dict[str, float]:
        """Net profit split into price moves and each cost."""
        start = self.equity.iloc[0]
        return {
            "net": self.equity.iloc[-1] - start,
            "price_moves": self.price_moves,
            "fees": self.fills["fee"].sum(),
            "spread": self.fills["spread"].sum(),
            "slippage": self.fills["slippage"].sum(),
            "funding": self.payments["paid"].sum(),
        }


def bars_from_prices(prices: pd.DataFrame, spread_bp: float) -> pd.DataFrame:
    """Candles with no quotes: put an assumed spread around open and close."""
    half = spread_bp / 2e4
    out = prices[["start", "end", "low", "high", "close"]].copy()
    for when in ("open", "close"):
        out[f"bid_{when}"] = prices[when] * (1 - half)
        out[f"ask_{when}"] = prices[when] * (1 + half)
    if "roll" in prices:
        out["roll"] = prices["roll"]
    return out


def funding_against(times: pd.DataFrame, rate: float) -> pd.DataFrame:
    """Stress case: at each funding time, whoever holds pays ``rate``."""
    return times.assign(rate=abs(rate), against=True)


def random_direction(targets: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Same sizes and times, coin-flip side: what the rule's costs alone do.

    One flip covers each run of weeks on the same side, so turnover stays similar.
    """
    rng = np.random.default_rng(seed)
    out = targets.copy()
    for name in targets:
        side = np.sign(targets[name].fillna(0.0))
        spell = (side != side.shift()).cumsum().to_numpy() - 1
        out[name] = targets[name].abs() * rng.choice([-1.0, 1.0], spell.max() + 1)[spell]
    return out


class _Side:
    """One market's data as plain lists, with its live position."""

    def __init__(self, name: str, market: Market, times: pd.DatetimeIndex):
        bars = market.bars.sort_values("start")
        if bars["start"].duplicated().any():
            raise ValueError(f"{name}: duplicate candles")
        row = pd.Series(np.arange(len(bars)), index=pd.DatetimeIndex(bars["start"])).reindex(times)
        self.row = row.fillna(-1).astype(int).tolist()
        cols = ("bid_open", "ask_open", "bid_close", "ask_close", "close", "low", "high")
        for col in cols:
            setattr(self, col, bars[col].to_numpy(dtype=float).tolist())
        self.roll = bars["roll"].tolist() if "roll" in bars else None
        self.name, self.market = name, market
        self.funding: list[tuple] = []
        if market.funding is not None and len(market.funding):
            f = market.funding.sort_values("time")
            f = f[f["time"] > times[0]]
            marks = f["mark"] if "mark" in f else pd.Series(np.nan, f.index)
            against = f["against"] if "against" in f else pd.Series(False, f.index)
            self.funding = list(zip(f["time"], f["rate"], marks, against, strict=True))
        self.next_funding = 0
        self.position = 0.0
        self.mark = np.nan  # last valid mid
        self.want: float | None = None
        self.reason = ""

    @property
    def value(self) -> float:
        return self.position * self.mark if self.position else 0.0


class _Account:
    def __init__(self, config: Config):
        self.config = config
        self.cash = config.capital
        self.fills: list[tuple] = []
        self.payments: list[tuple] = []
        self.price_moves = 0.0

    def trade(self, side: _Side, time, quantity: float, bid: float, ask: float, reason: str,
              legs: int = 1) -> None:
        """Trade across the spread. A roll is two legs that leave the position as it was."""
        mult = self.config.cost_multiplier
        middle, half = (bid + ask) / 2, (ask - bid) / 2 * mult
        slip = middle * self.config.slippage_bp / 1e4 * mult
        size, sign = abs(quantity), np.sign(quantity)
        # A roll sells one leg and buys the other, so its average price is the mid.
        price = middle if reason == "roll" else middle + sign * (half + slip)
        fee = legs * size * price * side.market.taker_bp / 1e4 * mult
        spread, slippage = legs * size * half, legs * size * slip
        moved = 0.0 if reason == "roll" else quantity
        self.price_moves += side.position * (middle - side.mark) if side.position else 0.0
        self.cash -= moved * middle + spread + slippage + fee
        side.position += moved
        side.mark = middle
        self.fills.append((time, side.name, moved, middle, price, fee, spread, slippage, reason))

    def remark(self, side: _Side, mark: float) -> None:
        if mark == mark:  # not NaN
            if side.position:
                self.price_moves += side.position * (mark - side.mark)
            side.mark = mark

    def pay_funding(self, side: _Side, until) -> None:
        events = side.funding
        while side.next_funding < len(events) and events[side.next_funding][0] <= until:
            time, rate, mark, against = events[side.next_funding]
            side.next_funding += 1
            if not side.position or not rate:
                continue
            per_contract = abs(rate) * (mark if mark == mark else side.mark)
            tick = side.market.funding_tick
            if tick:
                per_contract = np.floor(per_contract / tick + 1e-9) * tick
            sign = 1.0 if against else np.sign(rate) * np.sign(side.position)
            paid = sign * per_contract * abs(side.position)
            self.cash -= paid
            self.payments.append((time, side.name, paid))


def _set_targets(row, sides: list[_Side], equity: float, config: Config) -> None:
    """Turn target weights into contracts, using only marks already seen."""
    chosen = [(s, w) for s, w in zip(sides, row, strict=True) if w == w and s.mark == s.mark]
    names = {s.name for s, _ in chosen}
    others = sum(abs(s.value) for s in sides if s.name not in names) / equity
    gross = sum(abs(w) for _, w in chosen)
    room = max(config.max_leverage - others, 0.0)
    scale = min(1.0, room / gross) if gross else 1.0
    for side, weight in chosen:
        side.want, side.reason = weight * scale * equity / side.mark, "target"


def run(markets: Mapping[str, Market], targets: pd.DataFrame, config: Config = Config()) -> Result:
    """Follow ``targets``: signed share of equity per market, indexed by decision time.

    A missing value leaves that market alone. Everything is closed at the last candle.
    """
    unknown = set(targets.columns) - set(markets)
    if unknown:
        raise ValueError(f"no data for {sorted(unknown)}")
    if not targets.index.is_monotonic_increasing or targets.index.has_duplicates:
        raise ValueError("decision times must be sorted and unique")
    starts = [pd.DatetimeIndex(m.bars["start"]) for m in markets.values()]
    lengths = {(m.bars["end"] - m.bars["start"]).iloc[0] for m in markets.values()}
    if len(lengths) != 1:
        raise ValueError("all markets need the same candle length")
    step = lengths.pop()
    times = starts[0]
    for other in starts[1:]:
        times = times.union(other)
    times = times.sort_values()
    sides = [_Side(name, m, times) for name, m in markets.items()]
    account = _Account(config)
    weights = targets.reindex(columns=list(markets)).to_numpy(dtype=float).tolist()
    # First candle that starts at or after each decision.
    due = np.searchsorted(times.asi8, targets.index.as_unit(times.unit).asi8, side="left").tolist()

    equity, curve, liquidations, stopped, d = config.capital, [], 0, False, 0
    for t, time in enumerate(times):
        for side in sides:
            account.pay_funding(side, time)
        equity = account.cash + sum(s.value for s in sides)
        while d < len(due) and due[d] <= t:
            if not stopped and equity > 0:
                _set_targets(weights[d], sides, equity, config)
            d += 1
        for side in sides:
            r = side.row[t]
            if r < 0:
                continue
            bid, ask = side.bid_open[r], side.ask_open[r]
            if side.roll is not None and side.roll[r] and side.position:
                account.trade(side, time, side.position, bid, ask, "roll", legs=2)
            if side.want is None:
                continue
            change = side.want - side.position
            quoted = bid == bid and ask == ask
            if change and not quoted:
                continue  # no quote to trade at: wait for the next candle
            if change:
                account.trade(side, time, change, bid, ask, side.reason)
                side.position = side.want  # exact, so a close leaves nothing behind
            side.want = None

        if any(s.position for s in sides):
            worst = notional = 0.0
            for side in sides:
                r = side.row[t]
                if not side.position:
                    continue
                edge = np.nan if r < 0 else side.low[r] if side.position > 0 else side.high[r]
                edge = edge if edge == edge else side.mark
                worst += side.position * edge
                notional += abs(side.position * edge) * side.market.maintenance
            if account.cash + worst <= notional:
                liquidations += 1
                for side in sides:
                    r = side.row[t]
                    if side.position and r >= 0:
                        edge = side.low[r] if side.position > 0 else side.high[r]
                        edge = edge if edge == edge else side.mark
                        half = (side.ask_open[r] - side.bid_open[r]) / 2
                        half = half if half == half else edge * UNQUOTED_HALF_SPREAD
                        account.trade(side, time, -side.position, edge - half, edge + half, "liquidation")
                        side.position = 0.0
                    side.want = None

        for side in sides:
            if side.row[t] >= 0:
                account.remark(side, side.close[side.row[t]])
        equity = account.cash + sum(s.value for s in sides)
        curve.append(equity)
        if equity <= 0:
            stopped = True
            for side in sides:
                side.want = 0.0 if side.position else None
                side.reason = "stopped"
        else:
            gross = sum(abs(s.value) for s in sides)
            if gross > config.max_leverage * (1 + config.trim_band) * equity:
                cut = config.max_leverage * equity / gross
                for side in sides:
                    if side.position and side.want is None:
                        side.want, side.reason = side.position * cut, "trim"

    last = times[-1] + step
    for side in sides:
        account.pay_funding(side, last)
        if side.position:
            bid = next((b for b in reversed(side.bid_close) if b == b), np.nan)
            ask = next((a for a in reversed(side.ask_close) if a == a), np.nan)
            account.trade(side, last, -side.position, bid, ask, "end")
            side.position = 0.0
    curve[-1] = account.cash + sum(s.value for s in sides)

    index = pd.DatetimeIndex([times[0], *(times + step)], name="time")
    return Result(
        equity=pd.Series([config.capital, *curve], index=index, name="equity"),
        fills=pd.DataFrame(account.fills, columns=FILL_COLUMNS),
        payments=pd.DataFrame(account.payments, columns=PAYMENT_COLUMNS),
        price_moves=account.price_moves, liquidations=liquidations, markets=list(markets),
    )


def limit_orders(bars: pd.DataFrame, orders: pd.DataFrame, maker_bp: float,
                 markout: pd.Timedelta) -> pd.DataFrame:
    """What happens to resting orders: filled, missed or rejected.

    orders: placed, side (1 buy, -1 sell), price, expires. A fill needs a trade
    strictly through the price, since a touch says nothing about our place in the
    queue. An order that would take is rejected.

    later_bp is the move in the order's favour from its price: ``markout`` after a
    fill, or by expiry for a miss. Fills are usually the worse half, so read both.
    """
    starts = pd.DatetimeIndex(bars["start"])
    ends = pd.DatetimeIndex(bars["end"])
    low, high = bars["trade_low"].to_numpy(), bars["trade_high"].to_numpy()
    close = bars["close"].to_numpy()

    def move(order, when) -> float:
        i = ends.searchsorted(when, side="right") - 1
        return order.side * (close[i] / order.price - 1) * 1e4 if i >= 0 else np.nan

    rows = []
    for order in orders.itertuples(index=False):
        first, stop = starts.searchsorted(order.placed), starts.searchsorted(order.expires)
        status, time = "missed", pd.NaT
        if first < len(bars):
            touch = bars["ask_open"].iloc[first] if order.side > 0 else bars["bid_open"].iloc[first]
            if (touch - order.price) * order.side <= 0:
                status = "rejected"
        if status == "missed":
            window = slice(first, stop)
            through = low[window] < order.price if order.side > 0 else high[window] > order.price
            hit = np.flatnonzero(through)
            if len(hit):
                status, time = "filled", starts[first + hit[0]]
        later = {"filled": lambda o: move(o, time + markout),
                 "missed": lambda o: move(o, o.expires), "rejected": lambda o: np.nan}[status](order)
        rows.append({**order._asdict(), "status": status, "time": time, "later_bp": later,
                     "fee_bp": maker_bp if status == "filled" else 0.0})
    return pd.DataFrame(rows)
