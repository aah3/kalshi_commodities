# Selling corn and soybean option volatility, hedged daily. Frozen rule

Written and committed 2026-12-30 ET, before any option quote was bought. Suggested by Claude from published papers, agreed by Alfredo. Code: `perps/grain_options.py`, `perps/strategy_grain_vol.py`. If a rule here and the code disagree, the run does not count.

**Why it might work.** Farmers and grain buyers pay for protection against weather and crop reports. [Exploring the Variance Risk Premium Across Assets](https://www.aeaweb.org/conference/2024/program/paper/hiTeT8SE) finds that sellers earned a Sharpe ratio of 1.71 in corn and 1.95 in soybeans, 2006 to 2020, with no estimate of trading costs. **Why it might not.** Urcola and Irwin (2011) found no meaningful excess return in corn and soybean straddles, 1985 to 2009. Shares failed the same test here after costs. This is not known to be tradable on Kalshi.

## Data

- CME quotes from Databento: bid and ask at 1:00 PM Chicago (11:30 AM on short days) on the last session of each week, and on the session before and the day of each USDA monthly crop report. June 2010 to December 2023. The 2012 drought is inside. Price before buying: $4.22.
- Standard and serial monthly options, 1 to 44 days from expiry, strikes within half of the future's price. No weekly or new-crop short-dated options.
- Expiry follows CME's rule: the Friday at least two business days before the last business day of the month before the contract month. Serial options turn into the next delivery month.
- Futures settlements by delivery month are already owned. Report days come from USDA's own files.
- **2024 to 2026 is not bought.** It stays unseen for a recheck.

## Readings: 4, corn and soybeans together, half each

| | What is sold | Size |
|---|---|---|
| 1 | Weekly: the straddle nearest the future's price, expiry nearest 30 days (16 to 44), held to expiry | 1x the account when full; each week sells 1/4.35 of it |
| 2 | Reading 1 with the 0.05-delta call and put bought against a crash | Same |
| 3 | Weekly: every out-of-the-money option from the money out to 0.05 delta, weighted by strike spacing over strike squared, as in the paper, two options for every future in all | Same |
| 4 | The straddle nearest the money, first expiry at least 7 days away, sold the session before a crop report and bought back at 1:00 PM on report day | 1x the account each time |

## Hedge

Futures of the option's own delivery month, equal and opposite to the package's delta. Set when the package is sold, at the price implied by put-call parity, reset at every daily settlement, ended at expiry (or when the package is bought back). Delta is Black-76 at each strike's latest implied volatility.

## Costs

Sell at the bid, buy at the ask. $2.50 a contract for each option and future, each way. One tick (a quarter cent) on every futures trade, including closing futures received at expiry. No netting between packages. Interest on the account is left out.

## Bad quotes

- No sale if a sold leg has no bid or its bid is under half its ask, if a bought leg has no bid, or if the straddle strike is more than 3% from the future's price.
- While held, a missing or absurd quote is replaced by the Black-76 value at the strike's last implied volatility. Replacements are counted. At a buy-back the replaced quote costs 5% of the value plus half a tick each.

## Shown three ways

Before all costs, at half the costs, after all costs. Only the last is judged.

## Pass mark, all required

1. The chance that the best of 4 tries does this well with no edge is under 5% (whole weeks resampled).
2. Net result above zero in both halves, before and after 17 March 2017.
3. Above zero at 1.5 times the costs, and without its best quarter.
4. After taking off the part explained by corn and soybean futures' own moves, the average has a 95% range above zero.
5. Worst fall smaller than 50%.

A reading that passes earns one recheck on 2024 to 2026, which needs a new quote and Alfredo's yes. The others stop.

## Also shown, not judged

Implied against realised volatility, and results by market, month, year and level of implied volatility.

## Known in advance

- Quotes are seen once a week, so falls inside a week and margin calls are not. A daily hedge does not stop a jump at a report or an overnight move, and days when futures hit their price limit settle at the limit.
- The two crops move together, so this is closer to one bet than two.
- No other delta, expiry, size, month or hedge timing will be tried to rescue a result.

## Added after buying the quotes, before any result was computed

- The settlement file listed holidays such as Good Friday as sessions. They are dropped, so those weeks sell on Thursday and an expiry on a holiday moves to the day before, as CME does.
- 23 December 2016 and 22 December 2017 also closed early and use 11:30 AM.
- Nine wanted days have no quotes at Databento (six in 2010, then 2 July 2015, 28 February 2020 and 2 July 2020). Nothing is sold then.
