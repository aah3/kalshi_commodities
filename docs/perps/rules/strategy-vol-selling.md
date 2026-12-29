# Selling straddles and iron condors on ETFs. Frozen rule

Written and committed 2026-12-29, before any option quote was bought or seen. Alfredo's idea; Alfredo approved buying 2013 to 2023.
Code: `perps/options.py` (rules) and `perps/strategy_vol_selling.py` (test). If a rule here and the code disagree, the run does not count.
This cannot be traded on Kalshi. It needs a broker with options.

## Rule

- **When:** the last trading day of every week at 3:45 PM ET (12:45 PM on short days), April 2013 to December 2023.
- **Expiry:** the listed one nearest to 30 days away, between 16 and 44 days, that falls on such a weekly date.
- **Straddle:** sell the call and the put at the strike nearest the forward price.
- **Iron condor:** sell the call and the put nearest 0.20 delta, buy those nearest 0.05 delta. These are the [Cboe iron condor index](https://www.cboe.com/insights/posts/benchmark-indices-series-volatility-management-with-cboes-bfly-and-cndr-indices/) strikes.
- **Hold** to 3:45 PM on expiry day, then close. No stop, no hedging, no adjusting.
- **Size:** each week sells options on 1/4.35 of the account's target, split equally over the group's markets. The target is 1x the account in straddles and 2x in condors, which risk far less. No sale is resized later.
- **Forward and delta** come from the quotes themselves (put-call parity, Black-76, no interest).

## Prices and costs

- Sell at the bid and buy at the ask, both ways. $0.68 a contract for each leg each way (commission and exchange fees). Fractions of a contract are allowed.
- At expiry a leg out of the money with no bid expires at zero. A missing ask, or one more than 2% of the ETF price above what the leg is worth, is replaced by that worth plus 0.1% of the ETF price, and counted.
- A sale is skipped, and counted, if a needed quote is missing or a sold leg's bid is under half its ask.
- Interest on the account is left out, so results are above Treasury bills.

## Readings: 8

| | Shares (SPY, QQQ, IWM) | Metals (GLD, SLV) | Oil (USO) | Metals, high volatility only |
|---|---|---|---|---|
| Straddle | 1 | 2 | 3 | 4 |
| Iron condor | 5 | 6 | 7 | 8 |

"High volatility only": sell a market only when GVZ or VXSLV closed the day before above its median of the past 252 days. It comes from the earlier study on the same years, so for readings 4 and 8 these years are **not** a fresh test.

## Pass mark for 2013 to 2023, all required

1. The chance that the best of 8 readings does this well with no edge is under 5% (whole weeks resampled).
2. Net result above zero in both halves, before and after the middle of August 2018.
3. Above zero at 1.5 times the costs, and without its best quarter.
4. **More than share or metal risk in disguise:** after taking off the part explained by the ETF's own weekly moves (SPY for shares, half GLD and half SLV, or USO), the average is still above zero with a 95% range above zero.
5. Worst fall smaller than 50%.

A reading that passes earns one test on 2024 to 2026, which must be bought separately with Alfredo's yes. The others stop here.

## Known in advance

- Index data to 2023 said sellers were paid on average, that waiting for a spike did not help, and that shares had worst months of 23% to 36% of the price.
- 2008 is not in these years. February 2018 and March 2020 are.
- The account is valued once a week, so falls inside a week are not seen, and margin calls are not modeled. Early assignment is ignored.
- USO had a 1-for-8 reverse split on April 28, 2020. Options sold before it are followed under their adjusted name, USO1.
- No other delta, expiry, stop or size will be tried to rescue a result.
