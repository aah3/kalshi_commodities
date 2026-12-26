# Betting against crowded crypto. Frozen rule

Written and committed on 2026-12-26, before any strategy result was seen. Code:
`perps/crowding.py` (signals) and `perps/strategy_crowding.py` (test). If a rule here and
the code disagree, the run does not count.

The idea, as Alfredo approved it: when funding on Binance's BTC or ETH perp is extreme, one
side is crowded. Bet against it: short after very high funding, long after very low funding.

## What published work says

- [Extreme Perpetual Futures Funding and Subsequent Bitcoin Returns (AIJMR, July-August 2026)](https://www.aijmr.com/papers/2026/4/1493.pdf), Binance BTC, September 2019 to 10 August 2026. After funding in the lowest tenth of the past 180 days, BTC rose 0.51% on average over the next 24 hours. After the highest tenth it also rose, 0.09%, which is not different from zero. No costs, no trading rule.
- [BIS Working Paper 1087, Crypto carry](https://www.bis.org/publ/work1087.pdf): a wide gap between futures and spot, the same crowding that raises funding, predicts later price crashes.
- [Presto Research (2024)](https://prestolabs.io/research/can-funding-rate-predict-price-change): funding moves with price in the same week, and says nothing about the next one.
- [funding-rate-alpha](https://github.com/OctopusTakopi/funding-rate-alpha), 791 Binance perps, 2020 to mid-2026: a coin's funding against its own past predicts nothing. Since 2024, high funding goes with further gains, not losses.

So there is support for buying after very low funding, and little for selling after very high funding.

## Rules tried: 2

Both trade BTC and ETH with half the account each, long, short or flat, never resized while
the side is unchanged, no stop, no leverage. The rank of a value is the share of past values below it, counting
ties as half, against earlier values only. High is a rank of 0.90 or more, low is 0.10 or less.

**D. Day after, the published windows.** At each 8-hour funding time, rank the rate against the past
180 days (at least 300 rates). High: short for 24 hours. Low: long for 24 hours. A newer extreme
replaces the older one and restarts the 24 hours.

**W. Week of crowding, slower and cheaper to trade.** At each funding time, average the last 21 rates (7
days) and rank it against the same averages over the past 365 days. High: go short. Low: go long. Hold
until the rank is back at 0.50 or past it.

The numbers in D are the paper's. The 7 days, 365 days and 0.50 in W are my choices, made in
advance. No other values will be tried.

## Timing

Orders go in one hour after the funding time, at the next hourly candle's open, so the rate is
certainly known. Trading at the funding time itself is shown and does not decide.

## Data

Binance hourly prices and funding from 2020-01, ending 2026-11-30, the last funding file in the archive.
D starts in April 2020 and W in January 2021.

## Costs

Taker fee 12 bp a side, Kalshi's 90th-percentile spread (BTC 2.13 bp, ETH 1.82 bp), about 26 bp a
round trip. $10,000 account, cash earns nothing.

**Funding is zero in the case that decides.** Binance's funding is only the signal. This rule is by
design on the side that receives it, so counting it would add income a Kalshi position may never
get. Results with Binance's funding, and with every position paying a bad Kalshi day's funding
every day, are shown and do not decide.

## Order of testing

1. **Cost check, before 2024.** Price gains must be at least twice the trading costs. If not, stop.
2. **2024 and 2025.** If the net return is not above zero, stop.
3. **2026**, opened once, for the rules still alive.
4. **Kalshi window, information only.** After the verdicts, both rules on Kalshi's own quotes and funding since 2026-06-03, next to Binance over the same days. It decides nothing.

## Pass mark, all required

1. Net return above zero in 2024-2025 and in 2026.
2. The 95% range of the yearly mean return for 2024-2026 is above zero (whole weeks resampled).
3. Allowing for 2 tries: the chance that the best of 2 rules with no edge does this well is below 5%, for 2024-2026.
4. Net return for 2024-2026 still above zero at 1.5 times the costs.
5. Still above zero without the best month, and with BTC alone and ETH alone.

Shown, not part of the pass mark: the long side and the short side alone, holding both coins, and the same
trades with random direction (200 draws).

## Known limits, stated in advance

- **Only 11 August to 30 November 2026 comes after the paper.** Its sample covers all the rest, so for D's long BTC side 2024-2025 is not a blind test. The size of the paper's effect was known to me before I wrote this. No return of either rule was computed on any period.
- Crypto prices for 2024-2026 were opened before for the trend rules, not for this one.
- More than 30 versions of other ideas have been tried in this project. Item 3 allows only for the two here, so a pass would be a reason to follow the rule on new data, not to trade it.
- BTC and ETH move together, so they are close to one bet, not two.
