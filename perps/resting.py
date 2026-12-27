"""Betting against large moves with resting orders. Frozen in docs/perps/rules/strategy-silver-resting.md."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from perps import reversal
from perps.backtest import FILL_COLUMNS, PAYMENT_COLUMNS, Result

HORIZON = 15  # minutes
WAIT = 5  # minutes an entry rests, and minutes of exit before crossing
HALF_LIFE = 1440
LOT = 0.01  # smallest order, contracts
MINUTE = 60_000_000_000
STRICT, TOUCH, MARKET = "strict", "touch", "market"


@dataclass(frozen=True)
class Costs:
    maker_bp: float
    taker_bp: float
    slippage_bp: float
    multiplier: float = 1.0


def signal(bars: pd.DataFrame, horizon: int = HORIZON) -> np.ndarray:
    """1 to buy, -1 to sell, 0 for nothing, at each minute close. Same measure as the study."""
    end = pd.DatetimeIndex(bars["end"])
    priced = bars["close"].notna().to_numpy()
    slot = ((end - end[0]) // pd.Timedelta(minutes=1)).to_numpy()
    s = reversal.Series("", "", slot[priced], end[priced].tz_localize(None).to_numpy(),
                        bars["close"].to_numpy()[priced], HALF_LIFE)
    path = pd.Series(np.cumsum(s.scaled()), index=s.slot)
    move = path.to_numpy() - path.reindex(s.slot - horizon).to_numpy()
    out = np.zeros(len(bars), dtype=int)
    out[priced] = np.where(np.abs(move) > reversal.LARGE * np.sqrt(horizon), -np.sign(np.nan_to_num(move)), 0)
    return out


class Tape:
    """Trades in time order, to ask what would have filled a resting order."""

    def __init__(self, trades: pd.DataFrame):
        self.time = pd.DatetimeIndex(trades["time"]).as_unit("ns").asi8
        self.price, self.count = trades["price"].to_numpy(), trades["count"].to_numpy()
        self.taker = trades["taker"].to_numpy()

    def fills(self, side: int, price: float, size: float, start: int, stop: int, touch: bool) -> list[tuple[int, float]]:
        """(time, quantity) for an order live from start until stop, one entry a minute."""
        a, b = np.searchsorted(self.time, [start, stop])
        beyond = (price - self.price[a:b]) * side
        hit = (self.taker[a:b] == -side) & ((beyond > -1e-9) if touch else (beyond > 1e-9))
        times, counts = self.time[a:b][hit], self.count[a:b][hit]
        if not len(times):
            return []
        got = np.diff(np.minimum(np.cumsum(counts), size), prepend=0.0)
        times, got = times[got > 0], got[got > 0]
        minute = (times - start) // MINUTE
        last = np.flatnonzero(np.r_[minute[1:] != minute[:-1], True])
        return list(zip(times[last].tolist(), np.add.reduceat(got, np.r_[0, last[:-1] + 1]).tolist(), strict=True))


def simulate(bars: pd.DataFrame, trades: pd.DataFrame, funding: pd.DataFrame, costs: Costs, mode: str = STRICT,
             delay: int = 0, capital: float = 10_000.0, tick: float = 0.0001, name: str = "KXSILVERPERP",
             wanted: np.ndarray | None = None) -> tuple[Result, pd.DataFrame]:
    """Run the rule. Also returns every entry order: when, side, price, size asked and filled."""
    end = pd.DatetimeIndex(bars["end"]).as_unit("ns")
    ends, bid, ask = end.asi8, bars["bid_close"].to_numpy(), bars["ask_close"].to_numpy()
    where = {t: i for i, t in enumerate(ends.tolist())}
    quoted = np.isfinite(bid) & np.isfinite(ask)
    wanted = signal(bars) if wanted is None else wanted
    tape = Tape(trades)
    pay = funding.sort_values("time")
    pay_at, pay_rate = pd.DatetimeIndex(pay["time"]).as_unit("ns").asi8, pay["rate"].to_numpy()
    pay_mark = pay["mark"].to_numpy()
    fills, payments, orders = [], [], []
    cash, mult = capital, costs.multiplier

    def maker(time, quantity, price):
        nonlocal cash
        fee = abs(quantity) * price * costs.maker_bp / 1e4 * mult
        cash -= quantity * price + fee
        fills.append((time, name, quantity, price, price, fee, 0.0, 0.0, "resting"))

    def taker(i, quantity, reason):
        nonlocal cash
        middle = (bid[i] + ask[i]) / 2
        half, slip = (ask[i] - bid[i]) / 2 * mult, middle * costs.slippage_bp / 1e4 * mult
        price = middle + np.sign(quantity) * (half + slip)
        fee, size = abs(quantity) * price * costs.taker_bp / 1e4 * mult, abs(quantity)
        cash -= quantity * price + fee
        fills.append((ends[i], name, quantity, middle, price, fee, size * half, size * slip, reason))

    signals = np.flatnonzero(wanted)
    free = ends[0]  # the first moment a new order may be placed
    while True:
        k = np.searchsorted(ends[signals], free)
        if k >= len(signals) or cash <= 0:
            break
        i = signals[k]
        side, at = int(wanted[i]), int(ends[i])
        free = at + MINUTE
        j = where.get(at + delay * MINUTE)
        if j is None or not quoted[j]:
            continue
        start = int(ends[j])
        size = np.floor(cash / ((bid[j] + ask[j]) / 2) / LOT) * LOT
        first_fill, held = len(fills), 0.0
        price = bid[j] if side > 0 else ask[j]
        if mode == MARKET:
            taker(j, side * size, "market")
            held = size
        else:
            for time, quantity in tape.fills(side, price, size, start, start + WAIT * MINUTE, mode == TOUCH):
                maker(time, side * quantity, price)
                held += quantity
        orders.append((at, side, price, size, held))
        if held < LOT / 2:
            # The order still occupies the account until it is cancelled.
            free = max(free, start + WAIT * MINUTE)
            continue
        leave = start + HORIZON * MINUTE
        m = int(np.searchsorted(ends, leave))
        while held > LOT / 2 and m < len(ends):
            if quoted[m]:
                now = int(ends[m])
                if mode == MARKET or now >= leave + WAIT * MINUTE:
                    taker(m, -side * held, "market" if mode == MARKET else "forced")
                    held, done = 0.0, now
                else:
                    price = ask[m] if side > 0 else bid[m]
                    for time, quantity in tape.fills(-side, price, held, now, now + MINUTE, mode == TOUCH):
                        maker(time, -side * quantity, price)
                        held, done = held - quantity, time
            m += 1
        if held > LOT / 2:  # the data ended first
            last = int(np.flatnonzero(quoted)[-1])
            taker(last, -side * held, "end")
            done = int(ends[last])
        # Funding on what was held at each payment inside the trade.
        mine = [(f[0], f[2]) for f in fills[first_fill:]]
        for p in range(np.searchsorted(pay_at, mine[0][0], "right"), np.searchsorted(pay_at, done, "right")):
            position = sum(q for t, q in mine if t < pay_at[p])
            each = np.floor(abs(pay_rate[p]) * pay_mark[p] / tick + 1e-9) * tick
            paid = np.sign(pay_rate[p]) * position * each
            if paid:
                cash -= paid
                payments.append((pd.Timestamp(pay_at[p], tz="UTC"), name, paid))
        free = max(free, done)

    table = pd.DataFrame(fills, columns=FILL_COLUMNS)
    table["time"] = pd.to_datetime(table["time"], utc=True)
    paid = pd.DataFrame(payments, columns=PAYMENT_COLUMNS)
    result = Result(equity(end, bars["close"], table, paid, capital), table, paid, 0.0, 0, [name])
    result.price_moves = result.equity.iloc[-1] - capital + table[["fee", "spread", "slippage"]].sum().sum() + paid["paid"].sum()
    placed = pd.DataFrame(orders, columns=["time", "side", "price", "size", "filled"])
    placed["time"] = pd.to_datetime(placed["time"], utc=True)
    return result, placed


def equity(end: pd.DatetimeIndex, mid: pd.Series, fills: pd.DataFrame, paid: pd.DataFrame, capital: float) -> pd.Series:
    """Account value at each minute close, open positions at the mid."""
    at = pd.DatetimeIndex(fills["time"]).as_unit("ns").asi8
    flows = np.r_[0.0, np.cumsum(-fills["quantity"] * fills["price"] - fills["fee"])]
    held = np.r_[0.0, np.cumsum(fills["quantity"])]
    paid_at = pd.DatetimeIndex(pd.to_datetime(paid["time"], utc=True)).as_unit("ns").asi8
    out = np.r_[0.0, np.cumsum(paid["paid"].to_numpy(dtype=float))]
    n = np.searchsorted(at, end.asi8, "right")
    value = capital + flows[n] + held[n] * mid.ffill().bfill().to_numpy() - out[np.searchsorted(paid_at, end.asi8, "right")]
    first = end[0] - pd.Timedelta(minutes=1)
    return pd.Series(np.r_[capital, value], index=pd.DatetimeIndex([first, *end], name="time"), name="equity")
