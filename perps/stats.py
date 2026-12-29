"""Results with honest ranges: whole weeks are resampled, never single trades."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd

from perps.backtest import Result

DAYS_A_YEAR = 365.25
MIN_WEEKS = 4


def _week_draws(times, columns: np.ndarray, draws: int, seed: int) -> np.ndarray | None:
    """Column sums for each resample of whole calendar weeks: (draws, columns)."""
    weeks = pd.DatetimeIndex(times).tz_localize(None).to_period("W")
    totals = pd.DataFrame(columns).groupby(np.asarray(weeks)).sum().to_numpy()
    if len(totals) < MIN_WEEKS:
        return None
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(totals), (draws, len(totals)))
    return totals[picks].sum(axis=1)


def few_weeks_factor(weeks: int) -> float:
    """How much wider a 95% range must be when it rests on few weeks.

    Resampling k weeks gives ranges that are too narrow for small k. On random
    trades over six weeks of gas data the plain range held the truth 82% of the
    time, not 95%. This applies Student's t in place of the normal, plus the
    k / (k - 1) variance correction.
    """
    v, z = weeks - 1, 1.959964
    t = (z + (z**3 + z) / (4 * v) + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * v**2)
         + (3 * z**7 + 19 * z**5 + 17 * z**3 - 15 * z) / (384 * v**3))
    return t / z * np.sqrt(weeks / v)


def few_weeks_range(values: np.ndarray, point: float, weeks: int) -> tuple[float, float]:
    low, high = np.nanpercentile(values, [2.5, 97.5])
    k = few_weeks_factor(weeks)
    return float(point + (low - point) * k), float(point + (high - point) * k)


def count_weeks(times) -> int:
    return pd.DatetimeIndex(times).tz_localize(None).to_period("W").nunique()


def weekly_range(frame: pd.DataFrame, when: str, value: str, draws: int = 2000,
                 seed: int = 0) -> tuple[float, float]:
    """95% range of the mean of ``value``."""
    v = frame[value].to_numpy(dtype=float)
    sums = _week_draws(frame[when], np.column_stack([v, np.ones_like(v)]), draws, seed)
    if sums is None:
        return np.nan, np.nan
    return few_weeks_range(sums[:, 0] / sums[:, 1], v.mean(), count_weeks(frame[when]))


def daily_returns(equity: pd.Series) -> pd.Series:
    """Calendar-day returns. Days a market is closed count as zero."""
    first = pd.Series([equity.iloc[0]], index=[equity.index[0].normalize() - pd.Timedelta(days=1)])
    # Stamped at candle end, so midnight belongs to the day that just finished.
    days = equity.iloc[1:].groupby((equity.index[1:] - pd.Timedelta(1, "ns")).normalize()).last()
    days = pd.concat([first, days.asfreq("D").ffill()])
    alive = days.shift(1) > 0
    return (days / days.shift(1) - 1)[alive]


def sharpe(returns: pd.Series, draws: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    """Annual Sharpe ratio with its 95% range. Cash is assumed to earn nothing."""
    r = returns.to_numpy()

    def ratio(n, total, squares):
        mean = total / n
        spread = np.sqrt(np.maximum(squares / n - mean**2, 0))
        return np.divide(mean, spread, out=np.full_like(mean, np.nan), where=spread > 1e-12) * np.sqrt(DAYS_A_YEAR)

    point = ratio(*np.array([[len(r)], [r.sum()], [(r**2).sum()]], dtype=float))[0]
    sums = _week_draws(returns.index, np.column_stack([np.ones_like(r), r, r**2]), draws, seed)
    if sums is None:
        return point, np.nan, np.nan
    return point, *few_weeks_range(ratio(*sums.T), point, count_weeks(returns.index))


def part(equity: pd.Series, start=None, end=None) -> pd.Series:
    """Equity over a period, beginning with the last value before it."""
    if start is not None:
        equity = equity[max(equity.index.searchsorted(start, "right") - 1, 0):]
    return equity if end is None else equity[equity.index <= end]


def summary(equity: pd.Series) -> dict[str, float]:
    returns = daily_returns(equity)
    years = (equity.index[-1] - equity.index[0]) / pd.Timedelta(days=DAYS_A_YEAR)
    growth = equity.iloc[-1] / equity.iloc[0]
    point, low, high = sharpe(returns)
    return {
        "years": years,
        "total_return": growth - 1,
        "return_a_year": growth ** (1 / years) - 1 if growth > 0 else -1.0,
        "sharpe": point, "sharpe_low95": low, "sharpe_high95": high,
        "worst_fall": (equity / equity.cummax() - 1).min(),
    }


def by_period(equity: pd.Series, period: str = "Q") -> pd.Series:
    """Compounded return in each quarter ("Q") or year ("Y")."""
    returns = daily_returns(equity)
    label = returns.index.tz_localize(None).to_period(period)
    return (1 + returns).groupby(label).prod() - 1


def trade_table(result: Result) -> pd.DataFrame:
    """One row per position from flat to flat, in bp of its largest size.

    gross_bp is the move at mid prices; net_bp is after every cost and funding.
    A fill that flips the side closes one trade and opens the next.
    """
    rows = []
    for market, fills in result.fills.groupby("market", sort=False):
        paid = result.payments[result.payments["market"] == market]
        paid_at, paid_sum = pd.DatetimeIndex(pd.to_datetime(paid["time"], utc=True)), np.r_[0.0, paid["paid"].cumsum()]
        held = gross = cost = size = 0.0
        last = opened = None

        def close(time, held_side, held_size):
            # Payments after opening, up to and including the closing moment.
            a, b = paid_at.searchsorted(opened, "right"), paid_at.searchsorted(time, "right")
            funding = paid_sum[b] - paid_sum[a]
            size = held_size or np.nan  # a position worth nothing has no return
            rows.append({"market": market, "opened": opened, "closed": time, "side": held_side,
                         "size": size, "gross_bp": gross / size * 1e4, "cost_bp": cost / size * 1e4,
                         "funding_bp": funding / size * 1e4,
                         "net_bp": (gross - cost - funding) / size * 1e4})

        for f in fills.itertuples(index=False):
            costs = f.fee + f.spread + f.slippage
            if held:
                gross += held * (f.mid - last)
            after = held + f.quantity
            if abs(after) < 1e-9 * max(abs(held), abs(f.quantity)):
                after = 0.0
            if held and after * held <= 0 and f.quantity:
                share = abs(held) / abs(f.quantity)  # the part that closes
                cost += costs * share
                close(f.time, int(np.sign(held)), size)
                gross = cost = size = 0.0
                costs *= 1 - share
                held = 0.0
            if after and not held:
                opened = f.time
            cost += costs if after else 0.0
            held, last = after, f.mid
            size = max(size, abs(held) * f.mid)
    columns = ["market", "opened", "closed", "side", "size", "gross_bp", "cost_bp", "funding_bp", "net_bp"]
    return pd.DataFrame(rows, columns=columns).sort_values("opened", ignore_index=True)


def assert_causal(signal: Callable[[pd.DataFrame], pd.DataFrame], frame: pd.DataFrame,
                  cuts: int = 8) -> None:
    """A signal must not change when later rows are removed."""
    full = signal(frame)
    for n in np.linspace(len(frame) // 3, len(frame) - 1, cuts, dtype=int):
        part = signal(frame.iloc[:n])
        if part.empty:
            continue
        pd.testing.assert_frame_equal(part, full.loc[: part.index[-1]], obj=f"signal at row {n}")


def best_of_many(returns: pd.DataFrame, tries: int, draws: int = 5000, seed: int = 0) -> pd.Series:
    """Chance that the best of all the rules tried would do this well with no edge at all.

    One column of daily returns per rule. Whole weeks are drawn together, so rules that
    move alike count as less than separate tries. If only some of the ``tries`` rules are
    given, the missing ones are allowed for by multiplying up, which errs on the safe side.
    """
    values = returns.to_numpy(dtype=float)
    n, k = values.shape
    weeks = np.asarray(pd.DatetimeIndex(returns.index).tz_localize(None).to_period("W"))
    totals = pd.DataFrame(values - values.mean(axis=0)).groupby(weeks).sum().to_numpy()
    error = np.sqrt((totals**2).sum(axis=0))
    error = np.where(error > 0, error, np.inf)
    rng = np.random.default_rng(seed)
    best = np.array([(totals[rng.integers(0, len(totals), len(totals))].sum(axis=0) / error).max()
                     for _ in range(draws)])
    score = values.mean(axis=0) * n / error
    chance = np.array([(best >= s).mean() for s in score]) * max(tries / k, 1.0)
    return pd.Series(np.minimum(chance, 1.0), index=returns.columns)
