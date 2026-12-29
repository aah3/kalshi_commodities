# Selling volatility with daily hedging, and selling the dearest contracts. Frozen rule

Written and committed 2026-12-29, before any result of these rules was seen. Asked for by Alfredo after the [first test](strategy-vol-selling.md), which hedged nothing, failed 8 of 8.
Code: `perps/strategy_vol_hedged.py`, with `perps/options.py`. If a rule here and the code disagree, the run does not count.
Same quotes, same years: April 2013 to December 2023. **These years are not fresh.** They were used for the first 8 readings, so all 14 tries count in the luck test. This cannot be traded on Kalshi.

## Implied volatility

Databento sells quotes, not implied volatility, so it is worked out here. For each strike, take the option that is out of the money, its price halfway between bid and ask, the forward price from put-call parity, and solve Black-76 (no interest, calendar days over 365).

## What stays from the first test

Weekly sales at 3:45 PM ET on the last trading day of the week, the listed expiry nearest 30 days (16 to 44), held to expiry, sold at the bid and bought at the ask, $0.68 a contract for each leg each way, the same replaced-quote and skipped-sale rules.

## Hedge, every trading day

- Hold ETF shares equal and opposite to the package's delta. Set it at the close on the day of the sale, reset it at every daily close, end it at the close on expiry day.
- Delta comes from Black-76 with each strike's implied volatility at the latest weekly quotes, the ETF's move since then and the days left.
- A share costs 1 cent to trade (half the spread and commission). Each sale pays for its own hedge, with no netting between sales. Shares earn the ETF's return above Treasury bills, dividends included.

## Contracts to choose from

In each of SPY, QQQ, IWM, GLD, SLV and USO: puts nearest 0.10, 0.25 and 0.50 delta and calls nearest 0.25 and 0.10, at the chosen expiry. The delta must be within 0.05 of the target and the bid at least 80% of the ask. That is up to 30 a week.

- **Fair volatility** is the ETF's own: the square root of the average of its past 21-day and past 252-day variance, to the day before.
- **Dear against recent moves:** implied over fair volatility.
- **Dear against its own normal:** that ratio over its median in the past 52 weeks for the same ETF and delta (26 weeks needed).

## Readings: 6

| | What is sold each week | Size |
|---|---|---|
| 1 | Straddles on SPY, QQQ, IWM | 1x the account |
| 2 | The same, with 0.05-delta options bought on both sides against a crash | 1x |
| 3 | The 3 contracts with the highest implied volatility | 2x |
| 4 | The 3 dearest against recent moves | 2x |
| 5 | The 3 dearest against their own normal | 2x |
| 6 | Reading 4, each with the 0.05-delta option on the same side bought against a crash | 2x |

At most one contract an ETF a week in readings 3 to 6. Size is the ETF value of the options sold when the book is full, so 2x in single options is as many options as 1x in straddles. Every week sells 1/4.35 of it, split equally.

Shown for comparison, not judged: all contracts sold equally; the straddles without the hedge; and all contracts sorted each week into fifths from cheapest to dearest.

## Every result is shown three ways

Before all costs (mid prices, free hedge), at half the costs, and after all costs. Only the last is judged.

## Pass mark, all required

1. The chance that the best of 14 tries does this well with no edge is under 5% (whole weeks resampled).
2. Net result above zero in both halves, before and after the middle of August 2018.
3. Above zero at 1.5 times the costs, and without its best quarter.
4. After taking off the part explained by weekly ETF moves (SPY for 1 and 2, the equal mix of all six for the rest), the average has a 95% range above zero.
5. Worst fall smaller than 50%.

A reading that passes earns one test on 2024 to 2026, which Alfredo has not approved buying. The others stop here.

## Known in advance

- Without the hedge, straddles on shares made 21% before costs and 7% after, over the whole period.
- The account is valued once a week. Falls inside a week, margin calls and early assignment are not seen.
- Hedging once a day does not protect against a jump overnight.
- No other delta, expiry, size, benchmark or hedge timing will be tried to rescue a result.
