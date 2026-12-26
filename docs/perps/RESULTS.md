# Results so far

Strategies finished: 2 of 6. Rules tried: 3, giving 8 readings. Passed: 0. Returns are after fees, spread and
funding on a $10,000 account. Ranges are 95%, from resampling whole weeks.

| Reading | Period judged | Net a year | Sharpe (range) | Worst fall | Costs' share of gain | 2024-25 | 2026 | Verdict |
|---|---|---|---|---|---|---|---|---|
| A trend, crypto | 2024-2026 | 9.6% | 0.46 (-0.74 to 1.54) | -31% | 14% | +25% | +5% | Fail: range includes zero |
| A trend, all eight markets | 2024-2026 | 12.2% | 0.76 (-0.28 to 1.82) | -17% | 10% | +25% | +12% | Fail: range includes zero |
| B Donchian, crypto | 2024-2026 | 2.4% | 0.27 (-0.87 to 1.42) | -13% | 28% | +11% | -4% | Fail: lost in 2026 |
| A trend, energy | 2024-2025 | -18.4% | -0.85 (-2.37 to 0.62) | -42% | no gain | -34% | not opened | Fail: lost in 2024-25 |
| A trend, metals | before 2024 | -4.4% | -0.03 (-0.52 to 0.42) | -86% | no gain | not opened | not opened | Fail: cost check |

Strategy 2 has too little history for separate periods. Its returns are **above
Treasury bills**, on the whole account.

| Reading | Period | Net a year (range) | Sharpe (range) | Worst fall | Costs' share of funding | At 1.5x costs | Verdict |
|---|---|---|---|---|---|---|---|
| Hedged funding, gold | 2026-09-25 to 12-23 | 1.7% (-1.1% to 4.4%) | 2.95 (-1.81 to 7.97) | -0.1% | 2% | +0.4% in total | Fail: range includes zero, loses without its best month |
| Hedged funding, BTC | 2026-06-18 to 12-23 | 1.2% (-0.7% to 3.2%) | 1.58 (-0.92 to 4.05) | -0.4% | 10% | +0.5% in total | Fail: range includes zero |
| Hedged funding, XRP | 2026-06-18 to 12-23 | -0.6% (-2.5% to 1.2%) | -0.72 (-2.78 to 1.33) | -0.7% | 30% | -0.6% in total | Fail: lost money |

Cumulative P&L charts and the full statistics:
[strategy 1](strategy1-statistics.md), [strategy 2](strategy2-statistics.md).

The frozen strategy 1 rule is in [rules/strategy-1-trend.md](rules/strategy-1-trend.md). Full
numbers by quarter are in `tables/strategy1_*.csv`.

## Strategy 1: trend following

**A, crypto. Fail.** It made money in both later periods, at 1.5 times the costs, with
any coin left out and without its best month. The gain is too small against its
swings to tell from luck: it beat 81% of versions with random direction. At this
Sharpe ratio, a range clear of zero would need roughly 18 years of data. Buy and hold at the
same risk lost 24%.

**A, all eight markets. Fail, provisional data.** Same pattern and same reason. Buy and
hold at the same risk did better, +54% against +41%. If funding always ran against
the position at a bad day's level, it would have lost 22%.

**B, Donchian ensemble on crypto. Fail.** It lost 4% in 2026, and without its best
month it lost money over 2024-2026.

**A, energy. Fail, provisional data.** It worked before 2024, with a Sharpe ratio of 0.42, then lost
34% in 2024 and 2025, worse than all 200 versions with random direction.

**A, metals. Fail, provisional data.** Price gains before 2024 were negative, so there
was nothing for costs to eat into. Later years were not opened on their own.

Energy and metals use funds (USO, BNO, UNG, GLD, SLV) in place of dated futures.

To rerun: `python -m perps.strategy1 build`, then `check`, then `final`, with
`--readings` naming those still alive.

## Strategy 2: hedged funding

Short the perp, hold a fund with the same asset. The frozen rule is in
[rules/strategy-2-hedged-funding.md](rules/strategy-2-hedged-funding.md). Numbers are
in `tables/strategy2*.csv`.

**Where the money goes.** The funding is real, but most of it only replaces the
interest the cash would have earned in Treasury bills. Percent a year of the account:

| | Funding | Perp against fund | Trading costs | Interest given up | Net |
|---|---|---|---|---|---|
| Gold | 6.2 | -0.2 | -0.1 | -4.1 | 1.7 |
| BTC | 5.5 | 0.0 | -0.6 | -3.7 | 1.2 |
| XRP | 3.6 | -0.3 | -1.1 | -2.9 | -0.6 |

**Gold. Fail, the closest of the three.** All of its profit came in November. It never
came near liquidation, and no rise in GLD since 2004 would have caused one.

**BTC. Fail.** The filter barely acted: one entry, no exits. Funding averaged 0.2 bp a
day over the last 14 days, far less than bills pay. With this collateral, the price
rose far enough to liquidate the short before cash could arrive in 24 of 1,753
two-trading-day windows since 2020, if it had already drifted up 10%. The last was in
February 2024.

**XRP. Fail.** It lost money after interest. The same liquidation count is 56 of 1,751
windows, three of them in 2026, even with more collateral.

**With Kalshi's interest, gold and BTC would just clear.** The frozen rule assumes Kalshi
pays nothing on collateral. Alfredo confirmed on 2026-12-26 that their account earns 3.65%
APY on positions and cash. The verdicts above stay as frozen; this shows what the interest
changes. Net a year above bills, on the whole account:

| | No interest (frozen rule) | Rates seen quoted at the time | 3.65% throughout |
|---|---|---|---|
| Gold | 1.7% (-1.1% to 4.4%) | 2.9% (0.1% to 5.6%) | 2.9% (0.2% to 5.7%) |
| BTC | 1.2% (-0.7% to 3.2%) | 2.0% (0.1% to 4.1%) | 2.3% (0.5% to 4.4%) |
| XRP | -0.6% (-2.5% to 1.2%) | 0.3% (-1.6% to 2.2%) | 0.5% (-1.4% to 2.4%) |

The rate was not 3.65% throughout. Public pages quoted about
[3.25% on 5 August](https://coincodecap.com/kalshi-review),
[3.5% on 20 October](https://pondletter.com/kalshi-7-percent-apy-perps-explained/) and
[11 November](https://neonforecast.com/learn/kalshi-interest-on-cash), and 3.65% by
[late December](https://help.kalshi.com/en/articles/13823847-apy-on-kalshi). The middle
column uses each rate only from the first day it was seen, and nothing before 5 August.
Kalshi publishes no rate history, so the exact change dates are unknown.

In both interest columns gold and BTC also stay positive at 1.5 times the costs and
without their best month. XRP fails either way. The interest is applied to the starting
collateral, a third of the account, not to the size of the position. The temporary 7%
offer is still left out.

This was worked out after seeing the results, the ranges barely clear zero, and there are
only three to six months of data. The fair check is the same rule, with the real interest,
on data after 2026-12-23. BTC also keeps the liquidation risk described above.

To rerun: `python -m perps.strategy2`. To test it on new data, download again and
rerun the same rule; no recorder is needed, because Kalshi publishes its funding and
quote history.

## Strategy 3 so far: does energy funding equal the curve slope?

**Not in December 2026.** This is a measurement, not a strategy, so it adds nothing to
the count above. Later months were cheaper than near ones, so a one-month index loses
value every day. Funding paid longs only part of that. In bp a day:

| | Days | Slope takes | Funding gives | Share paid | Long perp behind dated futures by |
|---|---|---|---|---|---|
| Henry Hub gas | 26 | 44.8 | 38.8 | 87% | 12.6 |
| Brent | 23 | 8.3 | 2.0 | 25% | 8.7 |
| WTI | 3 | 3.5 | 0.4 | 11% | 7.9, too short to read |

The perps did follow the index: the blend implied by Kalshi's price moved steadily from
the first month to the second, as the filings say. This covers one month and one curve
shape. If it holds, a long in energy carry earns less on Kalshi than on dated futures,
and a short earns more, so a pass on dated futures alone would not carry over.

`python -m perps.curve_check` rebuilds `tables/funding_vs_curve.csv`. Yahoo drops
contracts once they expire, so the raw files have to be saved each month.

## OVX risk-on/risk-off (Alfredo's request, outside the original six)

Hold energy when OVX, the market's expected oil volatility, is calm; go short or flat when
it is high. Three rules, three frequencies, two groups: **18 readings, 0 passed.** The frozen
rule is in [rules/strategy-ovx.md](rules/strategy-ovx.md). Provisional data (funds). None
of these readings is in the count at the top of this page.

| Reading | 2008-2023 total | Sharpe (range) | 2024-25 total | Verdict |
|---|---|---|---|---|
| Level long/short, oil, daily | +28% | 0.24 (-0.27 to 0.77) | not opened | Fail: cost check |
| Level long/short, oil, weekly | +469% | 0.48 (-0.01 to 0.97) | -51% | Fail |
| Level long/short, oil, monthly | +130% | 0.34 (-0.15 to 0.83) | -46% | Fail |
| Level long/short, energy, daily | +89% | 0.29 (-0.20 to 0.81) | -27% | Fail |
| Level long/short, energy, weekly | +390% | 0.47 (-0.02 to 0.97) | -46% | Fail |
| Level long/short, energy, monthly | +295% | 0.43 (-0.06 to 0.93) | -31% | Fail |
| Level long/flat, oil, daily | -40% | 0.02 (-0.50 to 0.55) | not opened | Fail: cost check |
| Level long/flat, oil, weekly | +44% | 0.23 (-0.27 to 0.74) | -34% | Fail |
| Level long/flat, oil, monthly | -8% | 0.13 (-0.38 to 0.65) | not opened | Fail: cost check |
| Level long/flat, energy, daily | -29% | 0.02 (-0.51 to 0.55) | not opened | Fail: cost check |
| Level long/flat, energy, weekly | +18% | 0.16 (-0.35 to 0.68) | -34% | Fail |
| Level long/flat, energy, monthly | +15% | 0.16 (-0.36 to 0.68) | -26% | Fail |
| Fear premium, all six | -45% to -87% | -0.10 to 0.06 | not opened | Fail: cost check |

Cumulative P&L charts and the full statistics: [long/short](strategy_ovx_L-statistics.md),
[long/flat](strategy_ovx_F-statistics.md), [fear premium](strategy_ovx_P-statistics.md).

**Why it looked good and failed.** The gains before 2024 came from being short in three
oil crashes. Without 2008, 2014 and 2018, weekly long/short lost 18% in oil and 2% in
energy. The best Sharpe ratio of 18 tries, 0.48, had a 19% chance of appearing with no edge
at all. In 2024-2025 the long and the short side of every long/short rule lost money, and simply
staying long at the same risk lost less than all eight.

**Frequency did not rescue it.** Weekly was best before 2024 and among the worst after.
Daily, in energy, lost about 5% a year to costs in 2024-2025.

**The published signal failed too.** The fear premium was the only one with published support,
from data to 2010, and it lost in every version.

**Costs are not the reason.** With no trading costs at all, the eight readings opened for
2024-2025 still lost 19% to 49%.

**Kalshi's own prices, information only.** WTI, 2026-10-14 to 12-24, in
`tables/strategy_ovx_kalshi.csv`. Long/short made 11% to 15% while oil fell and holding lost
16%. That is one falling market and one to four changes of side, so it says nothing about an
edge. It does show that costs were modeled fairly: fees and spread took 0.2% to 0.8% and
funding added 0.4% to 1.1%. Returns there differed from USO's by up to 18 points, so a fund is a
rough stand-in over short windows. These ten weeks of 2026 are now used for OVX rules; the rest
of 2026 was not opened.

An independent recalculation gave -52% and -47% for weekly and monthly oil in 2024-2025,
against -51% and -46% here.

To rerun: `python -m perps.strategy_ovx build`, then `check`, then `kalshi`,
then `report` for the charts.

## Gold gap snapback (Claude's idea, outside the original six)

When Kalshi's gold perp drifts 8.2 bp or more from its normal gap to Binance's, trade
Kalshi toward Binance, for at most an hour. **1 rule, 1 reading, 0 passed.** The frozen rule is in
[rules/strategy-gold-gap.md](rules/strategy-gold-gap.md). Not in the count at the top of this page.

| | Trades | Price gain a trade | Cost a trade | Net total | Range of net a year | Sharpe (range) | Worst fall |
|---|---|---|---|---|---|---|---|
| As frozen | 28 | 10.6 bp | 4.6 bp | +1.6% | -8% to 18% | 1.66 (-2.71 to 5.30) | -1.3% |
| Every order one minute later | 30 | 0.1 bp | 4.3 bp | -1.4% | not computed | not computed | not computed |

2026-09-10 to 2026-12-26, $10,000, no leverage. **Fail: the range includes zero, and it loses if
every order is one minute later.** It also made 28 trades, under the 30 the rule asked for. It did
pass the cost check, the 1.5 times costs test (+0.9%) and the best month test (+0.2%).

Cumulative P&L chart and the full statistics: [gold gap](strategy_gap-statistics.md).

**The snapback barely pays for itself.** Of the 10.6 bp gained a trade, about 5.6 bp (1.7 to 10.9)
came from the gap closing, against 4.6 bp of costs. The rest was gold itself moving
the right way while the trade was open, which the rule does not predict. In 19 of 28 trades the
gap had not closed after an hour.

**It rests on three trades.** Without the best three the average trade lost 2.8 bp.

**By month,** average net a trade: September +9.0 bp (9 trades), October +6.8 (4), November
+12.5 (11), December -21.4 (4). A coin-flip side did worse 94% of the time. Holding gold lost 18%.

There is no separate test period, and this window is now used. A separate recalculation from the
raw files gave the same result: 28 trades and +1.59%, and 30 trades and -1.35% a minute later. The first run
made no trades because the two prices were in different units (Kalshi's contract is 0.001 oz).
That was a code fix; the rule did not change.

To rerun: `python -m perps.strategy_gap download`, then `run`.
