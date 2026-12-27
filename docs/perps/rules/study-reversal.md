# Where do commodities mean-revert? Design, fixed before any result

A measurement, not a trading strategy. Alfredo's question of 2026-12-27: is there any
frequency at which we observe mean reversion?

## What is measured

For a horizon h, compare the move over the past h with the move over the next h. The
**share given back** is minus their correlation: +0.10 means about a tenth of a move is
undone over the next stretch of the same length, a negative number means moves continue. Overlapping
windows are used. Each bar's return is first divided by its trailing volatility and cut
off at 5 of those units, so one crisis cannot decide the answer.

## Data and horizons

| Set | Markets | Period | Horizons |
|---|---|---|---|
| Daily | dated futures WTI, Brent, gas, gasoline, diesel (2010 on); funds GLD, SLV, PPLT, PALL, CPER (2019 on); Binance BTC, ETH, SOL, XRP (2020 on) | to 2023 | 1, 2, 3, 5, 10, 21, 42, 63, 126, 252 trading days; at least 8 separate stretches needed |
| Hourly | Binance perps, 4 crypto (2020 to 2023) and 8 commodities (2026, weekends left out) | as listed | 1, 2, 4, 8, 12, 24, 48, 72, 120 hours |
| Kalshi minutes | middle of Kalshi's own bid and ask; markets with 4 weeks or more | 2026 | 1, 2, 5, 10, 15, 30, 60, 120, 240, 480, 1440 minutes |
| Futures minutes | middle of bid and ask, WTI 9:55-11:05 AM and 3:25-4:05 PM ET, gas Thursdays 9:00-11:05 AM | 2010 to 2023 | 1, 2, 5, 10, 15, 30 minutes |

Futures returns are chained inside one contract, so rolls add nothing. Quote midpoints
have no bid-ask bounce; for the other sets the same number is also shown with one bar
skipped between the two moves. Daily prices after 2023 are not opened: they are kept
for a fair check of anything found here. Spot prices of WTI, Brent and gas (to 2023, horizons to
756 days) are shown beside the futures to explain, and are not counted, because nobody can trade them at a perp's cost.

## Luck

The no-pattern case is made by flipping the sign of each bar's return at random, the same
flip for every market at the same moment. That keeps volatility clusters and the links
between markets and removes any memory in direction. Inside a set, each number is
compared with the most extreme one found anywhere in that set, group averages
(energy, metals, crypto) included. The result is multiplied by 4 for the four sets.

A horizon counts as **observed reversal** if that chance is under 5%, the number has the
same sign in both halves of its period, and it survives skipping a bar.

## Money

The same table shows the average gain, in basis points, of betting against the past move for the
next h, entered one bar later (at the same close for daily). Costs are a round trip at the lowest fee tier:
two taker fees plus Kalshi's 90th-percentile spread, or for Kalshi minutes the spread quoted at that moment. Funding is left out, which
flatters long horizons. It is shown for all moves and for large ones, over 2 trailing
standard deviations. A horizon is **worth a rule** only if it is an observed reversal and
the gain covers the costs. Any rule goes to Alfredo first and gets its own frozen test.
