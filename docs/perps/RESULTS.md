# Results so far

Strategies finished: 6 of 6. Rules tried: 9, giving 16 readings. Passed: 0. Returns are after fees, spread and
funding on a $10,000 account. Ranges are 95%, from resampling whole weeks.

| Reading | Period judged | Net a year | Sharpe (range) | Worst fall | Costs' share of gain | 2024-25 | 2026 | Verdict |
|---|---|---|---|---|---|---|---|---|
| A trend, crypto | 2024-2026 | 9.6% | 0.46 (-0.74 to 1.54) | -31% | 14% | +25% | +5% | Fail: range includes zero |
| A trend, all eight markets | 2024-2026 | 12.2% | 0.76 (-0.28 to 1.82) | -17% | 10% | +25% | +12% | Fail: range includes zero |
| B Donchian, crypto | 2024-2026 | 2.4% | 0.27 (-0.87 to 1.42) | -13% | 28% | +11% | -4% | Fail: lost in 2026 |
| A trend, energy | 2024-2025 | -18.4% | -0.85 (-2.37 to 0.62) | -42% | no gain | -34% | not opened | Fail: lost in 2024-25 |
| A trend, metals | before 2024 | -4.4% | -0.03 (-0.52 to 0.42) | -86% | no gain | not opened | not opened | Fail: cost check |
| C carry, WTI, Brent and gas | 2010-2023 | 0.9% | 0.17 (-0.33 to 0.68) | -57% | 73% | not opened | not opened | Fail: cost check |
| C carry, all five energy markets | 2010-2023 | -5.5% | -0.11 (-0.61 to 0.39) | -68% | no gain | not opened | not opened | Fail: cost check |
| G gas slope against its usual level | 2013-2023 | -15.9% | -0.16 (-0.74 to 0.44) | -94% | no gain | not opened | not opened | Fail: cost check |
| Gas, storage report day | 2019-2023 | -5.4% | -0.34 (-1.21 to 0.59) | -37% | 241% | not opened | not opened | Fail: cost check |
| Oil W, last half hour, report days | 2010-2023 | -4.3% | -2.46 (-2.92 to -2.00) | -45% | no gain | not opened | not opened | Fail: cost check |
| Oil O, last half hour, other days | 2010-2023 | -13.3% | -4.24 (-5.39 to -3.24) | -86% | over 3,000% | not opened | not opened | Fail: cost check |

Strategy 2 has too little history for separate periods. Its returns are **above
Treasury bills**, on the whole account.

| Reading | Period | Net a year (range) | Sharpe (range) | Worst fall | Costs' share of funding | At 1.5x costs | Verdict |
|---|---|---|---|---|---|---|---|
| Hedged funding, gold | 2026-09-25 to 12-23 | 1.7% (-1.1% to 4.4%) | 2.95 (-1.81 to 7.97) | -0.1% | 2% | +0.4% in total | Fail: range includes zero, loses without its best month |
| Hedged funding, BTC | 2026-06-18 to 12-23 | 1.2% (-0.7% to 3.2%) | 1.58 (-0.92 to 4.05) | -0.4% | 10% | +0.5% in total | Fail: range includes zero |
| Hedged funding, XRP | 2026-06-18 to 12-23 | -0.6% (-2.5% to 1.2%) | -0.72 (-2.78 to 1.33) | -0.7% | 30% | -0.6% in total | Fail: lost money |

Cumulative P&L charts and the full statistics:
[strategy 1](strategy1-statistics.md), [strategy 2](strategy2-statistics.md),
[strategy 3](strategy3-statistics.md), [strategies 4 and 6](strategy_intraday-statistics.md),
[strategy 5](strategy5-statistics.md).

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

## Strategy 3: energy carry

Long when the nearer futures month is dearer than the next, short when it is cheaper,
on dated futures from Databento. The frozen rule is in
[rules/strategy-3-energy-carry.md](rules/strategy-3-energy-carry.md), committed before the
data was bought. Numbers are in `tables/strategy3_*.csv`.

**WTI, Brent and gas. Fail.** Price gains before 2024 were 1.4 times the trading costs; the
rule needs 2. Without 2015 it would have lost a third, and from 2018 to 2023 it lost 47%. It
beat 75% of versions with random direction.

**All five markets. Fail.** Gasoline and diesel made it worse: price gains were negative.

**Gas against its usual slope for the month. Fail.** Price gains were negative, and random
direction did better 72% of the time.

2024 to 2026 was not opened for any of them, as the rule says. A separate calculation
straight from the settlements, without the backtester, gives the same picture: the average
month was between -1.1% and +0.4% for each market before costs, none of it distinguishable
from zero.

Kalshi would have been worse. Carry needs funding to pay the slope, and in December 2026 it
paid only part (next section). With that shortfall, the main three lose 62% instead of
gaining 12%.

To rerun: `python -m perps.databento` for the data, which costs about $3, then
`python -m perps.strategy3 build --shown` and `report`.

## Strategy 3, separate check: does energy funding equal the curve slope?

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

## Strategy 4: gas on storage report day

Short from 9 to 11 AM ET on days with the weekly EIA report at 10:30, on CME quotes from
Databento with Kalshi's costs added. The rule is in
[rules/strategy-4-gas-storage.md](rules/strategy-4-gas-storage.md).

**Fail.** Over 2019 to 2023, after the paper's data ends, 240 trades gained 6.7 bp each before
costs. A round trip costs 16.2 bp and the rule needed 32.4. In the paper's own years, from June
2010 to 2018, the gain was 18.4 bp and beat 98% of versions with random sides, so the effect
shows up there, but it would have barely covered Kalshi's costs.

## Strategy 5: Sunday oil reopen

Follow Binance's weekend move in oil from 6:01 PM ET on Sunday, out after 60 minutes. The
frozen rule is in [rules/strategy-5-sunday-reopen.md](rules/strategy-5-sunday-reopen.md).
Average per weekend, in bp of the position:

| | Weekends | Move in our favor | Costs | Net (95% range) | Net above zero | Verdict |
|---|---|---|---|---|---|---|
| WTI, Binance stand-in, April to 11 October | 28 | -31.3 | 10.9 | -42.2 (-76.2 to -10.7) | 36% | Fail: cost check |
| WTI, Kalshi's own quotes, from 18 October | 10 | 2.7 | 8.4 | -5.7 (-33.5 to 17.5) | 50% | Fail: lost money |
| Brent, Binance stand-in, April to 8 November | 32 | -22.6 | 12.5 | -35.1 (-65.7 to -8.4) | 41% | Fail: cost check |
| Brent, Kalshi's own quotes, from 22 November | 3 | -22.3 | 10.9 | -33.2 (too few) | 33% | Fail: lost money |

**Why it failed.** After 6:01 PM, oil more often gave back part of the weekend move than added to it.
It lost before any costs, so cheaper trading would not help. The paper's continuation shows
up only in the first minutes: WTI was 2 bp ahead after five minutes and 22 bp behind after an
hour. That is far below a 10 bp round trip. The loss is not one bad night: without its two worst
weekends the WTI stand-in still lost 26 bp a weekend.

**Kalshi's WTI does not reopen late.** At 6:01 PM its quote had already made the same jump from
Friday as Binance, and on average 6 bp more, so there was no stale price to pick up. Three Brent weekends are too few to say. The
6:00 PM candle does open on Friday's leftover orders, 47 to 1,121 bp wide in WTI. A backtest that
fills there would show profits nobody could have earned.

**The weekend price was a weak guide this autumn.** On the 10 Kalshi weekends, Binance's
6 PM price had the direction of Kalshi's reopening gap right 5 times. The paper counted 28 of 28 using
Hyperliquid to 25 October. Most of these weekend moves were under 0.3%.

**Do not flip it.** Betting on a reversal would have made 20 bp a weekend on the WTI stand-in, but
its range includes zero, it lost 11 bp a weekend on Kalshi's WTI quotes, and it was only noticed after
seeing these results. It would need a new frozen rule and new weekends.

Two Brent weekends had no move to follow, and one, 6 December, had quotes about 200 bp
wide for the first half hour, so it was skipped. A separate recalculation of all entries and exits matched.

No recorder is needed: Kalshi publishes its minute quotes, so any later weekend can be added
by downloading again. Only the order-book size at the reopen is not kept.

To rerun: `python -m perps.strategy5`. It needs `raw-2026-12-26-oil-minutes.tar` or a fresh download.

## Strategy 6: oil intraday momentum

WTI from 3:30 to 4:00 PM ET, on the side an earlier half hour took. The rule is in
[rules/strategy-6-oil-intraday.md](rules/strategy-6-oil-intraday.md).

**Both readings fail.** Before costs, report days averaged -1.2 bp over 602 trades and other days
+0.2 bp over 2,330. The rule needed 17 bp. WTI moves only about 14 bp in that half hour on
average, so even always guessing right would not have passed.

The paper's clock times were not in the abstract I could read. The last half hour is inferred
from its remark that 10:30 starts the third one.

For both strategies 2024 to 2026 was not opened, and a separate calculation from the quotes gives
the same picture. To rerun: `python -m perps.windows buy --max 2 --until 2023-12-31 gas oil`,
`clean gas oil`, then `python -m perps.strategy_intraday build` and `report`.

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

## OVX regimes from a Markov switching model (Alfredo's request, outside the original six)

The same idea with a better regime signal. A two-state Markov switching model reads OVX's daily
changes and gives the chance that tomorrow is stressed, refitted monthly on the past 1,000
trading days and using nothing later. **8 comparisons and 8 readings, 0 passed.** With the 18
above, that is 34 tries on OVX. The frozen rule and its amendment are in
[rules/strategy-ovx-markov.md](rules/strategy-ovx-markov.md). Provisional data (funds).

### Do energy markets behave differently by regime?

![OVX regimes and what oil earned in each](charts/strategy_ovx_markov_regimes.png)

May 2011 to 2023, oil (WTI and Brent), next day, at equal risk, before costs, in bp a day:

| Version | Share of days stressed | Holding: calm | Holding: stressed | Gap (range) | Going with the past month: calm | Stressed | Gap (range) |
|---|---|---|---|---|---|---|---|
| Lasting regimes | 38% | -2 | -10 | -8 (-29 to 12) | 5 | 8 | 3 (-17 to 23) |
| Spikes | 7% | -3 | -40 | -37 (-77 to 3) | 3 | 47 | 43 (3 to 83) |

- **In hindsight, yes, strongly.** On the same day, with regimes drawn from the whole history, oil lost 68 to 116 bp on stressed days and gained about 6 on calm ones. That cannot be traded: OVX jumps because oil is already falling.
- **From the next morning, mostly no.** With lasting regimes the gaps in return are too small to tell from zero. A true gap under about 29 bp a day could be missed.
- **Risk does differ.** Even after sizing for past volatility, swings were 20% larger on stressed days (5% to 40%) in oil with lasting regimes. That says how much to hold, not which way.
- **One lead.** After spikes, moves kept going in the direction of the past month, in oil and in energy as a whole. With 8 comparisons, a range that only just clears zero is weak evidence.

### The strategy it pointed to: follow the past month after OVX spikes

| Reading | 2011-2023 total | Sharpe (range) | 2024-25 total | Verdict |
|---|---|---|---|---|
| Spikes only, oil, daily | +119% | 0.55 (0.00 to 1.09) | -22% | Fail |
| Spikes only, oil, weekly | +77% | 0.35 (-0.18 to 0.80) | -8% | Fail |
| Spikes only, energy, daily | +66% | 0.46 (-0.13 to 1.04) | -18% | Fail |
| Spikes only, energy, weekly | +34% | 0.25 (-0.30 to 0.71) | -6% | Fail |
| Always, oil, daily | +38% | 0.26 (-0.30 to 0.83) | not opened | Fail: cost check |
| Always, oil, weekly | +242% | 0.45 (-0.11 to 1.00) | -28% | Fail |
| Always, energy, daily | -7% | 0.13 (-0.44 to 0.71) | not opened | Fail: cost check |
| Always, energy, weekly | +67% | 0.29 (-0.24 to 0.85) | -11% | Fail |

Cumulative P&L charts and the full statistics: [OVX Markov regimes](strategy_ovx_markov-statistics.md).

**Why it failed.** Before 2024 most of the gain came in 2018 to 2020, around two oil crashes. In
2024-2025 all six readings opened lost money, also with no trading costs. The spike days chosen by
the model did worse than most sets of days chosen at random. 2026 was not opened.

"Always" exists because the average was positive in both regimes, so the rule as first written
ignored the regime. "Spikes only" was added, and counted, before any strategy result.

The model was checked against statsmodels (same likelihood, chances within 0.004). An
independent recalculation of the first reading gave -22.0% for 2024-2025, against -21.6% here.

To rerun: `python -m perps.strategy_ovx_markov regimes`, then `compare`, `build`, `check`, `report`.

## Gold against silver (Alfredo's request, outside the original six)

When the gold/silver price ratio stretches far from normal, buy the cheap metal, short the
dear one and wait for the ratio to return. Two rules, **2 readings, 0 passed.** The frozen rule
is in [rules/strategy-gold-silver.md](rules/strategy-gold-silver.md). Provisional data (funds GLD
and SLV). Neither reading is in the count at the top of this page.

| Reading | Period judged | Net a year | Sharpe (range) | Worst fall | Trades (won) | 2024-25 | 2026 | Verdict |
|---|---|---|---|---|---|---|---|---|
| Ratio stretch, the idea as asked | 2007-2023 | -0.8% | -0.03 (-0.57 to 0.50) | -47% | 17 (53%) | not opened | not opened | Fail: cost check |
| Published pairs rule | 2024-2026 | 4.5% | 0.30 (-0.72 to 1.09) | -36% | 8 (75%) | +12% | +2% | Fail: range includes zero |

Cumulative P&L chart and the full statistics: [gold against silver](strategy_gold_silver-statistics.md).
Every trade is listed in `tables/strategy_gold_silver_*_trades.csv`.

**Ratio stretch. Fail.** It lost money on prices alone before 2024, so costs did not matter. Most
trades made or lost 6% or less, and one lost 28%: short silver from October 2010 to September 2011,
while silver more than doubled before May. Betting at random did as well about half the time.

**Published pairs rule. Fail.** It cleared the cost check narrowly (gains 2.08 times costs), but made only
0.8% in total over 16 years. It was positive in both later periods, at 1.5 times the
costs, and without its best month or best trade. It failed on the other two marks: the yearly mean ranged from
-12% to +27%, and a rule with no edge would do this well 48% of the time.

**One day made the later profit.** On 30 January 2026 silver fell 29% and gold 10%, and
the account gained 27%. Without that day, 2024-2026 is a loss of 9.9%. The rule had been short silver
since late November and was down 36% from its peak two days earlier.

**The ratio does come back, but too late and too unevenly.** Most trades won a little. The losers came
when silver ran away, in 2010-11 and 2025-26, and nothing limits that loss. In both runs total
positions grew past the 2x cap and were cut near the worst point.

**Costs are not the reason.** Fees and spread took less than 0.1% a year.

**Comparisons.** Over 2024-2026, holding both metals at the same total size made 57% (Sharpe 0.64), and always
holding silver against gold made 6%. The pairs rule beat 92% of versions with random direction. If both legs
paid a bad day's funding every day it would have lost 14%.

**Kalshi's own prices, information only.** 2026-09-10 to 12-26: the pairs rule made 2.6% (2.7% on
the funds) and the ratio stretch lost 1.6% (2.4% on the funds). Fees and spread took 0.03% or less, and funding moved
results by at most 0.2%. The funds are a fair stand-in for the perps here.

An independent recalculation found the same ratio stretch trades on the same days. It left out the 2x
cap and gave -2.5% and +8.9% before 2024, against -12.1% and +0.8% here. The whole gap for the ratio stretch
is the cap cutting the 2011 position. It changes neither cost-check decision.

2024-2026 is now used up for the pairs rule. To rerun: `python -m perps.strategy_gold_silver build`, then
`check --readings G`, `final --readings G`, `kalshi`, and `report` for the chart.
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

## Gasoline against crude by season (approved by Alfredo, outside the original six)

Hold gasoline and short WTI in equal dollars in some months, and the reverse in others.
**Three rules, 0 passed.** The frozen rule is in
[rules/strategy-gasoline.md](rules/strategy-gasoline.md). Provisional data (funds UGA and
USO). None of these is in the count at the top of this page.

| Rule | Before 2024, total | Sharpe before 2024 (range) | 2024-25 | 2026 | Verdict |
|---|---|---|---|---|---|
| D, driving season: long gasoline February to April, short September and October | +20% | 0.16 (-0.35 to 0.67) | -0.3% | not opened | Fail: lost in 2024-25 |
| T, Teetor's months: short gasoline May and June, long November and December | +9% | 0.11 (-0.38 to 0.64) | +13% | -11% | Fail: lost in 2026 |
| S, the side that worked in the same month of past years | -59% | -0.36 (-1.01 to 0.28) | not opened | not opened | Fail: cost check |

D starts in 2008, T in 2009 and S in 2013. The cumulative P&L chart and full statistics are in
[strategy_gasoline-statistics.md](strategy_gasoline-statistics.md).

**D, the idea as asked. Fail.** Over 15 years before 2024 it earned about 1.2% a year with a
worst fall of 38%. Its calendar beat only 7 of its 11 copies shifted by one to eleven months,
so the season itself added little. In 2024-2025 it was flat: spring made 8% and autumn lost 8%.
With Brent in place of WTI it lost 20% before 2024.

**T, the published months. Fail.** This was the fairest test, since every result comes after
the rule was published. It beat all 11 shifted copies in 2024-2025, then lost 11% in 2026. Over the
three years it made 0.7% in total (Sharpe 0.07, range -1.14 to 1.18). It lost 5% without its
best month and 10% with Brent.

**S. Fail.** It lost before any cost was charged, so past months did not repeat.

**Costs are not the reason.** They took about 0.5% a year for D and T. The seasonal edge was too
small to see against swings of about 8% a year. A likely explanation is that futures prices already
include the season everyone knows about; this test does not prove that.

**A trap in the chart.** Holding gasoline against crude all the time made 377% from 2008 to 2023,
then lost 18% from 2024 to 2026. It was a comparison, not a rule under test, and it would
also have failed.

A recalculation outside the backtester matched: D +21% and T +8% before 2024, D -0.6% in
2024-2025, T +0.5% for 2024-2026. D's 2024-2025 result is so close to zero that
rebalancing daily makes it +0.4%. That does not rescue it, because its Brent
version and its result without the best month were both negative too.

To rerun: `python -m perps.strategy_gasoline build`, then `check --rules D T`, then
`final --rules T`, then `report` for the chart.

## Betting against crowded crypto (Claude's idea, approved by Alfredo, outside the original six)

When funding on Binance's BTC or ETH perp is extreme, bet against the crowded side. Two rules,
**0 passed.** The frozen rule is in [rules/strategy-crowding.md](rules/strategy-crowding.md).
Neither is in the count at the top of this page. Both stopped at the first step, so 2024-2025 was
never opened, and neither was 2026 apart from the Kalshi window below.

| Rule | Period judged | Total | Sharpe (range) | Worst fall | Trades (won) | Total before trading costs | Verdict |
|---|---|---|---|---|---|---|---|
| Day after an extreme | 2020-04 to 2023 | -48% | -0.20 (-1.17 to 0.78) | -71% | 337 (51%) | -18% | Fail: cost check |
| Week of crowding | 2021 to 2023 | -68% | -0.29 (-1.27 to 0.76) | -77% | 25 (60%) | -66% | Fail: cost check |

Funding is zero here: Binance's funding is the signal, and a Kalshi position does not receive it.
Cumulative P&L chart and the full statistics: [crowded crypto](strategy_crowding-statistics.md).

**Why they failed.** Prices alone lost money, so cheaper trading would not save them. High funding came with
strong rallies, and shorting those rallies did the damage, mostly in early 2021. Average move in the bet's favor
per trade, against about 26 bp of costs:

| | Long after low funding | Short after high funding |
|---|---|---|
| Day after | +64 bp (-14 to +147) | -73 bp (-240 to +70) |
| Week of crowding | +878 bp (-846 to +2,609) | -1,396 bp (-3,343 to +455) |

**By year.** Day after: 2020 +7%, 2021 -54%, 2022 -12%, 2023 +21%. Week: 2021 -46%, 2022 -25%, 2023 -20%.

**The long side is not a rescue.** Alone it made 34% (day after) and 43% (week), but both averages above
include zero, and simply holding both coins made 861% and 69% over the same dates. A published paper reports the
same one-sided pattern in BTC, on data that covers these years, so this is not separate evidence.
A long-only rule would need new data.

**Collecting funding does not save it.** With Binance's own funding added, the rules still lost 25% and 48%.
If every position paid a bad Kalshi day's funding, they would have lost 59% and 78%.

**Random direction did about as well.** The rules beat 53% and 30% of versions with coin-flip sides.

**Kalshi's own prices, information only.** 4 June to 1 December 2026, in `tables/strategy_crowding_kalshi.csv`:
the day-after rule lost 9.4% on 84 trades, with fees and spread taking 10.7%. The weekly rule made 9.1% on 7 trades,
far too few to mean anything. The same trades on Binance prices came within 1 point, before funding. Funding added about 1.3%.
This window is now used for both rules.

A separate recalculation from the raw files gave the same side at every funding time. It left out the 2x cap and
gave -44% and -81%, against -48% and -68% here. The backtester makes the same trades but cuts losing
shorts when they pass the cap. Neither decision changes.

To rerun: `python -m perps.strategy_crowding build`, then `kalshi`, then
`report --reached D:build W:build` for the chart.

## Gold around Fed and inflation news (approved by Alfredo, outside the original six)

Hold gold in a fixed window around scheduled news. **Two rules, 0 passed.** The frozen rule is in
[rules/strategy-announcements.md](rules/strategy-announcements.md). Provisional data (PAX Gold and the
fund GLD). Neither is in the count at the top of this page. Averages a trade, in bp:

| Rule | Period | Trades (won) | Gold's move | Ordinary windows | Costs and funding | Net (95% range) | Net total | Verdict |
|---|---|---|---|---|---|---|---|---|
| F, before the Fed: 2 PM the day before to 1:55 PM | Sept 2020-2023 | 27 (48%) | 4.0 | 1.4 | 6.0 | -1.9 (-30.3 to 27.4) | -0.6% | Fail: cost check |
| D, day of the news: close to close | 2004-2023 | 350 (55%) | 13.8 | 2.9 | 6.1 | 7.7 (-4.9 to 20.2) | +27.8% | Cleared the cost check |
| D, day of the news: close to close | 2024-2025 | 38 (47%) | 4.3 | 16.0 | 6.0 | -1.7 (-35.4 to 31.4) | -0.8% | Fail: lost money |

Cumulative P&L chart and the full statistics: [gold around the news](strategy_announcements-statistics.md).

**F. Fail.** The move was two thirds of its cost, and random windows did as well 44% of the time. With
27 trades this shows only that the share-market effect is not visible in gold.

**D. Fail.** Before 2024, news days looked better than ordinary ones, and better than 97% of random picks of
days. In 2024-2025 that reversed: gold rose 16 bp on an ordinary day and 4 bp on a news day, so 75% of
random picks did better.

**Fed and inflation days apart, information only.** Before 2024 gold rose 18 bp on Fed days and 14 bp on
inflation days. In 2024-2025 it was -9 and +15 bp, the second about the same as any ordinary day.

**Costs were not the main reason.** With zero funding D made 0.1% in 2024-2025, which would have let it go on to
2026. It would still have needed to beat 97.5% of random picks, and it beat 25%.

**2026 was not opened as a test.** Kalshi's own quotes since 10 September, information only: F made 39 bp a trade on three Fed
days, all from one of them. D lost 100 bp a trade on six. The stand-ins gave 28 and -102 bp, so they are a fair
match. September to December 2026 is now used for both rules.

A separate recalculation from the raw files gave the same moves and totals: +27.8%, -0.8% and -0.6%.

To rerun: `python -m perps.strategy_announcements download`, then `build`, `check --rules D`, `kalshi` and `report`.
## Gold overnight against daytime (approved by Alfredo, outside the original six)

Hold gold only from 4:00 PM to 9:30 AM ET, when it has historically done better. **Two rules, 0
passed.** The frozen rule is in [rules/strategy-overnight.md](rules/strategy-overnight.md). Provisional
data (GLD). Neither is in the count at the top of this page.

| Rule, November 2004 to 2023 | Price gain a day (range) | Trading cost a day | Needed | Net total | Net a year | Sharpe (range) | Worst fall | Verdict |
|---|---|---|---|---|---|---|---|---|
| Overnight only, the idea as asked | 3.4 bp (1.3 to 5.4) | 3.4 bp | 6.8 bp | -15% | -0.8% | -0.01 (-0.43 to 0.40) | -60% | Fail: cost check |
| Long overnight, short in the day, as published | 3.1 bp (0.2 to 5.8) | 6.8 bp | 13.6 bp | -87% | -10.3% | -0.55 (-0.98 to -0.14) | -88% | Fail: cost check |
| Holding gold all the time, for comparison | | | | +331% | | 0.52 | | |

2024-2026 was not opened for either rule, apart from the Kalshi window below. Cumulative P&L chart and the
full statistics: [gold overnight](strategy_overnight-statistics.md).

**The pattern was real, but trading it costs as much as it earns.** Before costs, nights alone made 336%, about
all of gold's rise, while the average day was close to zero (0.3 bp). Trading in and out every day cost 8.6% a year.

**It also faded.** Nights averaged 6.1 bp (2.6 to 9.7) up to 2012, the years the 2014 paper studied, and
1.4 bp (-1.1 to 3.9) from 2013 to 2023. After publication, it can no longer be told apart from zero.

**Cheaper trading would not rescue it.** At the 9:30 AM and 4:00 PM quotes, a round trip on Kalshi really cost
2.3 bp, below the 3.4 bp assumed. That would need 4.6 bp a night, still more than the 3.4 bp earned.

**Other checks.** At 1.5 times the costs the overnight rule lost 62%, with Treasury bill interest taken off 35%, and
without its best month 25%. With a bad day's funding on every weekend and holiday it lost 78%. It beat
all 200 coin-flip versions, which paid the same costs without the pattern.

**Kalshi's own prices, information only.** 73 nights, 2026-09-11 to 12-24, while gold fell:

| | Net | Price moves | Fees and spread | Funding |
|---|---|---|---|---|
| Overnight only | -10.8% | -8.8% | -1.6% | -0.5% |
| Long overnight, short in the day | -3.1% | -1.2% | -3.4% | +1.5% |
| Holding gold | -18.6% | -16.4% | -0.03% | -2.3% |

Kalshi matched GLD over the same hours (-8.8% against -8.6% for nights). Funding is paid at 10:00 AM ET, so being
out in the day avoids most of it, but fees and spread took back about as much. These weeks are now used for
overnight rules.

A separate recalculation from the raw file gave the same -15.0% and -87.4%. To rerun:
`python -m perps.strategy_overnight build`, then `kalshi`, then `report` for the chart.

## Trading after major events (Alfredo's idea, outside the original six)

Wait for the first reaction to an event, then trade what is left of it. Three rules, **15 readings, 0
passed.** The frozen rule is in [rules/strategy-events.md](rules/strategy-events.md). Provisional data (funds,
Binance and dated WTI). None is in the count at the top of this page. Averages a trade, in bp:

| Reading | Trades before 2024 | Gain before costs | Costs | Net (95% range) | 2024-25 net total | Verdict |
|---|---|---|---|---|---|---|
| Follow-through, scheduled news, energy | 511 | -66 | 12 | -77 (-130 to -21) | not opened | Fail: cost check |
| Follow-through, scheduled news, metals | 451 | -26 | 4 | -31 (-73 to 8) | not opened | Fail: cost check |
| Follow-through, scheduled news, crypto | 78 | -167 | 26 | -193 (-536 to 147) | not opened | Fail: cost check |
| Laggards, scheduled news | 139 | -52 | 11 | -63 (-171 to 44) | not opened | Fail: cost check |
| Same day, scheduled news, WTI | 211 | -21 | 8 | -30 (-50 to -9) | not opened | Fail: cost check |
| Same day, scheduled news, gold | 71 | -8 | 3 | -11 (-29 to 6) | not opened | Fail: cost check |
| Same day, scheduled news, crypto | 139 | -32 | 26 | -58 (-112 to -4) | not opened | Fail: cost check |
| Follow-through, geopolitical, energy | 38 | 147 | 11 | 135 (-190 to 440) | -8.3% (1 event) | Fail: lost in 2024-25 |
| Follow-through, geopolitical, metals | 23 | 89 | 4 | 85 (-97 to 294) | -6.3% (1 event) | Fail: lost in 2024-25 |
| Follow-through, geopolitical, crypto | 5 | -90 | 28 | -118 (too few) | not opened | Fail: cost check |
| Laggards, geopolitical | 13 | 44 | 10 | 34 (-439 to 430) | -4.6% (2 events) | Fail: lost in 2024-25 |
| Follow-through, selloff, energy | 29 | 297 | 11 | 286 (-263 to 854) | -1.7% (1 event) | Fail: lost in 2024-25 |
| Follow-through, selloff, metals | 28 | -114 | 4 | -118 (-488 to 226) | not opened | Fail: cost check |
| Follow-through, selloff, crypto | 7 | 45 | 26 | 19 (too few) | not opened | Fail: cost check |
| Laggards, selloff | 5 | 228 | 8 | 220 (too few) | +6.3% (1 event) | Fail: no trade in 2026, 2 trades in 2024-2026 |

Cumulative P&L charts and the full statistics: [scheduled news](strategy_events_scheduled-statistics.md),
[geopolitical shocks](strategy_events_geopolitical-statistics.md), [selloffs](strategy_events_selloff-statistics.md).

**Scheduled news: the first reaction tended to reverse.** All seven readings lost before any cost was charged. In
energy the reaction was given back by 66 bp over the next week, and in WTI by 21 bp over the rest of
the day. Ordinary days traded by the same rule came out near zero, and random sets of them did worse than
the news days about 1% of the time in both.

**Do not flip it on this evidence.** Fading was only noticed after seeing these results. It is a new idea that needs its own frozen rule.
2024-2026 has not been opened for scheduled news, so a fair test is possible.

**Shocks: too few to judge, and no sign of a dependable edge.** From late 2004 the rules found 45 geopolitical spikes
and 24 selloffs, of which only 4 and 2 fall in 2024-2026. Follow-through in energy after selloffs rests on Covid: without that one
event the gain falls from 297 to 70 bp a trade. After geopolitical spikes it was positive in energy and metals
before 2024, then lost on the only later event each of them traded: June 2025 in energy (Israel and Iran; oil fell
8% after the entry) and April 2024 in gold (down 4%).

**What the reaction map shows** (before 2024, information only, `tables/strategy_events_map.csv`). Size of the first
reaction, in units of a market's usual daily move:

| | WTI | Gold | Ordinary day: WTI, gold |
|---|---|---|---|
| Fed | 0.84 | 0.94 | 0.80, 0.77 |
| Jobs report | 0.85 | 0.91 | |
| CPI | 0.72 | 0.84 | |
| Consumer confidence | 0.76 | 0.72 | |
| Geopolitical spike | 0.96 | 0.79 | |
| Selloff in shares | 1.70 | 1.51 | |

Oil hardly notices scheduled news. Gold reacts most to the Fed and jobs. Only selloffs move everything.

**The events people remember** (information only, hand-picked, so not evidence). Percent, closes; "after" starts at the first close:

| | WTI: first day | 10 trading days after | 20 after | Gold: first day | 10 after | 20 after |
|---|---|---|---|---|---|---|
| Covid selloff, 24 Feb 2020 | -3.8 | -39.3 | -54.6 | 0.9 | 1.1 | -6.3 |
| Ukraine invaded, 24 Feb 2022 | 0.2 | 11.6 | 20.2 | -0.6 | 5.2 | 3.4 |
| Attack on Israel, 7 Oct 2023 | 4.0 | 2.1 | -3.3 | 1.8 | 5.7 | 5.7 |

Oil kept going after the first two, not the third. The intuition is right about the famous cases;
the rule fails because the less famous ones did not behave that way. The February 2026 Iran shock also kept
going (`docs/EVENT_STUDY_2026_IRAN.md`). 2026 was not opened for geopolitical readings because they had
already failed.

**What the event rule missed.** Ukraine was picked up at 25 January 2022, when tension first spiked, and not at the invasion,
because a new spike must follow 30 quiet days. The October 2023 attack was picked up on 10 October. The risk index
is published weekly, so none of the geopolitical trades could have been made live as tested.

**Details settled while coding, before any result.** If two releases fall on one day, the same-day rule trades the first. WTI
prices between entry and exit were not bought, so a fall inside a same-day trade is not seen.

A separate recalculation from the raw files, without the shared code, matched: energy, metals and WTI readings were within 3 bp
a trade, with the same number of trades or one fewer. Crypto and laggard readings were not recalculated.

To rerun: `python -m perps.strategy_events download`, `map`, `build`, then `check` and `final` with `--readings` naming those
still alive, then `report`. WTI needs `python -m perps.windows buy --max 1 --until 2023-12-31 oilnews`, which cost $0.92, or
the saved `oilnews_minutes.parquet`.

## Betting against the first move after scheduled news (approved by Alfredo, outside the original six)

The mirror of the scheduled-news rules above: same events, thresholds, holds and sizes, opposite side. **6
readings, 0 passed, one close.** The frozen rule is in [rules/strategy-fade.md](rules/strategy-fade.md).
The years before 2024 suggested the idea, so only 2024-2026 counts. Provisional data. Not in the count at the top of this page.

| Reading | Trades 2024-26 | Net a trade, bp (95% range) | 2024-25 | 2026 | Sharpe 2024-26 (range) | Chance with no edge | Verdict |
|---|---|---|---|---|---|---|---|
| Five days, energy | 101 | 150 (18 to 282) | +28% | +33% | 1.15 (0.11 to 2.20) | 8% | Fail: chance above 5%, the only mark missed |
| Five days, metals | 70 | 114 (-60 to 314) | +78% | -0.1% | 0.99 (-0.07 to 1.91) | 23% | Fail: lost in 2026, range includes zero |
| Five days, crypto | 66 | 111 (-95 to 318) | +14% | +4% | 0.40 (-0.45 to 1.24) | 87% | Fail: range includes zero |
| Same day, WTI | 32 | -28 (-58 to 2) | -9% | not opened | -1.24 (-2.26 to 0.12) | | Fail: lost in 2024-25 |
| Same day, gold | 46 | -10 (-28 to 9) | -4% | not opened | -0.79 (-2.25 to 0.72) | | Fail: lost in 2024-25 |
| Same day, crypto | | | not opened | not opened | | | Fail: cost check |

The last two columns cover 2024-2025 for the same-day rows. Cumulative P&L charts and the full statistics:
[against the first move](strategy_fade-statistics.md).

**Energy is the closest any strategy has come, and it still fails.** It made 70% in 2024-2026 with a worst fall of 14%.
It passed every other mark: both periods, 1.5 times the costs (+66%), without its best month (+48%), without its best market
(+37%), and better than 98% of random sets of ordinary days. But six versions were tried, and with no edge at all the
best of six would look this good about 8% of the time. The limit was set at 5% beforehand.

**Reasons for caution beyond that mark.**

- On dated futures, trading at the settlement after each fund trade, the average gain was 118 bp before costs against 163 bp on the funds, with a range of -6 to 251. Worked out after seeing the result, information only.
- 2025 was weak: gains on dated futures averaged 39 bp a trade, against 247 in 2026.
- If every position paid a bad day's funding, 2024-2026 would have made 21% rather than 70%.
- It is the seventh to twenty-first look at these events, counting the 15 readings above.

**Metals.** The gain came in 2024 and 2025. In 2026 it was flat, with a worst fall of 23%.

**Same day.** WTI reversed before 2024 and did not afterwards.

**What would settle it.** Energy traded about 34 times a year. Even if the edge is as large as measured, another three years or so are
needed for new data alone to put the range above zero, and about ten if it is half as large. Kalshi keeps its minute quotes,
so no recorder is needed: the same frozen rule can be rerun later.

A separate recalculation from the raw fund files, without the shared code and without taking off Treasury bill interest,
gave gains of the same sign and similar size in every energy and metals market and in both periods, except gas in 2024-2025.
There one trade near the one-standard-deviation threshold, -1,361 bp, is in one version and not the other: the average is 0 bp
here and 73 bp there. Crypto and the same-day readings were not recalculated.

To rerun: `python -m perps.strategy_fade check --readings ...`, then `final`, then `report`. The 2024-2026 WTI quotes cost
$0.46. Same-day WTI in 2026 was bought and never opened.

## The same bet on gasoline and diesel (approved by Alfredo, outside the original six)

Does the energy result above repeat, unchanged, in two markets that played no part in finding it? **No. 1 reading, 0
passed.** The frozen rule is in [rules/strategy-fade-products.md](rules/strategy-fade-products.md). Dated futures with Kalshi's
costs, traded at daily settlements. Averages a trade, in bp:

| Dated futures | Period | Trades | Gain before costs | Costs | Net (95% range) | Net total |
|---|---|---|---|---|---|---|
| **Gasoline and diesel** | 2010-2023 | 299 | 14 | 24 | -9 (-77 to 57) | -48% |
| | 2024-2025 | 48 | 44 | 24 | 20 (-175 to 180) | -0.2% |
| | 2026 | 18 | -93 | 26 | -119 (-512 to 207) | -17% |
| | 2024-2026 | 66 | 7 | 25 | -18 (-184 to 129) | -17% |
| WTI, Brent and gas, for comparison | 2010-2023 | 421 | 33 | 15 | 18 (-44 to 77) | -5% |
| | 2024-2026 | 99 | 105 | 15 | 90 (-37 to 198) | +33% |

Cumulative P&L chart and the full statistics: [gasoline and diesel](strategy_fade_products-statistics.md).

**Fail on every mark but the number of trades.** The gain before 2024 was 0.6 times the costs and 2 were needed. Both later periods lost, and
in 2024-2026 the rule did no better than on ordinary days (it beat 52% of random sets). Diesel gained before costs until 2026, while
gasoline lost before 2024.

**Nothing of its own.** Trades opened when the rule had no matching WTI trade lost 253 bp each in 2024-2026 before costs, on only 14
trades. What gain there was came from trades that WTI made too.

**The energy result is weaker than it looked.** On dated futures and by this same code, WTI, Brent and gas made 33% in 2024-2026,
not the 70% of the funds, and the range includes zero. Before 2024 they lost 5% after costs. The two tests differ in timing: funds trade
the next morning, futures at the next afternoon's settlement. Gasoline shows the same split. On the fund UGA it gained 79 bp a trade net in
2024-2026 (-83 to 240). A real edge should not depend that much on a few hours. With this failure, the energy version is no longer a lead.

A separate recalculation from the settlements matched within 2 bp a trade in each market and period, apart from one diesel trade still
open on the last day, which it leaves out.

To rerun: `python -m perps.strategy_fade_products run`, then `report`.

## Pairs trading by cointegration and copula (Alfredo's request, outside the original six)

Does a mean-reversion pairs strategy make money when the spread is modelled statistically, on pairs such as gold and silver or Brent and WTI?
**No. 3 rules, 8 readings, 0 passed.** The frozen rules are in [rules/strategy-pairs.md](rules/strategy-pairs.md). Settings are those of Rad, Low and
Faff (2016). Energy is on dated futures, metals on funds, crypto on Binance perps, all with Kalshi's costs.

| Reading | Before 2024 | Gain / costs | Trades | 2024-25 | 2026 | Verdict |
|---|---|---|---|---|---|---|
| Cointegration, WTI-Brent | -0.5% | below 0 | 4 | not opened | not opened | Fail: cost check |
| Cointegration, gold-silver | +0.3% | 3.8 | 8 | -0.1% | not opened | Fail: lost in 2024-25 |
| Cointegration, all five pairs | -3.9% | below 0 | 28 | not opened | not opened | Fail: cost check |
| Copula, WTI-Brent | +3.0% | 1.2 | 60 | not opened | not opened | Fail: cost check |
| Copula, gold-silver | -28.8% | below 0 | 57 | not opened | not opened | Fail: cost check |
| Copula, all five pairs | -17.6% | below 0 | 228 | not opened | not opened | Fail: cost check |
| Cointegration on quoted prices, WTI-Brent | +2.8% | 3.7 | 2 | 0.0%, no trade | not opened | Fail: no gain in 2024-25 |
| Cointegration on quoted prices, three energy pairs | +12.9% | 5.2 | 14 | +0.4% | -7.2% | Fail: lost in 2026 |

Totals over the period, after costs. Trades are those before 2024. Charts and full statistics: [cointegration](strategy_pairs_cointegration-statistics.md),
[copula](strategy_pairs_copula-statistics.md), [cointegration on quoted prices](strategy_pairs_cointegration_on_quoted_prices-statistics.md).

**The third rule was added after the first two failed.** They read chained returns, and a check of the prices showed the link is not there. It was frozen
before any result of its own, and it raised the count of tries from 6 to 8.

**The energy link is real, but much of it cannot be earned.** Up to 2023, on quoted prices, WTI and Brent are strongly tied together and a gap halves in about 30
days. Gasoline-WTI and diesel-WTI are tied too. On what a holder earns, with rolls, none of the three is. When a gap is wide,
the futures curves already price in part of its closing, and the holder pays that at each roll. In the third rule, before 2024, the roll took between half and two thirds of
what the gaps gave back (`tables/strategy_pairs_links.csv`; the higher figure is from the separate recalculation).

| Pair, to 2023 | Quoted prices: chance of no link | Gap halves in | Chained returns: chance of no link |
|---|---|---|---|
| WTI-Brent | below 0.1% | 30 days | 49% |
| Gasoline-WTI | 0.1% | 30 days | 66% |
| Diesel-WTI | 1.3% | 43 days | 97% |
| Gold-silver | no curve | 594 days | 71% |
| Bitcoin-Ether | no curve | 177 days | 66% |

**Gold and silver are not tied together.** Over 2006-2023 the test finds no link. In one-year windows it finds one 8% of the time, against 5% expected by luck. That
agrees with the earlier fail on the plain ratio.

**The copula did no better.** It is almost always in the market and loses when one side runs away: gold-silver lost 21% from September 2010 to July 2011
and 15% from July 2020 to May 2021. Costs are not the reason there; before costs it lost 27%.

**April 2020 made the third rule's early profit.** 2020 alone gave +19.5%, and without the best month the years before 2024 lost 1.7%. In 2026 it sold diesel against WTI
from October 2025 to December 2026, and that trade alone lost 17% of a pair's money.

**A perp has no roll fee.** Leaving roll fees out changes no verdict. A perp settles the curve through funding instead, and Kalshi's paid only 25% of the
slope in Brent in the one month measured. How that would change these trades is not known and was not tested.

**Checks.** A separate recalculation, with its own signals and accounts, matched every energy and metals pair closely for both cointegration rules: the largest
difference was 7 points on gasoline-WTI before 2024 (+37% against +44%), the rest within 2. For the copula, WTI-Brent and gold-silver came within 2 points. Gasoline and
diesel moved by 5 and 12 points, and diesel changed sign, when only a Student t copula was fitted. With the same fits, the accounts agreed within 1 point.
So the copula result depends on fitting details. Bitcoin-Ether was not recalculated.

2024-2025 is used up for cointegration on gold-silver and quoted WTI-Brent, and 2024-2026 for the three energy pairs. To rerun: `python -m perps.strategy_pairs build`, then
`check --readings "I gold-silver"`; for the third rule `build`, `check` and `final` with `--readings "Q wti-brent" "Q three energy"`; then `links` and `report`.

## Hedged funding on energy (approved by Alfredo, outside the original six)

Short the Kalshi perp and hold the two futures months its index blends. The frozen rule is in
[rules/strategy-energy-hedge.md](rules/strategy-energy-hedge.md). 2 rules on 3 markets, 6
readings. **It could not pass, only fail or earn a recheck: 3 earned one, 3 failed.** Returns
are above Treasury bills, on an account split evenly between Kalshi and a futures broker.
Both legs are priced at 14:30 ET from real bids and offers, bought from Databento for $1.00.

| Reading | Days | Net in total | Range, a year | 1.5x costs | Without best month | Verdict |
|---|---|---|---|---|---|---|
| WTI, A always | 69 | +3.2% | 5.9% to 25.5% | +3.0% | +1.2% | Recheck |
| WTI, B when it pays | 56 | +2.1% | 1.7% to 24.5% | +2.0% | +0.1% | Recheck |
| Brent, A always | 36 | +2.4% | 10.9% to 40.4% | +2.2% | +1.1% | Recheck, but 23 of its days gave the idea |
| Brent, B when it pays | 23 | +1.3% | 11.2% to 35.4% | +1.2% | -0.04% | Fail: loses without its best month |
| Gas, A always | 36 | -1.9% | -139% to 72% | -2.1% | -3.1% | Fail: lost money |
| Gas, B when it pays | 23 | +1.1% | -105% to 65% | +1.0% | -0.1% | Fail: range includes zero, loses without its best month |

On the clean days alone, before December's gap was seen, WTI A made 3.2% (range 7.0% to 26.9% a year).

**Why it paid.** When later futures months are cheaper, a one-month index loses a little value
every day. In gas, funding paid longs back for most of that. In WTI the perp sat on its index and
longs were not paid back; from October to November they even paid funding on top. In bp a day,
rule A:

| | Slide and price gap | Funding | Trading costs | Interest | Net |
|---|---|---|---|---|---|
| WTI | 4.5 | 1.1 | -0.3 | -0.7 | 4.6 |
| Brent | 9.9 | -1.7 | -0.8 | -0.7 | 6.6 |
| Gas | 20.4 | -24.0 | -1.1 | -0.7 | -5.4 |

**It had nearly stopped in WTI.** This was worked out after the result. Net per day was 7.4 bp in
October, 6.0 in November and 0.3 in December (range -13% to +15% a year). The slide shrank from
6.0 to 3.3 bp and funding turned from +2.3 to -1.2.

**What the ranges leave out.** They cover ten weeks of one curve shape. Since 2010 the WTI
curve sloped the paying way on only 42% of days, Brent 69% and gas 23%. Rule A would have been on
the wrong side of the curve otherwise; rule B would have stood aside.

**Liquidation.** The legs are in separate accounts. After a 10% drift the Kalshi half survives a
20% rise. WTI rose more than that within two trading days in 13 of 4,171 windows since 2010: ten
in spring 2020 and three in March 2026. The futures half would have been wiped out in April 2020.

**Other limits.** Order book depth was not measured. With whole contracts only, WTI A makes 2.5%
on $10,000 and 3.0% on $100,000. The smallest Brent contract is about $90,000. The futures
commission is from memory.

**Checks.** A separate calculation from the raw quotes gives the same gap for WTI (4.2 bp of the
starting price against 4.5 of the account) and 4.2 to 4.3 when both legs are priced at 11:00 or
9:30 instead. Settlement prices with assumed gaps give the same verdicts. One change was made
after the first run, which could not price the small contracts on their last days: a futures month
is now dropped two trading days before its last one, not on it. On settlements that moved WTI A
from 3.5% to 3.2% and changed no verdict.

To rerun: `python -m perps.energy_quotes FOLDER`, then `python -m perps.strategy_energy_hedge
--quotes data/perps/clean/databento/energy_hedge_small.parquet`. Statistics and chart:
[on quotes](strategy_energy_hedge_quotes-statistics.md), [on settlements](strategy_energy_hedge-statistics.md).

## Weather: warmer winters, hotter summers and forecasts (Alfredo's request, outside the original six)

Do energy prices follow the weather, and can forecasts be traded? **Gas follows winter weather, but only in hindsight. None of the trading rules
made money: 3 rules, 9 readings, 0 passed.** The frozen rules are in [rules/strategy-weather.md](rules/strategy-weather.md).

### Explanation: what prices did (hindsight, cannot be traded)

![Seasons](charts/strategy_weather_seasons.png)

- **Gas in winter: clear.** For each degree C a day that a whole winter was colder than the 10 years before, gas earned 18 points more (95% range 5 to 32; 16 winters). Within single winter months it is 4.0 points a degree (1.8 to 6.1). Gas lost money in all five of the warmest winters, 37% on average, and 5% on average in the five coldest.
- **Diesel in winter: weak.** 1.1 points a degree by month (0.1 to 2.1), and nothing clear over whole winters.
- **Gas in summer, and WTI, Brent and gasoline in either season: no clear link.** Demand for oil and world events swamp the weather.
- **Gold and silver**, included as a check, show no link with same-day forecast changes or by month or season, as expected.
- **Climate.** Since 1991 winter heating demand has fallen about 2.6% a decade (0.6 to 4.7) and summer cooling demand has risen 5.6% (3.5 to 7.8). That is slow next to the swings from one year to the next.
- **Forecast changes.** A typical (one standard deviation) change toward cold moved gas 20 bp the same day in winter (3 to 37), and one toward heat 15 bp in summer (1 to 29). The day before, the winter move was 25 bp (8 to 43), so the market acts on earlier runs. The summer effect was 32 bp before 2020 and is absent since. No oil market moved the expected way that day.

That day-before table was added after the same-day result. It has one warning in it: gold and silver also show "clear" moves there, of opposite signs, which must be luck. Treat
single lines of it with care. Numbers: `tables/strategy_weather_same_day.csv`, `_timing.csv`, `_longer.csv`, `_seasons.csv`, `_climate.csv`.

### Trading: only what was known at the time

| Reading | Before 2024, net | Gain / costs | Trades | 2024-25 | 2026 | Verdict |
|---|---|---|---|---|---|---|
| Forecast change, gas | -56% | 0.2 | 620 | not opened | not opened | Fail: cost check |
| Forecast change, diesel | -78% | below 0 | 328 | not opened | not opened | Fail: cost check |
| Forecast change, oil | -39% | 0.4 | 1,860 | not opened | not opened | Fail: cost check |
| Outlook, gas | +208% | 4.4 | 101 | -52% | not opened | Fail: lost in 2024-25 |
| Outlook, diesel | -35% | below 0 | 59 | not opened | not opened | Fail: cost check |
| Outlook, oil | -35% | below 0 | 303 | not opened | not opened | Fail: cost check |
| Season so far, gas | -11% | below 0 | 54 | not opened | not opened | Fail: cost check |
| Season so far, diesel | -39% | below 0 | 28 | not opened | not opened | Fail: cost check |
| Season so far, oil | +7% | 1.3 | 162 | not opened | not opened | Fail: cost check |

Charts and full statistics: [forecast change](strategy_weather_forecast_change-statistics.md), [outlook](strategy_weather_outlook-statistics.md),
[season so far](strategy_weather_season_so_far-statistics.md).

**The gas outlook rule looked good and then failed.** It buys gas when the 10-day forecast is much colder (or in summer hotter) than normal, and sells when it is milder. Before 2024
the range of its Sharpe ratio already included zero (0.44, -0.08 to 0.94), and the best of nine worthless rules would do as well 32% of the time. Two years, 2012 and 2021, gave most of the gain. In 2024-25 it won 5 of
19 trades and did worse than 96% of the same trades with random direction.

**Why hindsight does not help.** Gas is priced on the forecast everyone sees. What moves it is the part nobody forecast, and by the 2:30 PM settlement the change is in the price.
A warm season so far did not mean lower prices in the month after either.

**Not covered.** The European model, 11-15 day forecasts, trading minutes after a forecast run, European weather and TTF gas, and the published
trade between two gas contract months, which a perp cannot make. NOAA's forecasts for January to September 2020 came from an older, weaker model.

**Checks.** A separate recalculation rebuilt the US signals, contract rolls and account for the gas outlook rule. Forecast signals matched (correlation above 0.999; the only real gap is
28 August 2020, when two files are missing from NOAA's archive). It made +213% against +208% before 2024, and -51% against -52% in 2024-25. The other readings were not recalculated.

2024-2025 is used up for the gas outlook rule; the explanation tables show all years for weather against these prices. To rerun: `python -m perps.weather_download actuals`, then `forecasts`, then
`python -m perps.strategy_weather build`, `check --readings "O gas"`, `explain` and `report`.

## Where do commodities mean-revert? (Alfredo's question, a measurement and not a strategy)

![Share of moves given back, by market and horizon](charts/study_reversal.png)

**Only over minutes, and the reversal is too small to pay Kalshi's costs with market orders.** No commodity
shows reliable reversal at any horizon from one hour to one year.

Design, fixed first: [rules/study-reversal.md](rules/study-reversal.md). Every market and horizon is in
`tables/reversal.csv`. Costs are the lowest fee tier plus spread. No rule was traded, so there is no P&L curve or verdict.

| Where reversal passes the luck test | Share of a move undone | Average gain, all moves | Average gain, large moves | Round-trip cost |
|---|---|---|---|---|
| Gas futures, 1 to 10 minutes, Thursday mornings 2010-23 | 3% to 4% | 0.1 to 0.8 bp | 1.1 to 4.8 bp | 16 bp |
| WTI futures, 2 minutes, 2010-23 | 1% | 0.1 bp | 0.2 bp | 8 bp |
| Silver on Kalshi, 15 minutes, Sep-Dec 2026 | 5% | 0.6 bp | 3.4 bp (1.9 to 4.8) | 3.3 bp |
| Crypto on Kalshi, 1 to 5 minutes, Jun-Dec 2026 | 1% to 3% | 0.1 to 0.2 bp | up to 0.9 bp | 25 to 28 bp |

- **Silver is the closest.** Large 15-minute moves break even, and the effect was weaker in the second half (8% undone, then 3%). Gold,
  platinum and palladium lean the same way at 15 to 30 minutes but do not pass the luck test.
- **WTI, Brent and gas on Kalshi itself show no minute reversal**, on 5 to 10 weeks of quotes.
- **Days to months lean the other way.** Energy moves tended to continue over a week and a month (Brent 21%, WTI 12% at one month, before 2024), but not beyond
  luck across the set. Momentum tests on these markets have already failed.
- **Spot is not the same as futures.** Spot gas undid 10% of its two-day moves, which passes the luck test within its own set. The futures undid 1%: they already price the return to normal.
- **Three months and longer is not settled.** One year has only about 13 separate stretches, so a moderate effect there could go unseen.
- Binance hourly prices show no reversal in any commodity that passes the luck test either.

**Checks.** Quote midpoints have no bid-ask bounce, contracts are chained without roll jumps, and skipping a bar leaves every pass in place. A separate
recount without shared code gave the same signs and similar sizes for silver, gold, platinum and Bitcoin. Counting real bid and ask with a slightly
different volatility measure, large silver moves lost 0.8 bp after costs. Funding is left out, which flatters long horizons.

Daily prices after 2023 were not opened for this. To rerun: `python -m perps.study_reversal run`, then `charts`.
## Moving average crossover with RSI (Alfredo's request, outside the original six)

The momentum strategy commodity traders describe: go with the 20-day average crossing the 50-day one, hold until the opposite crossing. Does RSI(14) improve the
entry? **No reading passed and RSI added nothing measurable: 4 rules, 12 readings, 0 passed.** The frozen rules are in
[rules/strategy-crossover.md](rules/strategy-crossover.md). Energy is on dated futures, metals on funds, all with Kalshi's costs.

| Reading | Before 2024, net | Gain / costs | Sharpe (range) | 2024-25 | 2026 | Verdict |
|---|---|---|---|---|---|---|
| Crossover alone, all ten | -40% | below 0 | 0.03 (-0.41 to 0.45) | not opened | not opened | Fail: cost check |
| RSI agrees, all ten | -34% | below 0 | 0.05 (-0.39 to 0.48) | not opened | not opened | Fail: cost check |
| RSI not stretched, all ten | -42% | below 0 | 0.02 (-0.42 to 0.47) | not opened | not opened | Fail: cost check |
| RSI pullback, all ten | -27% | below 0 | 0.02 (-0.42 to 0.46) | not opened | not opened | Fail: cost check |
| Crossover alone, energy | +127% | 2.9 | 0.36 (-0.17 to 0.87) | -43% | not opened | Fail: lost in 2024-25 |
| RSI agrees, energy | +112% | 2.8 | 0.34 (-0.20 to 0.86) | -42% | not opened | Fail: lost in 2024-25 |
| RSI not stretched, energy | +131% | 2.9 | 0.36 (-0.17 to 0.88) | -43% | not opened | Fail: lost in 2024-25 |
| RSI pullback, energy | +48% | 1.97 | 0.24 (-0.26 to 0.80) | see below | not opened | Fail: cost check, which needs 2 |
| Crossover alone, metals | -72% | below 0 | -0.09 (-0.53 to 0.33) | not opened | not opened | Fail: cost check |
| RSI agrees, metals | -68% | below 0 | -0.07 (-0.51 to 0.36) | not opened | not opened | Fail: cost check |
| RSI not stretched, metals | -74% | below 0 | -0.11 (-0.55 to 0.32) | not opened | not opened | Fail: cost check |
| RSI pullback, metals | -65% | below 0 | -0.15 (-0.60 to 0.31) | not opened | not opened | Fail: cost check |

Totals over the period, after costs. Metals start in 2005, energy in 2010. Sharpe ratios are for the years before 2024. Charts and full statistics:
[all ten](strategy_crossover_all_ten-statistics.md), [energy](strategy_crossover_energy-statistics.md), [metals](strategy_crossover_metals-statistics.md).

**RSI did not help.** Sharpe ratio less the baseline's, before 2024: from -0.12 to +0.03, and every range includes zero (`tables/strategy_crossover_build_rsi.csv`).
Two of the three filters hardly act, because a crossing on daily closes already comes with RSI on the right side of 50 and seldom beyond 70. They
held back about 1 entry in 6 and 1 in 11. Waiting for a pullback acts on most trades, and in energy it earned less.

**Energy worked, then stopped.** It made money in 9 of the 13 full years to 2023, but the best of 12 worthless rules would do as well 28% of the time. In 2024-2025 it won 20 of 62
trades and lost in 6 of 8 quarters. Costs are not the reason: with none it still lost 39%. It did worse than 94% of the same trades with random direction.

**Metals never worked.** All of gold, silver, platinum, palladium and copper lost before 2024 with the crossover alone. Metals after 2023, the 2025 rise included, was not opened.

**Being late did not cost anything here** (`tables/strategy_crossover_late.csv`, before 2024, information only). In energy, entering 5, 10 or 20 days after the crossing gave Sharpe ratios of 0.39, 0.48 and 0.37
against 0.36 on time. Those gaps are well inside the noise. The gains come from a few long trends, and about 1 trade in 3 wins.

**Other averages do not change the picture** (`tables/strategy_crossover_averages.csv`, before 2024, information only). Of 21 combinations none has a range above zero. In energy the results go from
+151% for 5/20 to -69% for 50/200, with no pattern to trust. By market, for all four rules: `tables/strategy_crossover_markets.csv`.

**Kalshi's funding could be worse than assumed.** If every position paid a bad day's Kalshi funding every day, every reading would lose nearly everything. That is harsher than
real, and partly counts the futures curve twice.

**Checks.** A separate recalculation, with its own contract chaining, signals and accounts, matched every energy result within 1 point and the others within 3.
It also printed the pullback rule on energy for 2024-2025, which should have stayed closed: -24%. No verdict used it.

2024-2025 is now used up for crossovers on energy. To rerun: `python -m perps.strategy_crossover build`, then
`check --readings "M energy" "C energy" "L energy"`, `explain` and `report`.
## Silver reversal with resting orders (follow-up to the reversal study)

Betting against large 15-minute silver moves with resting orders, which pay 0.12 bp a side instead of 0.72 and do not pay the spread.
**Fail, on both steps: 1 rule, 1 reading, 0 passed.** The frozen rule is in [rules/strategy-silver-resting.md](rules/strategy-silver-resting.md).
Full statistics and the P&L chart: [strategy_silver_resting-statistics.md](strategy_silver_resting-statistics.md).

**A. The reversal was not there before September.** Binance silver minutes, January to 2026-09-10, never opened before: a 15-minute move gave back -0.2% of itself
(chance from luck 81%), and betting against large moves lost 1.6 bp before costs (range -3.7 to +0.5). On Kalshi from September to December the same number was 5%.

**B. Resting orders made it worse** (Kalshi, 2026-09-10 to 12-26, fills from all 2.5 million public trades).

| Fills | Orders | Filled at least in part | Gain a trade before costs | Costs | Net a trade (range) | Net total |
|---|---|---|---|---|---|---|
| Strict, used for the verdict | 1,204 | 86% | -3.5 bp | 0.8 bp | -4.3 bp (-6.5 to -2.1) | -50% |
| Best case, information only | 1,197 | 88% | -2.4 bp | 0.7 bp | -3.2 bp (-5.4 to -0.9) | -48% |
| Market orders, information only | 1,254 | 100% | +1.4 bp | 5.1 bp | -3.7 bp (-5.5 to -1.8) | -38% |

**Why: the fills choose the losers.** After the 674 orders that filled completely, silver moved a further 8.3 bp against the bet by the 15-minute mark. After the 172
that never filled, it moved 23.3 bp in favor. The signal earns on average only because of the trades a resting order misses. Being first in the queue barely helps, so
the result does not hang on the fill assumption, and it loses before any fee.

**After the fact, information only.** Binance silver shows the same reversal as Kalshi over Kalshi's own months (5.0% given back, large moves +3.5 bp). So it was a feature
of silver from September to December 2026, not of Kalshi, and it was absent in the eight months before.

**Checks.** The trade record adds up to Kalshi's own candle volume in every minute. A separate recount with its own signal, fills and accounts gave the same 1,204
orders and 1,031 trades, -4.3 bp a trade and $5,024 left of $10,000, against $5,029.

Step C, a verdict on data after 2026-12-26, is not run, because the rule said to stop if either step failed. Kalshi silver minutes and trades to 2026-12-26 and Binance
silver minutes to 2026-12-26 are used up for this. To rerun: `python -m perps.strategy_silver_resting download`, then `reversal` and `fills`.
## Replicating "Machine Learning WTI Crude Oil Price Predictions" (Alfredo's request, a study and not a strategy)

[Jin and Xu (2025)](https://ideas.repec.org/a/wsi/jicepx/v16y2025i01ns1793993325500048.html) forecast daily WTI with Gaussian process regression and report a relative RMSE of 2.2743% from April 2022 to April 2024.
**We could not reproduce that number, and the recipe did worse than repeating yesterday's price in both periods and on both price series.** The frozen design is in
[rules/study-gpr-paper.md](rules/study-gpr-paper.md). The full text is paywalled, so detailed settings come from the same authors' corn paper.

![The recipe against no change](charts/study_gpr.png)

| Period and prices | Relative RMSE, recipe | Same as yesterday | Squared error removed (range) | Days with the right direction (range) |
|---|---|---|---|---|
| Apr 2022 to Apr 2024, spot | 2.48% | 2.43% | -4.0% (-8.9 to +0.4) | 47% (42 to 51) |
| Apr 2022 to Apr 2024, futures | 2.54% | 2.45% | -7.5% (-15.0 to -0.9) | 45% (41 to 49) |
| Apr 2024 to Dec 2026, spot | 3.35% | 3.20% | -9.6% (-18.7 to -1.6) | 48% (44 to 52) |
| Apr 2024 to Dec 2026, futures | 3.13% | 3.06% | -4.4% (-10.4 to +0.9) | 50% (46 to 54) |

| Question | Answer |
|---|---|
| Same number as the paper? | No: 0.20 (spot) and 0.27 (futures) points away, with 0.15 allowed |
| Better than no change? | No, in neither period |
| Right direction? | No, in neither period |
| Trade to test? | None. The design asked for both marks in both periods first, so there is no backtest and no P&L chart |

**Why 2.27% sounds better than it is.** Oil moved about 2% a day, so repeating the last price already gives 2.43% to 2.45% and a 98.5% correlation with the actual price. Shifting the assumed start and end days within April moves this between 2.34% and 2.47%.
To reach 2.2743% a model must remove 12% to 14% of the squared error of that guess. Nothing here removed any in that period: not other lags (1, 5, 15, 20), one model fitted on all days, or a linear regression.

**The search saw it too.** On the training years the best of the 60 choices had an average fold error of $1.82 on futures and $1.79 on spot, against $1.76 and $1.77 for no change. A check against no change would have stopped the method before the test.

**The April 2020 crash is not the reason** (after the fact, `tables/study_gpr_explain.csv`). Leaving out the 11 training rows it touches gives 2.47% on spot and 2.51% on futures, still worse than no change.
It does make single fits fragile: one spot model fitted on all days reached 6.7%.

**We cannot say how the paper got 2.27%.** It may use another price series, other days or other settings; the full text would tell. Its public abstract gives no comparison with no change. The authors' corn paper does, and there the
no-change row looks wrong, as read through a summary tool: a mean absolute error (0.1981) above the RMSE (0.1579), which is impossible, and a relative RMSE of 2.64% where public front-month corn prices from Yahoo give 1.93%. Their model's 1.85% is close to that.

**Checks.** The first run was wrong and was thrown away; the design file says what happened. Fits now give the same likelihood as scikit-learn at the same settings, and the same forecasts to 9 decimals. No change on Yahoo's prices is 2.45%, the same as on ours.

To rerun: `python -m perps.study_gpr paper` (about 45 minutes), then `later`, `explain` and `charts`.

## Replicating "Predicting crude oil returns and trading position: evidence from news sentiment" (Alfredo's request)

[Jung and Kim (2025)](https://doi.org/10.1108/JDQS-12-2024-0050) learn a sentiment score from oil news and report that going long or short on it for a day earns 0.8% a day before costs in WTI.
**Traded after the article's day is over, the rebuilt score lost 40% in 2017-2019 and 35% in 2020-2023 after costs. Fail, 0 of 2 readings.** The frozen design is in
[rules/study-sentiment-paper.md](rules/study-sentiment-paper.md); full statistics are in [study_sentiment-statistics.md](study_sentiment-statistics.md).

![Gain by timing](charts/study_sentiment_timing.png)

| Average gain a day before costs, bp (range) | 2017-2019 | 2020-2023 |
|---|---|---|
| Paper's claim | 80 | |
| Paper's method, same day, on its own training articles | 122 (101 to 144) | 95 (80 to 110) |
| Paper's method, same day, new articles | 8 (-9 to 26) | 10 (-20 to 37) |
| **Paper's method, after the article's day. This one decides** | **-3 (-18 to 13)** | **7 (-19 to 33)** |
| Paper's method, from 9:30 the next morning | -3 (-15 to 9) | 1 (-17 to 20) |
| Standard classifier, same day, new articles (after the fact) | 34 (18 to 51) | 68 (40 to 101) |
| Standard classifier, after the article's day (after the fact) | -10 (-24 to 5) | 20 (-7 to 50) |

![Cumulative P&L](charts/study_sentiment.png)

| Question | Answer |
|---|---|
| Does our score behave like the paper's? | **No, the control failed.** The weekly link with the same week's return is -0.13 (-0.27 to 0.03) in 2017-2019, against 0.44 in the paper |
| Is 0.8% a day the same-day move? | It fits, but is not proven. We only get near it with same-day prices, and with the paper's method only on articles it was trained on |
| Can it be traded? | No. Net loss in both periods, before costs too once compounded |
| Does the score go with trader positions? | No. Commercial t = -0.5, non-commercial 0.3 in 2017-2019, and nothing in 2020-2023 |

**What the failed control means.** This does not show that the paper's own score is empty. Our articles come from nasdaq.com, many about oil shares, not from the Wall Street Journal, the Financial Times and RTTNews. With 2,181 training
articles the method learned words like "Algeria", "body" and "exporter" that mean nothing in new years. The articles themselves are not empty: a standard classifier finds the same-day move in both
periods, clearly. That link is not there once the day is over, though 2020-2023 is too wild to exclude a small effect (up to 50 bp a day).

**Why 0.8% a day is hard to believe, from the paper's own numbers.**

- WTI moved 1.46% on an average day, up or down. Making 0.8% a day means catching 55% of what someone who knew every day's direction would earn. The Sharpe ratio would be above 6.
- The paper trains on 2014-2016 and says it tests on 2017-2019, but reports 192 weeks and 926 trading days. Counting 192 weeks back from the end of 2019 gives late April 2016, and there are 928 trading days from then. So about eight months of training articles seem to be in the test. On training articles our same-day gain is 122 bp.
- The score is fitted to the return of the article's own day, and the paper finds nothing in past weeks' scores. It says it trades when the article is released, but shows no intraday prices.

**Machine learning table.** On random picks of weeks, adding our score changed nothing (R-squared 0.41 without and 0.40 with, random forest, 2017-2019). For the next week every model did worse than a plain average, with or without the score.

**Checks.** On fake data the code found a planted same-day echo (117 bp) and nothing after it. A separate recount of the deciding trade with other code and the second futures month gave -2.9 bp a day, against -2.6.

**Not tested:** 2024-2026, since the archive ends in 2023, and the paper's own outlets. Prices of 2017-2023 and these articles are now used up for news sentiment. To rerun: `python -m perps.oil_news news`, `positions` and `markets`, then `python -m perps.study_sentiment paper`, `later`, `explain` and `report`.

## A news index of Middle East war risk (Alfredo's request, first factor of a planned set)

1.17 million headlines from GDELT, eight files a day from 2015 to 2026, are scored for how closely they match three sentences about war in the Middle East, then turned
into a daily index. **The index tracks the news well, but it does not forecast prices: 0 of 114 forecasts survive the correction for many tries, and all 3 trading rules failed before 2024.**
The design was frozen before any price was compared: [rules/study-news-risk.md](rules/study-news-risk.md). Statistics: [study_news_mideast_war_escalation-statistics.md](study_news_mideast_war_escalation-statistics.md).
The daily series is `tables/study_news_mideast_war_escalation_index.csv`, column `index`.

![Index](charts/study_news_mideast_war_escalation_index.png)

**Is the index sound? Six of seven marks met, so gate 1 is not passed.**

| Check | Result | Mark |
|---|---|---|
| Two rewordings of the sentences, lowest correlation | 0.90 | 0.9 |
| Two other embedding models, lowest correlation | 0.87 | 0.7 |
| Half the files against the other half | 0.80 | 0.6 |
| Weekly link with the published geopolitical risk index, before 2024 | 0.34 (0.51 since) | 0.3 |
| Link with the amount of all news | 0.17 | at most 0.3 |
| Known shocks spotted within three sessions | 16 of 16 (13% by chance) | 70% |
| Strong headlines that fit, read by Claude | **75 of 100** | 80 |

A stricter cut for strong headlines fits about 95 of 100, but then the rewordings agree only 0.83. The day-to-day **change** of the index, which the tests use, is noisier: 0.54 between halves.

**Does it go with prices? Weakly, on the same day only. Gate 2 is not passed.**

![Links](charts/study_news_mideast_war_escalation_links.png)

| Tests, 2016-2023 | Number | p below 5% | Expected by chance | Survive the correction |
|---|---|---|---|---|
| Same day, week or month | 57 | 6 | 3 | 0 |
| Forecast, 1 to 3 days, 1 to 2 weeks, 1 month | 114 | 7 | 6 | 0 |

- **Oil, same day:** a one standard deviation rise goes with +12 bp in Brent in 2016-2023 (0 to 24), +1 bp in 2024-2025, +42 bp in 2026 (7 to 76), and 7 bp for 2024-2026 together (-10 to 24). It explains 0.2% of Brent's daily moves.
- **A few days make most of it:** without the 10 most influential of 2,722 days the Brent link falls from 11 to 6 bp and its range includes zero. Abqaiq in September 2019 (Brent +15%) is the largest.
- **Gold:** nothing before 2022, +7 bp since (1 to 13). Noticed after the fact.
- **Spreads:** Brent less WTI and near less far months show nothing. Gasoline and diesel lag crude on such days (-8 and -9 bp), but neither survives the correction.
- **Weekly and monthly** links are no clearer than daily ones. No frequency or lag forecasts.
- **Walk forward:** at most 1 of 19 daily forecasts and no weekly one beat a plain average in any period, about what chance gives.
- **Regimes:** the oil link is 7 bp in 2016-2021 and 13 bp in 2022-2026, neither clear of zero.

![Stability](charts/study_news_mideast_war_escalation_stability.png)

**After a jump in the index** (30 of them), Brent rose 1.2% on the day, and on average had given it back within three weeks. The fall afterward is not distinguishable from chance.

**Other choices.** Across 18 versions the same-day oil link before 2024 stays positive every time, but is significant in only 44% of them, so it is fragile. Holding a broad commodity index fixed too, which is mostly oil, cuts it to 2 bp.

**Trading rules. 3 readings, 0 passed.** All lost before costs in 2016-2023, so 2024-2026 was not opened.

| Rule | Gain before costs on $10,000 | Costs | Net | Sharpe (range) | Verdict |
|---|---|---|---|---|---|
| P. Long the two markets that gain most with tension, short the two that lose most | -$5,555 | $1,250 | -68% | -0.60 (-1.32 to 0.12) | Fail: cost check |
| T. The same, turned round after a week of falling tension | -$3,951 | $2,615 | -66% | -0.57 (-1.37 to 0.20) | Fail: cost check |
| O. WTI and Brent for five sessions after a one-day jump or drop | -$3,359 | $3,739 | -71% | -0.24 (-0.96 to 0.45) | Fail: cost check |

One or three markets a side also lost. Do not flip the rules on this evidence: the ranges include zero.

**Limits and untested assumptions**

- Eight 15-minute files a day are 1 in 12 of what GDELT saw. Files are missing in parts of 2018, 2020 and June 2025; 33 sessions since 2016 have no index.
- Headlines come from page addresses, which drop numbers and small words. English only.
- An index standardized on 120 sessions adapts: by late 2026 it reads below zero although the war news is still far above 2025. It measures news that is new, not the level of danger.
- The similarity score cannot tell escalation from a ceasefire reliably. The version that counts easing headlines against did no better.
- The sentences and known shocks were written with hindsight, and the models learned from text up to about 2021-2023.
- About 35 earlier tests here used the same prices. Only news after 2026-12-28 is a clean test.
- Not tested: moves inside the day, options, single shares, and correlations between factors, since only one exists. Oil moves within minutes of such news, so eight files a day are too slow to show whether a faster feed would help.
- One person's reading of headlines, and that person is Claude.

A separate recount of the index with other code correlates 0.9996 with it, and the same regression on the fund USO gives 11 bp, against 12.5 on WTI futures.

**Other factors.** A new one needs only an entry in `perps/news_factors.py`. By the frozen rule none was built, because this one did not pass the gates.

To rerun: `python -m perps.headlines collect` (40 minutes), `python -m perps.news_markets`, `python -m perps.news_index models`, `python -m perps.news_index score mideast_war_escalation` (35 minutes),
then `python -m perps.study_news_risk` with `quality`, `links`, `robust`, `periods`, `shocks`, `trade` and `report`.

## Supply gap: forecasts of tightness against the futures curve (Alfredo's request)

**Not strong enough to trade. 2 readings, 0 passed.** Held three months it made money, but too little to tell from luck. Held one month it made nothing.

The idea was to find shortages and gluts the market has not fully priced, and hold for the medium term. Official forecasts, exactly as first published, say how tight
each of 13 energy and farm markets will be. The futures curve and the past three months' move say how tight the market already treats it. The book is long the four
markets where forecasts are tightest beyond what prices show, and short the four at the other end. The [rule](rules/strategy-supply-gap.md) was frozen before the prices were downloaded.

![Supply gap](charts/strategy_supply_gap.png)

| October 2013 to December 2023 | Net | Sharpe (97.5% range) | Costs | At double costs | Worst fall | Verdict |
|---|---|---|---|---|---|---|
| A. Held one month | -0.8% | 0.05 (-0.80 to 0.90) | 8.4% | -9.5% | -32% | Fail |
| B. Held three months | +31.6% | 0.31 (-0.53 to 1.12) | 7.0% | +22.5% | -24% | Fail: range includes zero |

Because neither passed, **2024 to 2026 was not opened for this rule**. The [full statistics](strategy_supply_gap-statistics.md) are on their own page.

**The forecast score itself is sound.** It agrees with the market on average (correlation 0.35, mark 0.2) and had the right sign in 9 of 9 known gluts and shortages. Cattle is the exception: no link at all.

**Shown, not judged**

- **Forecasts alone:** -17% held one month, +13% held three.
- **Curve and move alone** (long what already looks tight): -58% either way. Following the market's own signals was the losing side in these years.
- **Energy or farm alone:** held three months, +32% and +1%. Neither is clear of zero.
- **Across markets, three months ahead:** a tighter forecast went with higher returns once curve and move are held fixed (t 2.4). It is the only one of 12 such figures above 2, so chance could explain it, and one month ahead shows only t 1.5.
- **Which part?** The level of expected stocks does more than the revision, which adds nothing. Supply changes point the right way more than demand changes, but neither is clear.

**Limits**

- The test needs a Sharpe of about 0.7 to pass. A real but modest edge of 0.3 would fail about nine times in ten, so this does not prove there is none.
- 13 markets, five of them energy that moves together. Metals, coffee, sugar, cocoa and cotton are missing.
- The first position is in October 2013, not July as the rule says, because the scores needed three more months of history. Kansas wheat joins in 2017.
- After the freeze, the code was changed twice before any result: four empty settlements were removed, and a market closed on a month end keeps its last chosen contract.
- Fills are at the next settlement with fractions of a contract. Reading B's profit is only 22.5% at double costs.
- Energy prices of these years have been used by about 20 earlier tests here. Crop and livestock futures had not been used.

A separate recount from the raw price table, with no costs, gives +8.3% and +40.5%, against +8.6% and +41.4%.

To rerun: `python -m perps.balances steo`, `wasde`, `clean`; `python -m perps.databento curves`; then `python -m perps.strategy_supply_gap agree`, `build`, `report`.

## Curve momentum: have nearby futures been beating the next ones? (Claude's idea, approved by Alfredo)

**A near miss, not a pass. 2 readings, 0 passed.** Trading nearby contracts tripled the account over 12.5 years, but the range for its Sharpe still includes zero. Nearby against next contract made nothing after costs.

Each month the 13 energy and farm markets are ranked by how far the nearest contract has beaten the next one over 12 months. The book buys the top four and sells the
bottom four. This is "basis-momentum" from Boons and Prado (Journal of Finance, 2019). The [rule](rules/strategy-curve-momentum.md) was frozen before any score or return was computed.

![Curve momentum](charts/strategy_curve_momentum.png)

| July 2011 to December 2023 | Net | A year | Sharpe (97.5% range) | Costs | At double costs | Worst fall | Verdict |
|---|---|---|---|---|---|---|---|
| A. Nearby contracts | +213% | 9.6% | 0.55 (-0.08 to 1.20) | 24% | +172% | -48% | Fail: range includes zero |
| B. Nearby against next contract | -2.9% | -0.2% | -0.07 (-0.69 to 0.52) | 14% | -15.6% | -12% | Fail: lost money |

Costs are totals, as a share of the starting account. Because neither passed, **2024 to 2026 was not opened for this rule**. The [full statistics](strategy_curve_momentum-statistics.md) are on their own page.

**Shown, not judged**

- **After the paper's data ended** (March 2014 on), reading A had a Sharpe of 0.66 (-0.08 to 1.41). Before that it had 0.18. The paper reports 0.92 before costs; here it is 0.61 before costs.
- **It is not ordinary momentum or curve slope.** Ranked on those alone, the same book lost 73% and 68%.
- **Random rankings:** reading A beat 98.5% of 200 before costs, reading B 89.5%.
- **Energy or farm alone:** Sharpe 0.66 (0.10 to 1.26) and 0.31 (-0.29 to 0.92). The energy range clears zero, but it is one of many side figures and holds only five markets, so it is not a pass.
- **Where the profit came from:** gas gave about a third of it, all from being short, and soybean oil a quarter. No single market explains it: without gas the Sharpe before costs is 0.43, without soybean oil 0.46.
- **Which years:** 2022 made +54%, about a third of the total. Without it the Sharpe before costs is 0.44. It lost 16%, 16% and 11% in 2012, 2020 and 2021.
- **Buy and hold** of all markets, at half the size, made 7%.

**Limits**

- The test needs a Sharpe of about 0.63 to pass. A true 0.55 would fail more often than not, so this does not show there is no edge.
- A 48% fall, from April 2020 to early 2022, is what holding this would have meant.
- 13 markets, not the paper's 21. Its metals and softs are missing.
- Shorting gas in regular futures earns the curve. On Kalshi that arrives as funding, which paid only part of the slope in the one month checked, so reading A does not carry straight over.
- The paper's definitions were read through a tool that summarizes its draft, not from the printed article.

## Volatility spikes and price rebounds (Alfredo's request, a measurement)

**Volatility falls back within weeks, but the price does not rebound in any way that beats an ordinary day.** 51 comparisons
across shares, oil and metals: one passed the luck test, and it points the other way, to share indexes slipping the day after volatility calms.

A shock is a day when the price falls and its volatility index jumps, both by at least 1.5 standard deviations. The
[design](rules/study-vol-shock.md) was fixed before any return was computed. Everything stops at the end of 2023; 2024 to 2026 was not opened.

![Price paths after shocks](charts/study_vol_shock.png)

### How fast does each go back?

| Market | Shocks | Volatility jump undone after 5 / 10 / 21 days | Days to regain the lost price | Same for ordinary days | Regained within 63 days | Ordinary |
|---|---|---|---|---|---|---|
| S&P 500 | 180 | 36% / 55% / 60% | 8 | 11 | 89% | 86% |
| Nasdaq-100 | 113 | 30% / 51% / 59% | 10 | 12 | 83% | 84% |
| Russell 2000 | 113 | 27% / 43% / 54% | 15 | 12 | 80% | 84% |
| WTI | 77 | 16% / 30% / 64% | 21 | 15 | 69% | 73% |
| Brent | 62 | 29% / 36% / 69% | 23 | 15 | 65% | 75% |
| Gold | 50 | 28% / 45% / 97% | 17 | 14 | 70% | 75% |
| Silver | 49 | 50% / 50% / 62% | 29 | 23 | 63% | 69% |

Medians, on shocks with 63 days after them. "Ordinary" is the wait for a gain of the same size, relative to expected volatility, starting from any day.

- **Oil recovers more slowly than usual, not faster.** WTI returned -0.8% in the month after a shock, against -0.3% in an average month. Dated futures agree there is nothing: +0.3% against +0.2%.
- **The S&P 500 is the only one that looks like a rebound:** +1.1% in the next month against +0.7% on average. It is within luck, and falls that volatility did not react to were followed by the same +1.2%. So the volatility jump adds nothing.
- **The inverse link is a same-day link.** The correlation of the volatility index with the price is -0.66 to -0.72 in shares and about -0.43 in oil on the same day, and between -0.04 and +0.05 with the next day's price. In gold and silver it is close to zero even on the same day.
- **The volatility fall itself cannot be traded here.** Kalshi lists no volatility perp.

### Does high volatility today mean higher returns later?

![Next month's return by volatility level](charts/study_vol_shock_levels.png)

Not reliably. In the S&P 500 the highest fifth of days was followed by +1.3% in a month against +0.7% in the lowest, but with swings almost twice as large.
In WTI the highest fifth was followed by the worst average, -2.5%. No level, change or premium reading passed in any group.

Four hints had a chance under 5% on their own, where two or three are expected from luck: shares over the next 5 days after high (2%) or rising (1%) volatility,
oil over 63 days after a low premium (3%), and metals the day after volatility calms (5%, down). Silver alone rose after high volatility; as a single market it does not count.

### What passed: shares slip the day after volatility calms

"Calmed" is the first close at which volatility has given back a third of its rise. It is usually an up day of about 1%.

| Next day, average | S&P 500 | Nasdaq-100 | Russell 2000 |
|---|---|---|---|
| All | -0.13% (-0.31 to 0.05) | -0.30% (-0.56 to -0.04) | -0.40% (-0.67 to -0.13) |
| Before 2008 | -0.02% | +0.01% | +0.04% |
| 2010 to 2019 | -0.32% | -0.42% | -0.39% |
| 2020 to 2023 | -0.10% | -0.57% | -0.62% |
| Other days up as much | -0.02% | +0.08% | -0.06% |

The chance of this among all 51 is 0.05%, and both halves agree. The rows by period and the comparison with other up days were added after the result. Reasons for caution:

- **Rare and small.** Five or six days a year in each index, mostly the same days: about 1.5% a year before costs at one times the account.
- **Absent before 2008.**
- **2024 to 2026 cannot settle it.** Those years hold about 16 such days per index, and one day's swing is 1.4%, so the 95% range would be about 0.7% either way, wider than the effect.
- It contradicts the original idea. Waiting for volatility to turn before buying was the worse entry for the next day, and no better after a month.

**Limits.** Funds stand in for perps. Bitcoin is missing because its volatility index is on a site this environment cannot reach. Silver uses two sources joined in February 2022.
Wide ranges in oil and metals mean a rebound of 2 to 3% in a month could be there and be missed.

A separate recount with other code gives nearly the same shocks and averages, for example +1.27% against +1.12% a month after S&P 500 shocks (bill interest not taken off) and -0.14% against -0.13% the day after calming.

To rerun: `python -m perps.study_vol_shock download`, then `run`, `lead`, `charts`.

## Selling volatility on ETFs (Alfredo's idea, a measurement)

**Volatility sellers were paid on average in every market, but waiting for a spike did not pay them more.** The pay is for carrying rare, very large losses.
This uses volatility indexes in place of option prices, so it gives no verdict on straddles or iron condors. The [design](rules/study-vol-selling.md) was fixed first. Data to the end of 2023.
It cannot be traded on Kalshi, which lists no options.

| Market | Index expected | Volatility that followed | Expected was higher | Approximate straddle, kept per month (range) | Losing months | Worst month |
|---|---|---|---|---|---|---|
| S&P 500 | 19.7 | 16.0 | 84% | +0.58% (0.35 to 0.80) | 36% | -29% |
| Nasdaq-100 | 25.6 | 21.3 | 82% | +0.39% (0.04 to 0.74) | 43% | -23% |
| Russell 2000 | 24.6 | 21.1 | 82% | +0.48% (0.08 to 0.87) | 38% | -36% |
| WTI | 38.8 | 33.3 | 78% | -0.12% (-0.90 to 0.65) | 45% | -49% |
| Brent | 37.4 | 30.3 | 82% | +0.37% (-0.45 to 1.18) | 40% | -45% |
| Gold | 18.7 | 15.7 | 82% | +0.24% (-0.05 to 0.52) | 39% | -15% |
| Silver | 30.6 | 26.0 | 82% | +0.12% (-0.44 to 0.69) | 43% | -48% |

Straddle results are in percent of the ETF's price, with 10% taken off the premium because the index overstates what a straddle collects. That 10% is a guess and matters: without it every market
shows a gain of 0.7% to 1.2% a month.

- **After a spike:** sellers after shocks did about as well as on any day in shares and oil. In metals the average was higher, but within luck (41% among eight comparisons).
- **One of eight comparisons passed:** in gold and silver, selling paid more when the volatility index was above its past-year median (0.2% chance, both halves agree). Gold kept +0.69% a month above it and -0.06% below. In shares and oil the level made no difference.

**What real sellers earned, above Treasury bills**

| To 2023 | A year | Sharpe | Worst fall | Worst day | S&P 500 over the same years |
|---|---|---|---|---|---|
| S&P 500 put selling index, from 1996, before trading costs | 5.9% | 0.51 | -38% | -10% | 7.2%, Sharpe 0.45, worst fall -60% |
| Short VIX futures index, from 2005 | 17.7% | 0.59 | -92% | -42% | 8.4%, 0.51, -56% |
| Short VIX fund SVXY, from 2011 | 12.0% | 0.58 | -95% | -83% | 13.3%, 0.82, -34% |

- Put selling earned a similar return per unit of risk to holding shares, and its daily moves are 0.87 correlated with them. Much of it is share risk under another name.
- Cboe's own iron condor index had a worst fall of [19%, against 47% for its iron butterfly and 51% for the S&P 500](https://www.cboe.com/insights/posts/benchmark-indices-series-volatility-management-with-cboes-bfly-and-cndr-indices/), measured month to month. Capping the loss works, but costs part of the premium.

SVXY, the split by level and the removal of one false price (PUT, 2020-03-13, up 35% and back in a day) were added after the first run. None changes the eight comparisons.

**Next step, not started:** real quotes. Databento has SPY, QQQ, IWM, GLD, SLV and USO options from April 2013. One minute of quotes each Friday costs an estimated $24 for all years, $16 of it before 2024.

To rerun: `python -m perps.study_vol_shock download`, `python -m perps.study_vol_selling download`, then `run`.

## Selling straddles and iron condors at real quotes (Alfredo's request, outside Kalshi)

**8 readings, 0 passed.** Every group of straddles or condors either lost money after costs or made too little to tell from luck. Bid and ask spreads took most of what sellers were paid.

Options on SPY, QQQ, IWM, GLD, SLV and USO, about 30 days long, sold every week from April 2013 to December 2023 at the bid, closed at expiry at the ask. The
[rule](rules/strategy-vol-selling.md) was frozen before the quotes were bought. 2024 to 2026 was not bought.

![Selling volatility](charts/strategy_vol_selling.png)

| 2013 to 2023 | Net | Sharpe (95% range) | Before spread and fees | Worst fall | Sales won | Beyond the ETF's own moves, a year (range) | Chance if no edge |
|---|---|---|---|---|---|---|---|
| Straddles, shares | +4.1% | 0.09 (-0.46 to 0.75) | +17.8% | -25% | 57% | -1.3% (-5.7 to 3.2) | 83% |
| Straddles, metals | -13.5% | -0.09 (-0.66 to 0.55) | +18.3% | -35% | 57% | -0.8% (-7.0 to 4.9) | 96% |
| Straddles, oil | -64.5% | -0.43 (-0.94 to 0.21) | -28.7% | -78% | 53% | -6.9% (-17.6 to 3.2) | 100% |
| Straddles, metals, high volatility only | +11.4% | 0.17 (-0.39 to 0.81) | +28.5% | -24% | 63% | +1.3% (-3.3 to 5.3) | 72% |
| Iron condors, shares | -4.6% | -0.03 (-0.57 to 0.63) | +17.8% | -25% | 69% | -1.8% (-5.9 to 2.3) | 93% |
| Iron condors, metals | -48.2% | -0.64 (-1.16 to -0.05) | +10.7% | -53% | 68% | -5.7% (-11.0 to -0.4) | 100% |
| Iron condors, oil | -91.7% | -1.15 (-1.59 to -0.65) | -47.0% | -94% | 63% | -20.0% (-30.8 to -10.1) | 100% |
| Iron condors, metals, high volatility only | -9.9% | -0.12 (-0.64 to 0.52) | +26.5% | -24% | 73% | -0.7% (-4.7 to 2.8) | 97% |

Results are above Treasury bills. Straddles are sized at 1x the account and condors at 2x. The [full statistics](strategy_vol_selling-statistics.md) are on their own page.

- **Why the index study looked better.** Real SPY straddles collected 84% of what VIX implies, where that study guessed 90%. The years differ too: the same estimate gives +0.34% a month for these years, against +0.58% since 1993. Real quotes gave +0.15% before costs and +0.09% after.
- **Winning often is not winning.** Condors won 63% to 73% of the time and all four condor readings lost.
- **Capping the loss cost more than it saved.** Four legs mean four spreads. In shares, condors had the same worst fall as straddles at these sizes and ended lower.
- **Costs decide it in metals and oil.** A GLD straddle paid about 0.12% of the price in costs, SLV 0.37% and USO 0.54%, against 0.15%, 0.19% and -0.11% earned before costs.
- **The high-volatility rule for metals did not hold up.** Its straddles were the best reading, but far from the mark, on the very years that suggested it. GLD alone averaged +0.43% a sale and SLV +0.09%; picking GLD now would be choosing after the fact.
- **Losses come together.** Shares lost 8.3% of the account in the week to February 28, 2020. Metals lost 9.4% in the week to July 24, 2020, in a rally.

**Limits**

- A trader who gets filled between bid and ask would do better. Even with no costs at all, the best reading made 28.5% in almost eleven years, with a 24% fall on the way.
- Valued once a week, with no margin calls or early assignment. 2008 is not included.
- **Corrected 2026-12-29, after the first report.** On 13 expiry days in shares, and a few in oil, no strike was quoted on both sides and the program used a downloaded ETF price that is adjusted for later dividends or splits. It now carries the last quoted price along. Straddles on shares went from +6.7% to +4.1%. No other reading moved by more than 0.3 points and no verdict changed.
- 47 leg quotes were missing or out of line and were replaced as the rule says. 83 of 6,732 planned sales were skipped, 40 of them because no expiry fitted.
- One change was made after the freeze and before any result: a faster way to arrange the quotes, with the same tests passing.

A separate program, written without the test's code, chose the same strikes and credits on 99.5% to 100% of the straddles it could match in SPY, IWM, SLV and USO, with average results within 0.03 percentage points.

To rerun: `python -m perps.study_vol_shock download`; copy the quotes from the project folder to `data/perps/clean/options`; `python -m perps.strategy_vol_selling build`.

## Selling volatility with a daily hedge, and selling the dearest contracts (Alfredo's request, outside Kalshi)

**6 readings, 0 passed; 14 tries on these quotes, 0 passed.** Hedging every day did what professionals say it does: it cut the swings by more than half and left a steady gain at mid prices. Paying the full spread and fees took most or all of that gain.

Same quotes and years as above, April 2013 to December 2023. The [rule](rules/strategy-vol-hedged.md) was frozen before any of these results was seen. Implied volatility was worked out from the quotes for every contract; SPY's near the money moves with VIX (correlation 0.98).

![Hedged volatility selling](charts/strategy_vol_hedged.png)

| 2013 to 2023, hedged daily | Before costs | Half the costs | After all costs | Sharpe before | Sharpe after (95% range) | Worst fall after |
|---|---|---|---|---|---|---|
| Straddles, SPY, QQQ, IWM | +22.5% | +13.6% | +5.4% | 0.56 | 0.16 (-0.40 to 0.85) | -10% |
| Same, with crash protection | +12.9% | +3.1% | -6.0% | 0.48 | -0.22 (-0.79 to 0.39) | -9% |
| Highest implied volatility | +37.8% | +17.1% | -0.5% | 0.85 | 0.01 (-0.50 to 0.89) | -16% |
| Dearest against recent moves | +22.3% | +14.9% | +8.0% | 0.63 | 0.25 (-0.32 to 1.26) | -12% |
| Dearest against own normal | +23.8% | +10.3% | -1.7% | 0.62 | -0.03 (-0.53 to 0.77) | -13% |
| Dearest against recent moves, with crash protection | +4.9% | -5.1% | -14.2% | 0.41 | -1.17 (-1.56 to -0.71) | -14% |
| *Comparison: straddles, no hedge* | +17.8% | +10.8% | +4.1% | 0.24 | 0.09 (-0.46 to 0.75) | -25% |
| *Comparison: all contracts, equally* | +27.2% | +14.1% | +2.3% | 0.97 | 0.10 (-0.44 to 0.90) | -10% |

Results are above Treasury bills. The [full statistics](strategy_vol_hedged-statistics.md) are on their own page.

- **The first test was missing the hedge.** With it, straddles swing 3.6% a year instead of 7.8%, the worst fall is 10% instead of 25%, and the worst single sale loses 10% of the ETF price instead of 35%.
- **There is a premium.** Selling all contracts equally earned a Sharpe of 0.97 before costs (0.25 to 2.01).
- **Costs are the whole difference.** A hedged straddle collected 4.0% of the ETF price and kept 0.16% before costs. Costs took 0.12%: 0.080% spread, 0.016% option fees, 0.021% hedge trades.
- **High implied volatility pays more, then costs more.** Sorted each week, the fifth with the highest implied volatility earned 0.18% a contract before costs against 0.06% for the lowest (difference 0.06 to 0.17). After costs it earned -0.02% against 0.03%, a difference that could be luck.
- **Dear for its own history did not pay more.** Neither comparison with recent moves nor with the contract's own normal separates good sales from bad ones reliably, before or after costs.
- **Crash protection cost more than it saved** at these prices.
- **March 2020 is still the worst week** of most readings: a daily hedge does not stop a jump overnight.

**Limits**

- A market maker is paid part of the spread this test pays. "Before all costs" is not a result a retail account can expect; it needs every trade filled at the middle price.
- Implied volatility between weekly quotes is held at its last value for the hedge. Falls inside a week, margin calls and early assignment are not seen.
- These years were already used for 8 readings. 2024 to 2026 was not bought and no reading earned it.
- Two mistakes were fixed after the freeze, having seen first results: hedge dollars used the dividend-adjusted share price (too small by up to 20% in early years), and the spot price on 13 expiry days, described above. Both fixes lowered most results. No verdict changed.

A separate program with its own volatility solver and hedge chose the same strikes on every matched sale. Average results before costs: SPY straddles 0.157% against 0.148%, IWM straddles 0.252% against 0.246%, SLV puts 0.193% against 0.180%, with correlations of 0.99 or more.

To rerun, after the steps above: `python -m perps.strategy_vol_hedged implied`, then `python -m perps.strategy_vol_hedged build`.

## Selling puts, and collars, against holding the ETFs (Alfredo's request, outside Kalshi)

**4 readings, 0 passed; 18 tries on these quotes, 0 passed.** All four made money, because shares rose. None did better than holding the same ETFs at the same risk, not even before costs.

SPY, QQQ and IWM in equal parts, April 2013 to December 2023, on the quotes already owned. The [rule](rules/strategy-puts-collars.md) was frozen before any of these results was seen.

![Puts and collars](charts/strategy_puts_collars.png)

| 2013 to 2023 | Before costs | Half the costs | After all costs | ETFs at the same risk | Sharpe, against 0.75 for the ETFs | Worst fall, against the ETFs at the same risk | Gap a year (95% range) |
|---|---|---|---|---|---|---|---|
| Selling puts, every week | +101% | +95% | +89% | +115% | 0.63 | -25%, -20% | -1.2% (-3.7 to 1.2) |
| Selling puts, only after spikes | +49% | +47% | +44% | +86% | 0.46 | -25%, -16% | -2.4% (-6.1 to 1.3) |
| Collars, every week | +97% | +90% | +83% | +115% | 0.60 | -22%, -20% | -1.5% (-3.1 to 0.1) |
| Collars, only after spikes | +163% | +158% | +153% | +182% | 0.68 | -30%, -27% | -1.0% (-3.9 to 1.9) |

"At the same risk" is the size of ETF holding with the same weekly volatility, from 0.45 to 0.79 of the account, worked out afterwards. Results are above Treasury bills, dividends included. The ETFs in full made +258% with a 33% fall. The [full statistics](strategy_puts_collars-statistics.md) are on their own page.

- **Costs were not the problem this time.** Before costs, puts every week trailed the same-risk holding by 0.6% a year and collars by 0.8%, within luck. Costs added about 0.6% a year to each.
- **Selling puts is a smaller share holding with a worse crash.** It moved 0.52 for each 1 of the ETFs, and lost 25% from mid February to March 20, 2020, against 20% for the same-risk holding. It won 77% of the time.
- **Collars protect against a fast crash, not a slow one.** Weekly collars lost 15% in that crash against 20%, but 19% in 2022 against 15%, as the calls sold gave up the rebounds and new puts started lower each time.
- **Waiting for a spike did not help reliably.** A put sold after a spike made 0.73% of the ETF price on average (0.23 to 1.19), against 0.54% (0.26 to 0.80) in other weeks. The ranges overlap almost entirely.

**Limits**

- One period, mostly rising. A long flat market would suit put sellers better, and is not in these years.
- About 58 packages after spikes for each ETF, often on the same days.
- Valued once a week. Early assignment, taxes and margin are ignored.
- Selling the call and the put without the hedge or the ETF was covered by the first test.

A separate program with its own strikes, spike dates and account matched all 3,330 packages: averages within 0.006 percentage points, and before-cost results of +102%, +49%, +98% and +165%, against +101%, +49%, +97% and +163%.

To rerun, after the steps above: `python -m perps.strategy_puts_collars`.

## Selling put spreads, 1 to 8 weeks to expiry, by volatility (Alfredo's request, outside Kalshi)

**7 readings, 0 passed; 25 tries on these quotes, 0 passed.** Even with every limit order filled at the middle price, no expiry beat holding the same ETFs at the same risk. Grouped by volatility, the spreads sold in the stormiest weeks did best, and more than half of their extra came from the ETFs rebounding.

SPY, QQQ and IWM, April 2013 to December 2023, on the quotes already owned: sell the 0.25-delta put, buy the 0.10-delta put, hold to expiry, sell assigned shares at the next open. At most 25% of the account at risk at once. The [rule](rules/strategy-put-spreads.md) was frozen before any of these results was seen.

![Put spreads](charts/strategy_put_spreads.png)

| Expiry | Limit order at the middle | Crossing the spread | ETFs at the same risk | Sharpe, limit order | Worst fall, limit order | Same-risk ETFs' worst fall | Gap a year (95% range) |
|---|---|---|---|---|---|---|---|
| 1 week | -24% | -63% | +1,552% | 0.32 | -96% | -80% | -26% (-60 to 7) |
| 2 weeks | +162% | +98% | +681% | 0.45 | -71% | -54% | -10% (-24 to 4) |
| 3 weeks | +245% | +186% | +449% | 0.58 | -46% | -44% | -4% (-14 to 6) |
| 4 weeks | +180% | +143% | +356% | 0.55 | -43% | -39% | -4% (-13 to 4) |
| 5 weeks | +148% | +121% | +289% | 0.54 | -37% | -35% | -4% (-11 to 3) |
| 6 weeks | +121% | +101% | +243% | 0.51 | -30% | -32% | -4% (-11 to 2) |
| 8 weeks, monthly | +100% | +92% | +261% | 0.45 | -36% | -33% | -5% (-13 to 2) |

The ETFs' own Sharpe was 0.75. "At the same risk" is the holding with the same weekly volatility, from 0.96 to 3.3 times the account; one week needs that much because it stakes 25% of the account afresh every week. The [full statistics](strategy_put_spreads-statistics.md) are on their own page.

- **The loss is limited on each spread, not on the strategy.** 25% of the account is at risk at once, in three ETFs that fall together, and new spreads are sold every week, so full losses come in runs. One full loss takes back seven or eight wins.
- **Corrected 2026-12-30: 84 of the 10,229 spreads lost more than their cap, up to 2.6 times it.** This page first said that every spread's loss was limited. When an ETF closed between the strikes, the bought put lapsed, the sold put was assigned, and the rule sold the shares at the next open, so the account carried an unprotected weekend (March 13, 2020 for one). Settled at the expiry-day close instead, which keeps the cap, one week makes +126% with a worst fall of 74% and a worst week of 25% (in the table: -24%, 96%; worst week 43%). Two weeks makes +260%, and three to eight weeks +124% to +224% with worst falls of 30% to 45%. Sharpe ratios are 0.43 to 0.56, still under the ETFs' 0.75, so **the verdict stays 0 of 7**. A real seller should close such spreads before the close on expiry day.
- **Winning 86% to 88% of the time is about the break-even rate.** The credit was 11% to 13% of the width, so a seller has to win about 88% of the time if every loss is a full one. Many are partial, which leaves the small gain.
- **The fill matters most for short expiries.** Crossing cost 2% to 4% of the credit at one week and 1% to 2% at eight. It does not decide the verdict: every gap is below zero at the middle price too.

### By volatility at the time of the trade

![By volatility](charts/strategy_put_spreads_volatility.png)

Average result of a spread as a share of the most it could lose, limit order filled at the middle. Each ETF is sorted on its own index; the VIX ranges are for SPY.

| Expiry | Calmest fifth, VIX 9 to 13 | 13 to 15 | 15 to 17 | 17 to 22 | Stormiest fifth, VIX above 22 (95% range) |
|---|---|---|---|---|---|
| 1 week | +0.6% | -0.7% | +3.1% | -0.1% | +4.4% (-1.8 to 10.0) |
| 2 weeks | +3.0% | +0.6% | +2.0% | +0.1% | +6.2% (0.0 to 11.5) |
| 3 weeks | +2.7% | +0.6% | +4.7% | +1.0% | +8.4% (3.3 to 13.1) |
| 4 weeks | -0.1% | +4.3% | +4.4% | +0.1% | +10.0% (5.3 to 14.0) |
| 5 weeks | +1.2% | +4.8% | +4.7% | -0.8% | +10.7% (6.4 to 14.2) |
| 6 weeks | +0.9% | +4.1% | +4.5% | +1.0% | +11.9% (8.1 to 14.9) |
| 8 weeks | +3.8% | +5.3% | +2.2% | +3.2% | +8.3% (1.9 to 14.1) |

- **Only the stormiest fifth stands out.** It beat the other weeks by 6.6 points on average over all expiries (1.9 to 11.3). There is no steady climb from calm to stormy: the fourth fifth is among the worst.
- **Most of that is the ETF going up.** Shares with the same exposure at the start of each trade made 5% to 9% in the stormiest weeks at 2 to 8 weeks. Beyond that the spreads kept 2.8 points more than in other weeks over all expiries (0.3 to 5.2). This comparison was added after the first results.
- **It rests on few episodes.** 2020 and 2022 hold 73% of the stormiest trades, 2020 paying 11% and 2022 3%. 2008 is not in the data. The cut points were set with the whole period in view, and 35 cells were looked at.
- So this is a **lead, not a result**. It needs a fixed rule and years not yet used.

**Limits**

- The quotes cannot show whether a limit order at the middle would fill. Orders tend to fill when the price is moving against them, so the middle-price result is a best case.
- Early assignment before expiry, margin, taxes and moves after the close on expiry day are ignored. Valued once a week.
- One change was made after the first results: the same-exposure comparison above was added. No rule or verdict changed.

A separate program with its own volatility solver and settlement matched the strikes of all 10,229 spreads and every average result to 0.001 points.

To rerun, after the steps above: `python -m perps.strategy_put_spreads`.

### Check on 2024 to 2026: put spreads sold only when volatility is high

**Dropped.** The spreads made money on the new years, but less than shares with the same exposure. The [rule](rules/check-put-spreads-high-vol.md) was frozen before the quotes were bought ($0.87, approved by Alfredo).

One rule: sell 4, 5 and 6 week spreads on SPY, QQQ or IWM only when VIX was at or above 22.33 the day before (VXN 27.04, RVX 27.55), limit order filled at the middle. 185 spreads in 31 different weeks, August 2024 to December 2026.

![High-volatility check](charts/check_put_spreads.png)

| Average per spread, share of the most it could lose | 2013 to 2023, stormiest fifth, 4 to 6 weeks | 2024 to 2026 (95% range) |
|---|---|---|
| Limit order at the middle | 10.0% to 11.9% | +9.5% (-0.7 to 14.6) |
| Crossing the spread | 9.6% to 11.5% | +9.2% |
| Shares with the same exposure | 6.7% to 8.0% | +11.3% |
| Beyond those shares | 3.2 to 4.0 points | -1.8 points (-5.0 to 3.3) |

The account made 10.3% in 2.4 years with at most 25% at risk, a Sharpe of 0.58 and a worst fall of 8.7%. Shares with the same exposure made 11.9% with a worst fall of 4.1%. The [full statistics](check_put_spreads-statistics.md) are on their own page.

- **High volatility was again a good time to be long shares**, and the spread was a way to be long. It won 91% of the time and capped the gain as well as the loss, so it missed part of the rebounds.
- **The fill did not matter.** Crossing took 0.3 points of 9.5.
- **The sample is small.** 31 weeks in 9 quarters, and the range still includes a small edge. The rule said in advance that zero or below ends the idea.
- Between sale and expiry the account is valued with a model, so falls on the way are estimates. Results at expiry are not.

A separate program matched all 185 spreads. To rerun: copy the quotes from the project folder to `data/perps/clean/options_check`, then `python -m perps.check_put_spreads build`.

## Options by volatility regime: put spreads, bought puts, bought calls (Alfredo's idea, outside Kalshi)

**7 readings, 0 passed; 92 tries on these quotes, 0 passed.** Bought puts did protect in the crash of 2020, but they were bought when they were dearest and lost far more in the rally that followed. Nothing earned a reliable return beyond the ETFs' own moves, even with every limit order filled at the middle.

SPY, QQQ and IWM, April 2013 to December 2023, on the quotes already owned. The [rule](rules/strategy-vol-regimes.md) was frozen before any of these results was seen. One option for every ETF share the account could buy, a quarter of them each week with 4 weeks to expiry, settled at the expiry-day close.

### The regimes

![Regimes](charts/strategy_vol_regimes_regimes.png)

A two-state Markov switching model of each ETF's own index, using past days only. High (1) when the chance of the high state is above 50%. It is high on 38% to 44% of days, almost all of 2020 to 2022 and almost never from 2013 to 2017.

### Results, 4 weeks, 0.30 delta options, 0.25/0.10 put spreads

| | Before costs | Limit order | Crossing | Sharpe | Worst fall | ETFs at the same risk: return / worst fall | Crash, Feb to Mar 2020 | Rally, Mar 2020 to 2021 | Fall of 2022 | Beyond the ETFs' moves, a year (95% range) |
|---|---|---|---|---|---|---|---|---|---|---|
| 1. Put spread, always | +26% | +25% | +22% | 0.60 | -8% | +32% / -7% | -6% | +18% | -8% | -0.2% (-1.2 to 0.9) |
| 2. Calls in low, puts in high | -20% | -21% | -22% | -0.34 | -33% | +59% / -12% | +12% | -30% | +7% | +0.1% (-3.1 to 3.4) |
| 3. Put spread plus those options | +0% | -2% | -5% | -0.01 | -24% | +43% / -9% | +3% | -16% | -1% | -0.3% (-3.0 to 2.5) |
| 4. As 3, closed when the regime changes | +1% | -1% | -5% | 0.01 | -22% | +42% / -9% | +3% | -16% | -1% | -0.1% (-2.7 to 2.6) |
| 5. Calls in low, put spread sold in high | +30% | +28% | +26% | 0.61 | -8% | +37% / -8% | -5% | +18% | -8% | -0.1% (-1.4 to 1.4) |
| 6. Put spread and calls in low, put spread bought in high | +7% | +5% | +2% | 0.12 | -20% | +49% / -10% | +4% | -19% | +11% | +1.1% (-2.1 to 4.1) |
| 7. ETFs held, plus puts in high | +167% | +167% | +165% | 0.71 | -24% | +182% / -27% | -23% | +60% | -22% | -0.1% (-2.5 to 2.2) |

Holding the ETFs made +258%, Sharpe 0.75, worst fall 33%. Holding them only in the low regime made +104%, Sharpe 0.74, worst fall 15%.

![Bought options and mixes](charts/strategy_vol_regimes_options.png)

![Put spread combinations](charts/strategy_vol_regimes_put_spreads.png)

- **Puts in high volatility were the costly leg.** They gained in March 2020 and gave it back within months. A 0.30-delta put bought in the high regime lost 0.61% of the ETF's price on average over 4 weeks (range 0.17 to 1.04), against 0.30% in the low regime. The high regime came with rebounds: the ETFs rose 1.5% over the next 4 weeks, against 0.7% from the low regime.
- **Calls in low volatility made a little:** 0.17% of the ETF's price on average, a range that includes zero, and slightly less than shares with the same exposure.
- **The full idea (3) flattened the account.** It made 3% in the 2020 crash, where the put spread alone lost 6%, but lost 16% in the rally.
- **Turning the high regime round (5) was the best options-only mix**, buying calls when options are cheap and selling put spreads when they are dear. It made +28%, still less than the ETFs at the same risk.
- **Holding the ETFs with puts in the high regime (7) comes closest to limiting falls while keeping rallies.** Its worst fall was 24% against 33%, and it made +167%. Simply holding 79% as much of the ETFs made +182% with a worst fall of 27%.
- **No combination changes this.** Over all 66, the return beyond the ETFs' moves ran from -0.8% to +1.4% a year, with every range including zero ([all 66](tables/strategy_vol_regimes_grid.csv)).
- **Costs did not decide it.** Crossing the spread instead of paying nothing took 2 to 6 points in all.

![Tearsheet](charts/strategy_vol_regimes.png)

The [full statistics](strategy_vol_regimes-statistics.md) are on their own page; [each option by regime](tables/strategy_vol_regimes_pieces.csv) and [each ETF](tables/strategy_vol_regimes_markets.csv) are in tables.

**Limits**

- High volatility from 2020 to 2022 is close to one long episode, and it contained a strong rebound. 2008, a long fall with high volatility, would have suited bought puts and is not in the quotes.
- The quotes cannot show whether a limit order at the middle would fill. Early assignment, margin and taxes are ignored. Valued once a week.

A separate program with its own regime fit and volatility solver matched every regime day, all trades of the first three mixes and of 5 and 6, and their returns to 0.1 points. Mixes 4 and 7 were not recounted.

To rerun, after the steps above: `python -m perps.strategy_vol_regimes legs`, then `build`, then `charts`.

## Options by rising and falling volatility (Alfredo's idea, outside Kalshi)

**7 readings, 0 passed; 169 tries on these quotes, 0 passed.** Reading the regime from recent changes instead of the level did better in all six mixes that could be compared, mostly because it stopped buying puts in the rally after March 2020. It still earned nothing reliable beyond the ETFs' own moves.

Same ETFs, years, quotes, sizing and costs as the test above. The [rule](rules/strategy-vol-direction.md) was frozen before any of these results was seen.

### The regimes

![Same prices, two regimes](charts/strategy_vol_direction_example.png)

A two-state Markov switching model of each index's log change over the past 10 trading days: falling (0) or rising (1), past days only, rising when its chance is above 50%. Volatility that is high but coming down now counts as falling: all three indexes switched on March 26, 2020, while the level stayed high into 2021. Rising covers 21% to 34% of days and changes about every two to three weeks.

![Regimes](charts/strategy_vol_direction_regimes.png)

### Results, 4 weeks, 0.30 delta options, 0.25/0.10 put spreads

| | Limit order, regimes on levels | Before costs | Limit order | Crossing | Sharpe | Worst fall | ETFs at the same risk: return / worst fall | Crash, Feb to Mar 2020 | Rally, Mar 2020 to 2021 | Fall of 2022 | Beyond the ETFs' moves, a year (95% range) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1. Calls when falling, puts when rising | -21% | -2% | -3% | -4% | -0.02 | -12% | +48% / -10% | +10% | -4% | -4% | -0.1% (-3.2 to 2.8) |
| 2. Put spread always, plus those options | -2% | +24% | +21% | +17% | 0.37 | -14% | +49% / -10% | +2% | +14% | -11% | -0.4% (-2.8 to 1.9) |
| 3. As 2, closed when the regime changes | -1% | +11% | +8% | +3% | 0.18 | -10% | +44% / -10% | +1% | +10% | -8% | -0.9% (-3.4 to 1.6) |
| 4. Calls when falling, put spread sold when rising | +28% | +34% | +33% | +31% | 0.62 | -6% | +41% / -9% | -5% | +13% | -3% | -0.0% (-1.4 to 1.4) |
| 5. Put spread and calls when falling, put spread bought when rising | +5% | +30% | +27% | +24% | 0.47 | -13% | +48% / -10% | +4% | +14% | -9% | +0.4% (-2.2 to 2.9) |
| 6. ETFs held, plus puts when rising | +167% | +195% | +195% | +193% | 0.72 | -30% | +209% / -29% | -24% | +99% | -29% | -0.2% (-2.1 to 1.5) |
| 7. Put spread and calls when falling, puts when rising | new | +14% | +12% | +10% | 0.22 | -14% | +54% / -11% | +8% | +7% | -10% | -0.1% (-3.3 to 3.0) |

Holding the ETFs made +258%, Sharpe 0.75, worst fall 33%. Holding them only when volatility was falling made +77%, Sharpe 0.47, worst fall 23%.

![Against regimes on levels](charts/strategy_vol_direction_against_levels.png)

![Options and mixes](charts/strategy_vol_direction_options.png)

- **The gain over the level regimes comes from 2020 and 2021.** Up to February 2020 the level regimes were ahead in five of the six mixes. One rally decides the comparison.
- **Puts bought when volatility is rising still lose.** Each lost 0.57% of the ETF's price on average over 4 weeks (range 0.23 to 0.87), nearly the same as in the high level regime (0.61%). The total loss is smaller because fewer were bought: 482 against 695.
- **Rising volatility did not warn of lower prices.** The ETFs rose 1.3% over the next 4 weeks after rising volatility and 0.9% after falling.
- **Calls bought when volatility is falling made money**, 0.22% of the ETF's price (range 0.03 to 0.40), but no more than shares with the same exposure (0.05 points less, range -0.16 to 0.09).
- **Calls when falling and put spreads sold when rising (4) is the best options-only mix.** It made +33% with a worst fall of 6%. The ETFs at the same weekly risk made +41% with a worst fall of 9%, so its falls are shallower and its return lower.
- **No combination changes the verdict.** Over all 77, the return beyond the ETFs' moves ran from -2.3% to +0.6% a year, every range including zero ([all 77](tables/strategy_vol_direction_grid.csv)).

![Tearsheet](charts/strategy_vol_direction.png)

The [full statistics](strategy_vol_direction-statistics.md), [each option by regime](tables/strategy_vol_direction_pieces.csv) and [each ETF](tables/strategy_vol_direction_markets.csv) are separate. The limits of the test above apply here too, and this idea was prompted by its results on the same years.

A separate program with its own regime fit and volatility solver agreed on every regime day but one, matched all trades of mixes 1, 2, 4, 5 and 7, and came within 0.3 points of their returns. Mixes 3 and 6 were not recounted. One test of the regime code failed when the rule was committed, because the test looked too soon after a turn; the test was corrected and no trading code changed.

To rerun, after `python -m perps.strategy_vol_regimes legs` and `build`: `python -m perps.strategy_vol_direction build`, then `charts`.

## Calls and put spreads by regime: sizing, and a check on 2024 to 2026 (Alfredo's request, outside Kalshi)

**Dropped, both versions.** On years not used before, the best options-only mix of the test above made 3% in three years, against 11% for the ETFs at the same risk. Sizing it at 120% when volatility falls and 80% when it rises did not improve the return for the risk taken in either period.

The mix buys 0.30-delta calls when volatility is falling and sells 0.25/0.10 put spreads when it is rising, 4 weeks to expiry, on SPY, QQQ and IWM. The [rule](rules/check-vol-direction.md) was frozen before the sizing was run and before the missing quotes were bought ($4.74, approved by Alfredo). Returns are above Treasury bills for the ETFs, and without interest on cash for the options.

| | 2013 to 2023, plain | 2013 to 2023, sized | 2024 to 2026, plain | 2024 to 2026, sized |
|---|---|---|---|---|
| Before costs | +34.1% | +37.5% | +3.4% | +3.5% |
| Limit order at the middle | +32.8% | +36.1% | +3.2% | +3.4% |
| Crossing the spread | +30.7% | +33.9% | +3.0% | +3.1% |
| Sharpe | 0.62 | 0.60 | 0.25 | 0.23 |
| Worst fall | -5.7% | -7.0% | -5.5% | -6.0% |
| ETFs at the same risk: return / worst fall | +41% / -9.0% | +47% / -10.0% | +11.3% / -6.2% | +12.8% / -7.0% |
| Beyond the ETFs' moves, a year (95% range) | 0.0% (-1.4 to 1.4) | 0.0% (-1.7 to 1.8) | -1.9% (-4.8 to 1.4) | -2.0% (-5.6 to 2.1) |
| Verdict | not judged | not judged | **dropped** | **dropped** |

Holding the ETFs made +42% from 2024 to 2026, Sharpe 0.77, worst fall 21%.

![2024 to 2026](charts/check_vol_direction.png)

![2013 to 2023, sizing](charts/check_vol_direction_sizing.png)

- **Sizing by regime mostly added size.** Volatility is falling on two thirds to four fifths of days, so the account was bigger most weeks. Returns, swings and worst falls all rose, and the Sharpe fell in both periods. Holding the ETFs at 120% and 80% by the same regime did worse than holding them plainly too (Sharpe 0.70 against 0.75, then 0.73 against 0.77).
- **The signal points the wrong way for sizing.** In both periods the ETFs rose more in the 4 weeks after rising volatility (1.3% and 1.4%) than after falling (0.9% and 1.1%), so the rule cut size before the better weeks.
- **The calls cost too much.** From 2024 each call made 0.08% of the ETF's price, and shares with the same exposure made 0.26 points more. 27% of calls paid off.
- **One rally made the new profit.** The account was down 2% in late March 2026 and gained about 9 points in the rally that spring.

By ETF from 2024, plain: QQQ +11%, SPY +5%, IWM -6%. By year: +2.1%, -1.7%, +2.9%. Full statistics: [2024 to 2026](check_vol_direction-statistics.md) and [sizing](check_vol_direction_sizing-statistics.md).

**Limits:** three years are short, and the range still includes a small edge; the rule said in advance that zero or below ends the idea. Fills at the middle are a best case.

A separate program with its own regime fit and volatility solver matched all 456 trades of 2024 to 2026 and both returns to 0.1 points.

To rerun: copy the quotes from the project folder to `data/perps/clean/options_recent`, then `python -m perps.check_vol_direction build`, and `sizing` for 2013 to 2023.

## Trading the VIX futures curve (Claude's suggestion, outside Kalshi)

**Dropped, all four versions.** One version passed every test on 2011 to 2023: short VIX futures when the curve slopes up, long when it is inverted. It made 117%, against 85% for SPY at the same risk. On 2024 to 2026 it lost 9% while SPY at the same risk made 19%. A pass needed both periods.

The signal is VIX divided by 3-month VIX at the close, traded at the next open through VIXY, a fund of the two nearest VIX futures. The position is 10% of the account, reset daily, so a doubling of VIXY overnight costs 10%. The [rule](rules/strategy-vix-curve.md) was committed before any result was seen. Returns are above Treasury bills.

| 2011 to 2023 | Before costs | After costs | High costs | Sharpe (95% range) | Worst fall | SPY, same risk: return / worst fall | Beyond SPY's moves, a year (95% range) | Chance with no edge | Passed |
|---|---|---|---|---|---|---|---|---|---|
| 1. Short, out when inverted | +107% | +95% | +79% | 0.90 (0.40 to 1.46) | -7.3% | +70% / -12.5% | +2.7% (0.4 to 5.0) | 8% | no |
| 2. Short, long when inverted | +134% | +117% | +93% | 0.90 (0.39 to 1.45) | -9.1% | +85% / -14.5% | +4.9% (1.5 to 8.4) | 2% | **yes** |
| 3. As 1, share risk hedged | +26% | +18% | +7% | 0.39 (-0.12 to 0.92) | -11.4% | +37% / -7.4% | +1.4% (-0.4 to 3.1) | 36% | no |
| 4. As 1, only when VIX is falling | +70% | +60% | +47% | 0.75 (0.24 to 1.30) | -6.3% | +58% / -10.7% | +1.9% (-0.3 to 3.9) | 23% | no |

| 2024 to December 24, 2026 | Before costs | After costs | High costs | Sharpe (95% range) | Worst fall | SPY, same risk: return / worst fall | Beyond SPY's moves, a year (95% range) | Verdict |
|---|---|---|---|---|---|---|---|---|
| 1. Short, out when inverted | -1.1% | -2.6% | -4.6% | -0.10 (-0.96 to 1.01) | -11.0% | +16.8% / -8.4% | -4.0% (-9.2 to 0.7) | dropped |
| 2. Short, long when inverted | -7.0% | -8.7% | -11.3% | -0.36 (-1.31 to 0.77) | -15.2% | +19.4% / -9.6% | -4.6% (-12.6 to 2.9) | dropped |
| 3. As 1, share risk hedged | -10.1% | -11.6% | -13.8% | -0.99 (-1.89 to -0.06) | -15.2% | +10.1% / -5.1% | -4.4% (-8.8 to -0.4) | dropped |
| 4. As 1, only when VIX is falling | -4.6% | -6.0% | -8.0% | -0.38 (-1.26 to 0.61) | -11.0% | +12.5% / -6.3% | -4.3% (-8.1 to -0.6) | dropped |

![Whole period](charts/strategy_vix_curve_overview.png)

![2011 to 2023](charts/strategy_vix_curve.png)

![2024 to 2026](charts/strategy_vix_curve_check.png)

The points below were worked out after seeing the results and are not evidence for a new rule.

- **The daily gain shrank.** With the curve sloping up, VIXY lost 0.23% a day on average to 2023 and 0.07% a day from 2024. The curve was about as steep on average (ratio 0.89 and 0.90).
- **The signal was late in August 2024.** VIX stood just below its 3-month level at the close on Friday, August 2. VIXY rose 43% on Monday. From July 31 to August 8 version 1 lost 8.3% and version 2 lost 11.2%, because it went long just before the drop. Version 1 without those days would have made about 6%, still far less than SPY at the same risk.
- **Going long worked in long crashes, not in short ones.** Version 2 gained 11% in February and March 2020, 3% in February 2018 and 4% in April 2025. It needs the inversion to last.
- **The loss cap worked.** The worst day was -5.3%. Always being short at the same size made +3.6% from 2024, also far behind SPY.
- **Waiting for VIX to fall avoided August 2024 and lost anyway,** mostly in 2026 (-7.1%).

All 12 combinations of version and entry level, and always short, are in [2011 to 2023](tables/strategy_vix_curve_build.csv) and [2024 to 2026](tables/strategy_vix_curve_check_build.csv); [by year](tables/strategy_vix_curve_years.csv) and [from 2024](tables/strategy_vix_curve_check_years.csv). Full statistics: [2011 to 2023](strategy_vix_curve-statistics.md) and [2024 to 2026](strategy_vix_curve_check-statistics.md).

**Limits:** three years with one large shock are few, and the ranges for versions 1 and 2 still include a small edge. The rule said in advance that a loss ends the idea. Spreads and the 3% borrowing fee are assumptions. VIXY stands in for the futures. The luck test counts the 16 short-volatility tries, not every test in this project.

A separate program working from the raw price files matched versions 1 to 3 in both periods: within 0.7 points of return, and the same worst falls. Version 4 was not recounted.

To rerun: `python -m perps.vix_curve download`, `build`, `check`, `charts`.

## A small volatility sleeve beside the ETFs (Claude's suggestion, outside Kalshi)

**0 of 4 passed.** Adding a small volatility sleeve to SPY, QQQ and IWM did about the same as holding a little more of the ETFs. Over 2013 to 2026, all three sleeves together added 0.3% a year for the same risk, with a 95% range of -0.7% to 1.3%. On 2024 to 2026 they took away 0.8% a year.

The stocks stay at 100%, and the sleeve sits on top because it needs margin, not cash. Each sleeve is scaled to swing 3% a year. "Better by" is the portfolio's yearly return less that of the ETFs sized to the same volatility. The [rule](rules/strategy-vol-sleeve.md) was committed before any combined result was seen.

| 2013 to 2023 | Sleeve alone, before / after costs | ETFs plus sleeve | ETFs, same risk | Worst fall, with sleeve / ETFs same risk | Better by, a year (95% range) | At high costs | Verdict |
|---|---|---|---|---|---|---|---|
| Short VIX futures | +38% / +34% | +361% | +305% | -34.1% / -36.3% | +1.2% (-0.1 to 2.5) | +0.8% | failed |
| Put spreads | +22% / +20% | +306% | +319% | -37.1% / -37.2% | -0.3% (-1.2 to 0.6) | -0.4% | failed |
| Hedged straddles | +19% / +12% | +292% | +281% | -36.9% / -34.7% | +0.3% (-1.4 to 1.9) | -0.3% | failed |
| All three | +33% / +27% | +336% | +311% | -36.7% / -36.7% | +0.5% (-0.7 to 1.7) | +0.1% | failed |

| 2024 to December 24, 2026 | Sleeve alone, before / after costs | ETFs plus sleeve | ETFs, same risk | Worst fall, with sleeve / ETFs same risk | Better by, a year (95% range) | At high costs | Verdict |
|---|---|---|---|---|---|---|---|
| Short VIX futures | -0.6% / -1.4% | +39% | +48% | -22.3% / -23.4% | -2.2% (-4.8 to 0.3) | -2.5% | dropped |
| Put spreads | +5.3% / +5.0% | +47% | +49% | -25.3% / -24.1% | -0.5% (-2.4 to 1.2) | -0.6% | dropped |
| Hedged straddles | +5.2% / +3.9% | +47% | +44% | -22.6% / -22.0% | +0.6% (-2.7 to 3.6) | +0.2% | open |
| All three | +4.1% / +3.1% | +45% | +48% | -24.0% / -23.6% | -0.8% (-2.9 to 1.3) | -1.1% | dropped |

The ETFs alone made +258% (Sharpe 0.75, worst fall 33%) and then +42% (0.77, 21%). With all three sleeves the Sharpe was 0.77 and then 0.73. After counting 186 tries, no sleeve's 2013 to 2023 result is unusual (chance near 100% for each).

![What each sleeve added](charts/strategy_vol_sleeve_overview.png)

![2013 to 2023](charts/strategy_vol_sleeve_2013_2023.png)

![2024 to 2026](charts/strategy_vol_sleeve_2024_2026.png)

- **The sleeves are mostly stock risk under another name.** Their weekly returns move with the ETFs: correlation 0.65 for VIX futures, 0.87 for put spreads, 0.27 for hedged straddles and 0.75 together. In the worst fifth of stock weeks every sleeve lost money on average.
- **Mixing them helped little.** The three also move together (0.38 to 0.58), and they lost at the same time in 2018 and 2022.
- **"Small" did not stay small.** Built to swing 3% a year, all three together lost 4.9% in the five weeks to March 20, 2020, on top of a 33% fall in the ETFs.
- **Hedged straddles on 2024 to 2026 were new evidence.** They stay slightly positive after costs, but the range is wide and they failed on 2013 to 2023, where high costs turned the gain into a loss.
- **Size does not change the answer.** At 1.5% and 6% a year the signs after costs are the same in both periods ([all sizes](tables/strategy_vol_sleeve_sizes.csv)).

[Both periods](tables/strategy_vol_sleeve_build.csv), [by year](tables/strategy_vol_sleeve_years.csv) and [in market shocks](tables/strategy_vol_sleeve_events.csv) are separate, with full statistics for [2013 to 2023](strategy_vol_sleeve_2013_2023-statistics.md) and [2024 to 2026](strategy_vol_sleeve_2024_2026-statistics.md).

**Limits:** the sleeves are earlier tests, so most of this is not fresh evidence. Options are assumed to fill halfway between the middle and the far side. Values are weekly, and the 95% ranges do not rule out a gain of about 1% a year. Margin calls and taxes are ignored.

A separate program rebuilt the 459 hedged straddles of 2024 to 2026 from the raw quotes (+4.8% before scaling, against +4.6%). It also matched all eight portfolios' returns and falls, starting from the saved sleeve returns. The VIX and put spread sleeves were recounted in their own tests, not again here.

To rerun: `python -m perps.strategy_vol_sleeve sleeves`, then `build` and `charts`.

## Covered calls on SPY (Alfredo's idea, outside Kalshi)

**0 of 4 headline versions passed, and none of the 25 combinations did.** Every combination made less than holding SPY alone, in both periods. The premiums were real, but on average SPY's rises above the strike cost more than the premiums brought in.

The position is 100 SPY shares and one call sold, held to expiry and then replaced. The call is sold at the bid. Early exercise before dividends is included. Every possible start week is run and averaged. Returns are above Treasury bills. The [rule](rules/strategy-covered-calls.md) was committed before any result was seen.

| 2013 to 2023 | Before / after costs | SPY alone | SPY, same risk | Worst fall / SPY same risk | Sharpe | Better than SPY at the same risk, a year (95% range) | Verdict |
|---|---|---|---|---|---|---|---|
| 0.50 delta, 4 weeks | +91% / +87% | +229% | +138% | -27.3% / -23.3% | 0.57 | -2.2% (-5.1 to 0.6) | failed |
| 0.30 delta, 4 weeks | +122% / +119% | +229% | +172% | -29.8% / -26.8% | 0.61 | -2.0% (-4.3 to 0.1) | failed |
| 0.30 delta, 1 week | +121% / +111% | +229% | +160% | -28.4% / -25.6% | 0.61 | -1.9% (-4.6 to 0.4) | failed |
| 0.30 delta, 13 weeks | +161% / +160% | +229% | +162% | -30.1% / -25.8% | 0.75 | -0.1% (-2.4 to 2.1) | failed |

| 2024 to December 24, 2026 | Before / after costs | SPY alone | SPY, same risk | Worst fall / SPY same risk | Sharpe | Better than SPY at the same risk, a year (95% range) | Verdict |
|---|---|---|---|---|---|---|---|
| 0.50 delta, 4 weeks | +30% / +30% | +44% | +29% | -13.8% / -12.1% | 0.88 | 0.0% (-4.6 to 4.3) | open |
| 0.30 delta, 4 weeks | +37% / +37% | +44% | +36% | -15.9% / -14.5% | 0.90 | +0.3% (-3.4 to 3.7) | open |
| 0.30 delta, 1 week | +29% / +28% | +44% | +34% | -14.8% / -14.0% | 0.74 | -1.7% (-6.3 to 2.3) | dropped |
| 0.30 delta, 13 weeks | +40% / +40% | +44% | +37% | -16.1% / -14.8% | 0.93 | +0.7% (-2.8 to 4.0) | open |

SPY's Sharpe was 0.76 and 0.88, its worst falls 32% and 17%. After counting 211 tries, no combination's result to 2023 is unusual.

Dollars a year on 100 shares, one 4-week call at a time:

| Delta | 2013 to 2023: premium | Paid out | Net after costs | 2024 to 2026: premium | Paid out | Net after costs |
|---|---|---|---|---|---|---|
| 0.50 | $5,993 | $7,529 | -$1,562 | $12,453 | $14,358 | -$1,931 |
| 0.40 | $4,153 | $5,374 | -$1,245 | $8,486 | $9,937 | -$1,475 |
| 0.30 | $2,591 | $3,669 | -$1,099 | $5,372 | $6,300 | -$947 |
| 0.20 | $1,425 | $1,741 | -$334 | $3,010 | $3,595 | -$601 |
| 0.10 | $578 | $645 | -$80 | $1,208 | $1,427 | -$231 |

![Strikes, maturities and P&L](charts/strategy_covered_calls_overview.png)

![2013 to 2023](charts/strategy_covered_calls_2013_2023.png)

![2024 to 2026](charts/strategy_covered_calls_2024_2026.png)

- **Premium is not extra yield.** At 0.30 delta and 4 weeks it is about 8.7% of the position a year, but the calls as a whole cost 4.2% a year to 2023 and 2.1% after. A price cap on a rising asset is what is being sold.
- **They cushion falls a little and give up much more in rises.** In weeks when SPY fell over 3%, the 4-week at-the-money call gained 1.3%. In weeks when it rose over 3%, the call lost 1.8%. Holding less SPY gave the same swings with a smaller worst fall.
- **Longer and further out was less bad.** One-week calls were the worst maturity in both periods. The best cells, 0.10 and 0.20 delta at 8 and 13 weeks, gained 0.2 to 0.6 points a year on SPY at the same risk to 2023, and 0.0 to 0.4 after: too small to tell from luck.
- **The dollar loss was largest after VIX was above 19,** because calls sold after a fall miss the rebound. This holds for all four headline versions in both periods.
- **They won in flat and falling years.** The 4-week at-the-money version beat SPY in 2015 (+6% against 0%), 2022 (-7% against -20%) and 2026 (+7% against +4%).
- **A real fund agrees.** From July 2013 XYLD, which sells monthly at-the-money S&P 500 calls, made 120% after its fees. Our closest version made 136% and SPY 357%.

[All 25 combinations](tables/strategy_covered_calls_build.csv), [by year](tables/strategy_covered_calls_years.csv), [by VIX at the sale](tables/strategy_covered_calls_by_vix.csv) and [by SPY's week](tables/strategy_covered_calls_by_week.csv) are separate, with full statistics for [2013 to 2023](strategy_covered_calls_2013_2023-statistics.md) and [2024 to 2026](strategy_covered_calls_2024_2026-statistics.md).

**Limits:** SPY rose strongly in both periods, and a long flat market would suit covered calls better. These years were already used for other option tests. Taxes are ignored, and would usually make it worse. Rolling calls early, or closing them before expiry, was not tested.

A separate program working from the raw quotes and prices, with its own deltas and dividend check, sold the same number of calls in all eight headline runs. Its yearly result from the calls was within 0.15 points of ours.

To rerun: `python -m perps.strategy_covered_calls download`, `sales`, `build`, `charts`.

## Selling one at-the-money SPY call and buying two higher (Alfredo's idea, outside Kalshi)

**0 of 4 headline versions passed, and none of the 36 combinations did.** The trade behaves as Alfredo described when SPY falls or jumps. But it loses when SPY rises a little, and that is what SPY does most often. Losses can be made smaller, but the gains shrink with them.

One set sells a call at 0.50 delta and buys two at 0.35, 0.30 or 0.20 delta with the same expiry. No shares are held, and there is one set for every 100 shares' worth of SPY in the account. Calls are sold at the bid and bought at the ask. The [rule](rules/strategy-call-backspread.md) was committed before any result was seen.

Average result by where SPY ended, both periods, buying two at 0.30 delta:

| SPY over the trade | 4 weeks, held: share of trades | Average, % of SPY's price | 13 weeks, held: share of trades | Average, % of SPY's price |
|---|---|---|---|---|
| Down | 33% | 0.0 to +0.2 | 18% | +0.4 to +0.5 |
| Up 0 to 2% | 25% | -0.5 | 14% | -0.7 |
| Up 2 to 4% | 26% | -0.4 | 21% | -1.7 |
| Up 4 to 6% | 10% | +0.2 | 23% | -1.1 |
| Up 6 to 10% | 6% | +2.1 | 17% | +0.2 |
| Up over 10% | 1% | +3.9 | 8% | +5.6 |

| Buy 2 at 0.30 | 2013 to 2023, before / after costs | SPY at the same risk | Worst fall | Trades won | Beyond SPY's moves, a year (95% range) | 2024 to 2026, before / after costs | SPY at the same risk | Beyond SPY's moves, a year (95% range) | Verdicts |
|---|---|---|---|---|---|---|---|---|---|
| 4 weeks, held | +4.7% / -0.6% | +41% | -14.6% | 58% | +0.2% (-2.4 to 2.7) | -0.3% / -1.0% | +8% | -0.9% (-4.1 to 2.7) | failed, dropped |
| 13 weeks, held | -4.2% / -6.3% | +39% | -13.4% | 43% | -1.6% (-3.8 to 0.6) | -1.1% / -1.4% | +7% | -1.0% (-3.8 to 1.8) | failed, dropped |
| 13 weeks, closed half-way | +8.2% / +1.7% | +24% | -6.6% | 43% | -0.5% (-2.0 to 0.9) | +3.5% / +1.8% | +6% | 0.0% (-2.2 to 2.3) | failed, dropped |
| 13 weeks, half-way, calm only | -1.7% / -4.9% | +14% | -6.6% | 41% | -0.7% (-1.6 to 0.3) | +0.1% / -0.5% | +3% | -0.3% (-1.6 to 0.9) | failed, dropped |

![Where it wins and loses](charts/strategy_call_backspread_overview.png)

![2013 to 2023](charts/strategy_call_backspread_2013_2023.png)

![2024 to 2026](charts/strategy_call_backspread_2024_2026.png)

- **The losing zone is SPY's usual path.** Half of the 4-week trades ended with SPY up 0 to 4%, and 57% of the 13-week trades with SPY up 0 to 6%. The loss is largest if SPY ends exactly at the higher strike.
- **Closing half-way did manage losses.** For 13-week calls it cut the worst trade from 3.9% to 1.3% of SPY's price and halved the worst fall. It made small gains in both periods, but less than a small holding of SPY with the same swings.
- **Opening only when VIX was low did not help.** It reduced size and missed the rebounds after sell-offs. Big gains came from a few rallies, such as spring 2020 and spring 2026.
- **Strike matters mostly through share exposure.** Buying two at 0.35 delta made money in most versions (up to +19% to 2023), because the set then leans long. After SPY's own moves are taken off, nothing reliable is left. Buying at 0.20 lost in all 24 cases.
- **Added to 100 shares of SPY it did not help either.** The four headline versions gave +200% to +229% to 2023 against +229% for SPY alone.

[All 36 combinations](tables/strategy_call_backspread_build.csv), [results by SPY's move](tables/strategy_call_backspread_by_move.csv) and [by year](tables/strategy_call_backspread_years.csv) are separate, with full statistics for [2013 to 2023](strategy_call_backspread_2013_2023-statistics.md) and [2024 to 2026](strategy_call_backspread_2024_2026-statistics.md).

**Limits:** these quotes were already used for covered calls, so the result was partly foreseeable. One combination (two calls at 0.30, 2 weeks, held) stays open on 2024 to 2026 but failed before. Trades that win rarely and big need long samples. Exits other than half-way, such as closing on a price move inside the week, cannot be tested with weekly quotes. Taxes are ignored.

A separate program on the raw quotes opened the same number of trades as the first three headline versions in both periods, with yearly results within 0.15 points. The calm-only version was not recounted.

To rerun: `python -m perps.strategy_call_backspread trades`, `build`, `charts`.

## Selling corn and soybean option volatility, hedged daily (from published papers, outside Kalshi)

**0 of 4 passed.** There is a premium in both crops before costs, and it is steadiest over USDA crop reports. But trading costs take most or all of it: only two versions ended above zero, neither reliably.

Each week a corn and a soybean option package about 30 days from expiry is sold at the bid, hedged with futures at every settlement and held to expiry. The fourth version sells a straddle the session before each monthly crop report and buys it back at 1:00 PM Chicago on report day. The [rule](rules/strategy-grain-vol.md) and code were committed before the quotes were bought. Holiday fixes to the calendar were added after buying, before any result.

First sale August 2010 to December 2023:

| | Sold | Before costs | Half costs | After costs | Sharpe before costs (95% range) | Sharpe after costs (95% range) | Worst fall | Trades won | Chance if no edge | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| Straddles | 1,256 | +49% | +20% | -3% | 0.80 (0.25 to 1.36) | -0.05 (-0.57 to 0.50) | -18% | 52% | 81% | failed |
| Straddles, crash protection | 1,229 | +27% | 0% | -21% | 0.59 (0.06 to 1.14) | -0.55 (-1.04 to -0.03) | -26% | 46% | 100% | failed |
| All out-of-the-money options | 1,256 | +33% | +18% | +4% | 0.89 (0.36 to 1.46) | 0.12 (-0.39 to 0.67) | -8% | 58% | 57% | failed |
| Straddles over crop reports | 315 | +46% | +27% | +11% | 1.45 (0.86 to 2.01) | 0.43 (-0.14 to 1.06) | -3% | 68% | 13% | failed |

![Where the premium goes](charts/strategy_grain_vol_overview.png)

![Cumulative P&L](charts/strategy_grain_vol.png)

- **The premium is mostly in corn.** Before costs an average corn straddle kept 0.45% of the future's price, a soybean straddle 0.12%. Implied volatility averaged 24.9% in corn against 22.9% that followed, and 19.6% against 19.2% in soybeans.
- **For monthly straddles the hedge costs more than the options.** Of 0.30% average cost, 0.22% is the daily hedge at one full tick a trade. That is a cautious assumption. At half a tick (not judged, worked out after the result) the straddles would have made about 11% over the whole period instead of losing 3%, still under 1% a year.
- **Over crop reports the option spread is the cost.** It took 0.16% of the 0.24% average gain. Before costs the trade gained in every year. After costs nearly all of the profit came by 2015 and in 2021.
- **The bad months are April to June,** when planting and early weather move prices more than options allow for. The worst straddle sold on 20 April 2012 lost 6.7% of the future's price, going into the drought. January, March and December were best. This was seen after the fact and is not a rule.
- **Higher implied volatility paid more,** as with the ETFs: after costs +0.27% for the top third of weeks and -0.27% for the bottom third.
- **The paper's Sharpe ratios of 1.71 and 1.95 were not reproduced.** The nearest version here has 0.89 before costs. It covers later years, both crops at once, options out to 0.05 delta only and overlapping weekly sales, so it is not an exact copy.

By [market](tables/strategy_grain_vol_market.csv), [month](tables/strategy_grain_vol_month.csv), [year](tables/strategy_grain_vol_year.csv) and [level of implied volatility](tables/strategy_grain_vol_level.csv), with [skipped sales](tables/strategy_grain_vol_skipped.csv) and [full statistics](strategy_grain_vol-statistics.md).

**Limits:** quotes are seen once a week, so margin calls and falls inside a week are not. Interest on the account is left out. Nine wanted days have no quotes. 2024 to 2026 was not bought, since nothing earned a recheck.

A separate program working from the raw quotes sold the same 1,256 straddles and 307 of the 315 crop report trades (it skips the 8 where a buy-back quote had to be replaced). No trade differed by more than 0.11% of the price, and the averages matched to 0.01%. The crash protection and out-of-the-money versions were not recounted.

To rerun: `python -m perps.grain_options buy --max 5` (costs money), `clean`, then `python -m perps.strategy_grain_vol trades`, `build`, `charts`.

## Follow the hedgers: buy what producers and other hedgers bought last week (from a published paper, approved by Alfredo)

**0 of 2 passed, and it is not close.** Both versions lost money even before costs. The effect the paper reports does not show up on these 13 markets, not even in the years the paper itself covers.

Each week the 13 energy and farm markets are ranked by how much commercial traders added to their net position in the CFTC's report. The book buys the top four and sells the bottom four
at the first settlement after the report is public. The idea is from Kang, Rouwenhorst and Tang (Journal of Finance, 2020). The [rule](rules/strategy-hedgers.md) and code were committed before any return was computed.

![Follow the hedgers](charts/strategy_hedgers.png)

| July 2010 to December 2023 | Net | A year | Before costs | Sharpe of monthly returns (97.5% range) | Costs | At double costs | Worst fall | Verdict |
|---|---|---|---|---|---|---|---|---|
| A. Held one week | -72.2% | -9.1% | -50.4% | -0.29 (-0.98 to 0.28) | 33% | -84.4% | -80% | Fail: lost money |
| B. Held three weeks | -47.6% | -4.7% | -32.0% | -0.25 (-0.88 to 0.36) | 20% | -59.7% | -49% | Fail: lost money |

Costs are totals, as a share of the starting account. Because neither passed, **2024 to 2026 was not opened for this rule**. The [full statistics](strategy_hedgers-statistics.md) are on their own page.

**The paper's own table, on these markets.** Average return of the four hedgers bought most, less the four they sold most, before costs:

| Trading days after the report date | Paper, 26 markets, 1994 to 2014 | Here, 2010 to 2023 (t) | Here, to November 2014 (t) |
|---|---|---|---|
| 1 to 4, before the report is out | +0.21% | +0.18% (1.7) | 0.00% (0.0) |
| 5 to 10 | +0.30% | -0.08% (-0.6) | -0.14% (-0.9) |
| 11 to 20 | +0.15% | -0.13% (-0.7) | -0.17% (-0.7) |

**Shown, not judged**

- **The published size is ruled out here for days 5 to 10.** The 95% range around -0.08% runs from about -0.35% to +0.19%, below the paper's 0.30%.
- **What little there is comes before anyone can trade it.** The only positive window ends before the first settlement after publication, and even that could be luck.
- **Hedgers behave as the paper says.** They buy when prices fall: the rank link with the same week's price move averages -0.42. Here they are just not paid for it afterwards.
- **Random books:** A beat 32% of 200 dealt at random, B 30%. The ranking carries no useful information.
- **Doing the opposite is not an edge either.** The losses before costs are within luck, and costs would take 1.5% to 4% a year.
- **Energy or farm alone** lost too: -69% and -63% for A, -41% and -15% for B. Betting against speculators lost 54% and 45%.
- **Which years:** A lost 43% in 2012 and gained 34% in 2011. Gas and soybeans lost the most.
- **Buy and hold** of all markets, at half the size, made 8%.

**Limits**

- 13 markets, not the paper's 26. Metals, coffee, sugar, cocoa and cotton are missing, and four of the 13 are oil or its products. The effect may still exist there.
- The paper buys and sells the top and bottom fifth; here it is four of 13.
- The paper's definitions and figures were read through a tool that summarizes its draft, not from the printed article.
- 26 of 704 weeks have no new book, because the report was late or later corrected.
- Prices of these markets and years have been used by earlier tests here. The hedger signal had not.

A separate program, from the raw tables and ignoring holiday delays, gives -49.7% for A before costs against -50.4%. B was not recounted.

To rerun: `python -m perps.hedgers`, `python -m perps.databento curves`, then `python -m perps.strategy_hedgers build`, `report`.

## Curve momentum on eight new markets (second look at a near miss, approved by Alfredo)

**Fail. It lost 35.5% over 12.5 years, so curve momentum is dropped.** The rule that nearly passed on 13 energy and farm markets was run unchanged on eight it had never seen: gold, silver, copper, platinum,
palladium, feeder cattle, oats and rice. The [rule](rules/strategy-curve-momentum-new.md) and code were committed before the prices were bought ($1.08).

![Curve momentum, new markets](charts/strategy_curve_momentum_new.png)

| July 2011 to December 2023 | Net | A year | Before costs | Sharpe of monthly returns (95% range) | Costs | At double costs | Worst fall | Verdict |
|---|---|---|---|---|---|---|---|---|
| Nearby contracts, 1 reading | -35.5% | -3.5% | -5.9% | -0.15 (-0.66 to 0.33) | 25% | -56.0% | -59% | Fail: range includes zero, lost money |

Costs are totals, as a share of the starting account. 2024 to 2026 was not bought. The [full statistics](strategy_curve_momentum_new-statistics.md) are on their own page.

**Shown, not judged**

- **The ranking carried no information here.** Before costs it beat 58% of 200 random rankings. On the first 13 markets it beat 98.5%.
- **All 21 markets in one ranking,** as in the paper: +106%, Sharpe 0.39 (-0.20 to 1.01), and 0.50 before costs against the paper's 0.92. Thirteen of these markets were already seen, so this is not a test.
- **Metals alone** made 49%, Sharpe 0.26 (-0.27 to 0.81). Nothing to tell from luck.
- **Leaving out one market** gives a Sharpe between -0.55 (palladium) and 0.18 (oats). Only the version without oats made money.
- **Years:** it lost in eight of thirteen calendar years. 2012, 2017, 2019, 2020 and 2023 gained.
- Ranking on ordinary momentum lost 77%, on curve slope 37%. Buy and hold made 2.5%.

**Limits**

- A true Sharpe of 0.4 would have failed about 7 times in 10, so this does not prove there is no edge. But the estimate is below zero even in this cheap check, and nothing supports the first result.
- The cost of thin markets (platinum, palladium, feeder cattle, oats, rice) is judgment. It does not decide the result, which is a loss before costs too.

A separate program without shared code gives the same -35.5% and the same costs.

To rerun: `python -m perps.metals_momentum buy --max 2`, `python -m perps.databento fetch JOB`, `python -m perps.metals_momentum clean FILE`, `build`, `report`.
