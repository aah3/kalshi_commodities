# Gold gap snapback. Frozen rule

Written and committed on 2026-12-26, before any gap, signal or result was looked at. Code:
`perps/gap.py` (rule) and `perps/strategy_gap.py` (test). If a rule here and the code
disagree, the run does not count.

This idea came from Claude, not from a paper, and nothing published supports these
numbers. Each was set from costs or taken from the brief, never from the gap data.

## Rule tried: 1, on one market

When Kalshi's gold perp drifts away from Binance's, trade Kalshi toward Binance. The
trade is on Kalshi only. Binance is the reference, so the gap can also close by Binance
moving, and then the trade earns nothing.

- **Gap:** Kalshi's mid over Binance XAUUSDT's last price, in bp, at the close of each minute.
- **Normal gap:** the median gap over the past 24 hours, current minute included. Needs at least 12 hours of minutes. This absorbs the slow part: funding, and USDT against the dollar.
- **Drift:** the gap less the normal gap.
- **Enter** when the drift is at least **8.2 bp** either way: buy Kalshi when it is low, sell when it is high. Position: the whole account, no leverage.
- **Leave** when the drift is back to zero or past it, or after **60 minutes**.
- After leaving on time, no new trade until the drift has touched zero.
- No reading on minutes where either price is missing. An open trade waits through a closure.
- Trade at the open of the next one-minute candle: buy at the ask, sell at the bid.

Where the numbers come from: 8.2 bp is twice the dearest usual round trip (below), so a
gap that closes fully in Kalshi's price would pay twice its cost. 60 minutes is the brief's
holding time for the Sunday oil trade. 24 hours is one funding cycle.

## Costs

- Taker fee of the lowest FCM tier, 0.72 bp a side.
- Kalshi's own bid and ask at that minute.
- Slippage 0.36 bp a side: what $10,000 cost beyond half the spread in the four books saved on 2026-12-26.
- Actual Kalshi funding, for trades open at 10:00 AM ET.
- For the 8.2 bp only: the 90th-percentile spread, 1.96 bp. Round trip 1.96 + 1.44 + 0.72 = 4.12. That spread was measured on the same months, a small use of hindsight.
- Kalshi's interest is left out. It is earned whether or not there is a trade.

## What the result can and cannot be

Kalshi gold began on 2026-09-10, so there is no separate test period, and Binance's
longer history cannot help because the gap needs both. The whole window is used once.
**It cannot pass. It can only fail, or earn the same rule on new data.**

It **fails** if any of these is true:

1. Cost check: the average price gain per trade, before costs, is under twice the average cost per trade.
2. Net return is zero or less.
3. The 95% range of the mean daily return includes zero (whole weeks resampled).
4. Net return is zero or less at 1.5 times the costs, or without its best month, or with every order one minute later.

With fewer than 30 trades it is "too few to judge", which is not a pass.

The later-order test matters because the two exchanges' clocks and a stale quote can
make a gap that nobody could have traded.

Shown for comparison: doing nothing, holding gold, and the same trades with a coin-flip
side. Shown for information, deciding nothing: results by month, weekend against weekday,
and how much of the gap closed by Kalshi moving against Binance moving. None of these
counts as a variant.
