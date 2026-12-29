# Selling puts, and collars, on SPY, QQQ and IWM. Frozen rule

Written and committed 2026-12-29, before any result of these rules was seen. Alfredo asked which other option strategies might work and approved this test.
Code: `perps/strategy_puts_collars.py`, with `perps/options.py`. If a rule here and the code disagree, the run does not count.
Same quotes and years as the [first](strategy-vol-selling.md) and [second](strategy-vol-hedged.md) tests, April 2013 to December 2023. **Not fresh:** 14 readings came before, so 18 tries count. Cannot be traded on Kalshi.

Both make money when shares rise, so profit alone proves nothing. The question is whether they **beat simply holding the ETFs at the same risk**.

## Rule

- **Put:** sell the put at the strike nearest the forward price, as [Cboe's PutWrite index](https://www.cboe.com/us/indices/dashboard/put/) does. No hedge.
- **Collar:** hold the ETF, buy the put nearest 0.25 delta and sell the call nearest 0.25 delta (within 0.05).
- Expiry nearest 30 days (16 to 44), traded at 3:45 PM ET on the last trading day of the week, held to expiry.
- One third of the account for each ETF, 1x in all.
- **Every week:** each week trades 1/4.35 of the size.
- **Only after spikes:** the full size at once, on the first weekly date with a spike in the 5 trading days before it (not counting that day), if that ETF has no package open. A spike is a day on which the ETF fell and its volatility index (VIX, VXN, RVX) rose, both by at least 1.5 standard deviations of the 60 days before, the definition of the [first study](study-vol-shock.md). Between spikes the put account holds only cash, and the collar account holds the ETFs unprotected.
- Collar accounts reset their ETFs to 1x every week.

## Prices and costs

Options sold at the bid, bought at the ask, $0.68 a contract a leg each way, the same rules for replaced quotes. ETF shares cost 1 cent each to trade. Results are above Treasury bills, dividends included. Shown before costs, at half and after all costs; only the last is judged.

## Readings: 4

| | Every week | Only after spikes |
|---|---|---|
| Put | 1 | 2 |
| Collar | 3 | 4 |

## Holding the ETFs at the same risk

SPY, QQQ and IWM in equal parts, reset weekly, at the size that gives the same weekly volatility as the strategy over the whole period. It is worked out afterwards, for comparison only. The **gap** is the strategy's weekly return less that of this holding.

## Pass mark, all required

1. The chance that the best of 18 tries has a gap this good with no edge is under 5% (whole weeks resampled).
2. Gap above zero in both halves, before and after the middle of August 2018, at 1.5 times the costs, and without its best quarter.
3. Net result above zero.
4. Worst fall no deeper than that of the same-risk holding.

Also shown, not judged: the return beyond the ETFs' own moves (slope from weekly returns), and packages after spikes against other weeks.

A reading that passes earns one test on 2024 to 2026, which Alfredo has not approved buying. The others stop here.

## Known in advance

- Selling single at-the-money puts with a daily hedge made a little before costs on these quotes. The unhedged put and both collars have not been looked at.
- The first study found no rebound of prices after spikes and no better pay for selling volatility then.
- Few spikes: about 5 a year for each ETF, often the same days.
- Valued once a week. Early assignment and taxes are ignored.
- No other strike, expiry, size or spike definition will be tried to rescue a result.
