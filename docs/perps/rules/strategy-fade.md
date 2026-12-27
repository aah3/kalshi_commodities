# Betting against the first move after scheduled news. Frozen rule

Written and committed on 2026-12-27, before any 2024-2026 return after scheduled news was computed for
the rules below. Code: `perps/strategy_fade.py`, on top of `perps/events.py`. If a rule here
and the code disagree, the run does not count.

## Where the idea comes from

From this project's own data, not from a paper. Following the first reaction lost in all seven scheduled-news
readings before 2024 ([strategy-events.md](strategy-events.md)). **The years before 2024 therefore chose
this rule and are no evidence for it.** Only 2024-2026 counts.

## The rule

The exact mirror of rules F and I in `strategy-events.md`: same events (Fed, CPI, jobs, consumer
confidence), same first reaction, same threshold of one standard deviation, same entry, exit, hold and size. Only the side
is turned round. Nothing was re-tuned. No other hold, threshold, event or market will be tried.

| Reading | Before 2024: gain, bp a trade | Cost, bp | Needed | |
|---|---|---|---|---|
| Five days, energy | 66 | 12 | 23 | Goes on |
| Five days, metals | 26 | 4 | 9 | Goes on |
| Five days, crypto | 167 | 26 | 52 | Goes on |
| Same day, WTI | 21 | 8 | 17 | Goes on |
| Same day, gold | 8 | 3 | 7 | Goes on |
| Same day, crypto | 32 | 26 | 52 | Stops: under twice the cost |

**6 tries, 5 opened.** The laggard rule is not a bet on the first move, so it has no mirror here.

## Costs

As before: taker fee, Kalshi's 90th-percentile spread on both sides, zero funding in the main case, stressed
funding shown. WTI same-day needs minute quotes for 2024-2026 that must be bought first; it is a try either way.

## Order and pass mark

1. **2024 and 2025.** If the net return is not above zero, stop.
2. **2026**, opened once, for readings still alive.

To pass, all of these:

1. Net return above zero in 2024-2025 and in 2026.
2. The 95% range of the average net result a trade, 2024-2026, is above zero (whole weeks resampled).
3. Net return for 2024-2026 above zero at 1.5 times the costs, without the best month, and without the best market where there is more than one.
4. The average gross gain beats 95% of random sets of ordinary days in the same years, traded by the same rule.
5. The chance that the best of 6 readings would do this well with no edge is under 5%.
6. At least 30 trades in 2024-2026.

A pass is provisional: funds, Binance and dated futures stand in for Kalshi's perps. It would lead to a proposal
for a no-orders recorder and nothing more.

## What is not blind

- An earlier test showed gold's average move on Fed and CPI days in 2024-2025 (-9 and +15 bp), and on six news days from September to December 2026 (-102 bp). Not what followed the first move.
- I know from repository notes that oil trended hard after the February 2026 Iran shock. That would hurt this rule in energy in spring 2026.
- Three years hold about 45 events a year. Before 2024 the energy average had a range about 110 bp wide on 511 trades, so with roughly 100 trades only a large edge can clear the pass mark.
