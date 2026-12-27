# Betting against the first move after scheduled news: gasoline and diesel. Frozen rule

Written and committed on 2026-12-27, before any return after scheduled news was computed for these two markets.
Code: `perps/strategy_fade_products.py`. If a rule here and the code disagree, the run does not count.

## Question

Betting against the first move in WTI, Brent and gas made money in 2024-2026 but missed one mark
([strategy-fade.md](strategy-fade.md)). Does the same rule, unchanged, work on two energy markets that
played no part in finding it?

## Rule

As "Five days, energy": Fed, CPI, jobs and consumer confidence days; first reaction of at least one standard
deviation; take the opposite side; hold five trading days; 40% yearly volatility divided by two markets; no stop.

**One reading: gasoline (RBOB) and diesel together**, on dated futures from Databento, each month's contract held and rolled as in
strategy 3. No other hold, threshold, event or market will be tried.

One thing differs because of the data. Futures have one price a day, the settlement at 2:30 PM ET, in place of a 4 PM close and a
next-morning open. So the reaction runs from settlement to settlement, and a trade is made at the **next day's** settlement. A Fed
statement at 2:00 PM leaves half an hour of reaction inside the first settlement.

## Costs

Taker fee 2.4 bp a side and Kalshi's 90th-percentile spread: about 14.5 bp a round trip in gasoline and 22 bp in diesel. Rolls charge both
legs. Zero funding in the main case, stressed funding shown. Both perps have traded on Kalshi only since 10 December 2026.

## Order and pass mark

All years are opened at once: this asks whether an effect repeats, and stopping early would leave that unanswered. The cost check stays as a mark.
To pass, all of these:

1. Before 2024: average price gain at least twice the trading cost.
2. Net return above zero in 2024-2025 and in 2026.
3. The 95% range of the average net result a trade, 2024-2026, is above zero (whole weeks resampled).
4. Net return for 2024-2026 above zero at 1.5 times the costs, without the best month, and without the better market.
5. The average gross gain beats 95% of random sets of ordinary days in the same years, traded by the same rule.
6. At least 30 trades in 2024-2026.

This is the seventh version of the bet. A pass here does not turn the earlier fail into a pass.

## How much of it is new evidence

Gasoline and diesel follow crude, so the same luck could show up twice. Also reported, deciding nothing:

- **Trades of their own:** the average gain of trades opened when the rule had no WTI trade on the same side at that moment, on dated WTI run the same way.
- **WTI, Brent and gas on dated futures,** run by this same code, for a like-for-like comparison.
- **Gasoline on the fund UGA,** with closes and next opens as in the earlier test.

## What is not blind

Prices of both contracts were opened to 2023 for energy carry, and gasoline's fund to 2026 for the seasonal test, neither around news.
I know the 2024-2026 result for crude and gas, and these two markets move with crude, so I expect a gain.
