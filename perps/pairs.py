"""Pairs trading by cointegration and by copula. Frozen in docs/perps/rules/strategy-pairs.md.

Every month a new book is fitted on the past 12 months and traded for the next 6, so six
books run at once. A side of +1 is long the first market and short the second.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import optimize, special, stats
from statsmodels.tsa.stattools import coint

from perps.ratio import FORMATION_MONTHS, TRADING_MONTHS, follow

PAIRS = {
    "wti-brent": ("KXWTIFUTURE", "KXBRENTFUTURE"),
    "gold-silver": ("KXGOLDPERP", "KXSILVERPERP"),
    "gasoline-wti": ("KXRBOBFUTURE", "KXWTIFUTURE"),
    "diesel-wti": ("KXDIESELFUTURE", "KXWTIFUTURE"),
    "btc-eth": ("KXBTCPERP", "KXETHPERP"),
}
METHODS = {"I": "Cointegration", "U": "Copula", "Q": "Cointegration on quoted prices"}
LONG_FORMATION = 36  # months; rule Q learns from all past prices, at least this many
ENTRY = 2.0  # standard deviations
SIGNIFICANCE = 0.05
INDEX_ENTRY = 0.5
EDGE = 1e-6
MARGINALS = {"normal": stats.norm, "logistic": stats.logistic, "extreme value": stats.gumbel_r,
             "generalised extreme value": stats.genextreme}


# Cointegration

@dataclass(frozen=True)
class Link:
    """log(first) = level + hedge x log(second) + gap."""

    level: float
    hedge: float
    spread: float  # standard deviation of the gap
    pvalue: float  # Engle-Granger: chance of so steady a gap with no link

    @property
    def tradable(self) -> bool:
        return self.pvalue < SIGNIFICANCE and self.hedge > 0 and self.spread > 0

    def gap(self, prices: pd.DataFrame) -> np.ndarray:
        a, b = np.log(prices.to_numpy()).T
        return (a - self.level - self.hedge * b) / self.spread


def fit_link(formation: pd.DataFrame) -> Link:
    a, b = np.log(formation.to_numpy()).T
    hedge, level = np.polyfit(b, a, 1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # perfectly collinear made-up prices
        pvalue = coint(a, b, trend="c", autolag="aic")[1]
    return Link(level, hedge, (a - level - hedge * b).std(ddof=1), pvalue)


# Copula

def _t_density(u, v, rho, nu):
    x, y = special.stdtrit(nu, u), special.stdtrit(nu, v)
    left = 1 - rho**2
    joint = -np.log(2 * np.pi) - 0.5 * np.log(left) - (nu + 2) / 2 * np.log1p((x**2 - 2 * rho * x * y + y**2) / (nu * left))
    return joint - stats.t.logpdf(x, nu) - stats.t.logpdf(y, nu)


def _t_given(u, v, rho, nu):
    x, y = special.stdtrit(nu, u), special.stdtrit(nu, v)
    return special.stdtr(nu + 1, (x - rho * y) / np.sqrt((nu + y**2) * (1 - rho**2) / (nu + 1)))


def _clayton_density(u, v, a):
    return np.log1p(a) - (1 + a) * (np.log(u) + np.log(v)) - (2 + 1 / a) * np.log(u**-a + v**-a - 1)


def _clayton_given(u, v, a):
    return v ** (-a - 1) * (u**-a + v**-a - 1) ** (-1 / a - 1)


def _gumbel_density(u, v, a):
    x, y = -np.log(u), -np.log(v)
    s = x**a + y**a
    w = s ** (1 / a)
    return -w + x + y + (a - 1) * (np.log(x) + np.log(y)) + (1 / a - 2) * np.log(s) + np.log(w + a - 1)


def _gumbel_given(u, v, a):
    x, y = -np.log(u), -np.log(v)
    s = x**a + y**a
    return np.exp(-(s ** (1 / a))) * s ** (1 / a - 1) * y ** (a - 1) / v


# Name: log density, P(first <= u | second = v), range of the parameter, rotated by 180 degrees.
ONE_NUMBER = {
    "Clayton": (_clayton_density, _clayton_given, (0.01, 30.0), False),
    "rotated Clayton": (_clayton_density, _clayton_given, (0.01, 30.0), True),
    "Gumbel": (_gumbel_density, _gumbel_given, (1.001, 30.0), False),
    "rotated Gumbel": (_gumbel_density, _gumbel_given, (1.001, 30.0), True),
}


def given(family: str, params: tuple, u, v):
    """P(first <= u | second = v)."""
    if family == "Student t":
        return _t_given(u, v, *params)
    _, conditional, _, rotated = ONE_NUMBER[family]
    return 1 - conditional(1 - u, 1 - v, *params) if rotated else conditional(u, v, *params)


def fit_copula(u: np.ndarray, v: np.ndarray) -> tuple[str, tuple]:
    """Family with the lowest AIC."""
    tau = stats.kendalltau(u, v)[0]
    rho = float(np.clip(np.sin(np.pi / 2 * tau), -0.999, 0.999))
    best = optimize.minimize_scalar(lambda n: -_t_density(u, v, rho, np.exp(n)).sum(),
                                    bounds=(np.log(2.1), np.log(100)), method="bounded")
    found = {"Student t": (2 * best.fun + 4, (rho, float(np.exp(best.x))))}
    if tau > 0:  # the others only describe markets that move together
        for name, (density, _, bounds, rotated) in ONE_NUMBER.items():
            x, y = (1 - u, 1 - v) if rotated else (u, v)
            best = optimize.minimize_scalar(lambda a, d=density, x=x, y=y: -d(x, y, a).sum(), bounds=bounds, method="bounded")
            if np.isfinite(best.fun):
                found[name] = (2 * best.fun + 2, (float(best.x),))
    name = min(found, key=lambda k: found[k][0])
    return name, found[name][1]


def fit_marginal(returns: np.ndarray):
    """Distribution of one market's daily returns with the lowest AIC."""
    best = None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for family in MARGINALS.values():
            params = family.fit(returns)
            score = 2 * len(params) - 2 * family.logpdf(returns, *params).sum()
            if np.isfinite(score) and (best is None or score < best[0]):
                best = (score, family(*params))
    return best[1]


@dataclass(frozen=True)
class Joint:
    first: object
    second: object
    family: str
    params: tuple

    def indexes(self, returns: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Running sums of how dear each market looks given the other's return that day."""
        u = np.clip(self.first.cdf(returns[:, 0]), EDGE, 1 - EDGE)
        v = np.clip(self.second.cdf(returns[:, 1]), EDGE, 1 - EDGE)
        return (np.cumsum(given(self.family, self.params, u, v) - 0.5),
                np.cumsum(given(self.family, self.params, v, u) - 0.5))


def fit_joint(returns: np.ndarray) -> Joint:
    first, second = fit_marginal(returns[:, 0]), fit_marginal(returns[:, 1])
    u, v = (np.clip(m.cdf(returns[:, i]), EDGE, 1 - EDGE) for i, m in enumerate((first, second)))
    return Joint(first, second, *fit_copula(u, v))


def index_side(first: np.ndarray, second: np.ndarray) -> np.ndarray:
    """Sell the dear one once the indexes are past +0.5 and -0.5, until both are back at zero."""
    side, out = 0.0, np.zeros(len(first))
    for i, (a, b) in enumerate(zip(first, second, strict=True)):
        if side and a * side >= 0 and b * side <= 0:  # held at -1 while the first is dear
            side = 0.0
        if not side:
            side = -1.0 if a > INDEX_ENTRY and b < -INDEX_ENTRY else 1.0 if a < -INDEX_ENTRY and b > INDEX_ENTRY else 0.0
        out[i] = side
    return out


# Books

def book(method: str, formation: pd.DataFrame, trading: pd.DataFrame) -> tuple[np.ndarray, float, dict]:
    """Side for each trading day, dollars of the second market per dollar of the first, and the fit."""
    if method in "IQ":
        link = fit_link(formation)
        side = np.zeros(len(trading))
        if link.tradable:
            gap = link.gap(trading)
            side = follow(gap, np.full(len(gap), ENTRY))
        return side, link.hedge if link.tradable else 1.0, {"pvalue": link.pvalue, "hedge": link.hedge, "traded": link.tradable}
    joint = fit_joint(np.log(formation).diff().dropna().to_numpy())
    returns = np.log(pd.concat([formation.iloc[-1:], trading])).diff().iloc[1:].to_numpy()
    return index_side(*joint.indexes(returns)), 1.0, {"family": joint.family}


def quoted(settle: pd.DataFrame, taken: pd.Series) -> pd.Series:
    """Settlement of the contract held after each day, which is not chained: it jumps at a roll.

    taken: contract chosen at each month-end, bought at the next day's settlement.
    """
    held = taken.reindex(settle.index).ffill().shift(1).dropna()
    return pd.Series([settle.at[d, int(c)] for d, c in held.items()], held.index)


def weights(method: str, prices: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Share of the pair's money in each market, a row a day, and one row per book fitted.

    A book puts $1 in the two legs together, split by the hedge ratio, and holds a sixth of
    the money. The table starts once all six books are running. ``prices`` feeds the signal:
    chained returns for rules I and U, quoted prices for rule Q.
    """
    wait = LONG_FORMATION if method == "Q" else FORMATION_MONTHS
    prices = prices.dropna()
    month = prices.index.tz_localize(None).to_period("M")
    first = month[0] if prices.index[0].day <= 4 else month[0] + 1  # whole months only
    total, running, fits = np.zeros((len(prices), 2)), np.zeros(len(prices), dtype=int), []
    for begin in pd.period_range(first + wait, month[-1], freq="M"):
        learn = (month >= (first if method == "Q" else begin - FORMATION_MONTHS)) & (month < begin)
        trade = (month >= begin) & (month < begin + TRADING_MONTHS)
        side, hedge, fit = book(method, prices[learn], prices[trade])
        total[trade] += np.outer(side, np.array([1.0, -hedge]) / (1 + hedge))
        running[trade] += 1
        fits.append({"begin": str(begin), **fit, "opened": bool(np.any(side))})
    table = pd.DataFrame(total / TRADING_MONTHS, prices.index, prices.columns)
    return table[running == TRADING_MONTHS], pd.DataFrame(fits)


def spells(weight: pd.DataFrame) -> pd.Series:
    """A number for each run of days on the same side of a pair."""
    sign = np.sign(weight.iloc[:, 0].round(12))
    return (sign != sign.shift()).cumsum() - 1


def random_side(weight: pd.DataFrame, seed: int) -> pd.DataFrame:
    """The same trades with a coin flip for each one's direction. Both legs flip together."""
    run = spells(weight)
    flips = np.random.default_rng(seed).choice([-1.0, 1.0], run.iloc[-1] + 1)
    return weight.mul(flips[run.to_numpy()], axis=0)


def targets(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Account shares by market. Money is split evenly over the pairs running that day.

    A share that has not changed is left out, which means no order.
    """
    calendar = pd.DatetimeIndex(sorted(set().union(*(t.index for t in tables.values()))))
    live = pd.DataFrame({n: pd.Series(calendar >= t.index[0], calendar) for n, t in tables.items()}).sum(axis=1)
    total: dict[str, pd.Series] = {}
    for t in tables.values():
        whole = t.reindex(calendar).ffill().fillna(0.0).div(live, axis=0).round(12)
        for market in whole:
            total[market] = total[market] + whole[market] if market in total else whole[market]
    frame = pd.DataFrame(total).round(10)
    return frame.where(frame.ne(frame.shift())).dropna(how="all")
