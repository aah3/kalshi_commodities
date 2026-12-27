# Silver reversal with resting orders. Frozen rule

Written and committed on 2026-12-27, before any trade was simulated, before Binance's silver
minutes were opened and before any trade record was set against the signal. Code: `perps/resting.py` (rule and
fills) and `perps/strategy_silver_resting.py` (test). If a rule here and the code disagree,
the run does not count.

The idea comes from our own [reversal study](study-reversal.md): on Kalshi, betting against
large 15-minute silver moves gained 3.4 bp before costs and cost 3.3 bp with market orders.
Resting orders pay 0.12 bp a side instead of 0.72 and do not pay the spread. The danger is
that they fill mostly when the price keeps going against them.

## Rule tried: 1, on one market

- **Signal:** as in the study. At each minute close, the move of Kalshi's mid over the past 15 minutes, each minute scaled by its trailing volatility (half-life one day) and cut off at 5. A move over 2 standard deviations is large.
- **Entry:** when flat, bet against a large move. Rest one order for the whole account, no leverage, at the best bid (to buy) or best ask (to sell) of that minute close. Cancel what is left after **5 minutes**.
- **Exit:** from **15 minutes** after the signal, rest at the best ask (to sell) or best bid (to buy), moved to the new best price at each minute close. After 5 more minutes, close what is left with a market order.
- One position at a time. After an order that did not fill, the next minute close can signal again.
- No orders on minutes with no usable quote; a forced exit waits for the next one.

The 5 minutes were picked as a third of the horizon, not from data. No other values will be tried.

## Fills, the part that matters most

Fills come from Kalshi's public record of every trade, which gives the time, price, size and which side crossed.

- **Strict, used for every verdict:** a resting buy fills only when a seller crosses at a price strictly **below** it, and only for the size traded there. A sale mirrors this. A trade at our exact price does not count, because we don't know our place in the queue. Trades from the moment of the decision count, with no allowance for our delay, since those are the unfavorable ones.
- **Best case, information only:** trades at our price count too, as if we were always first in the queue.
- **Market orders, information only:** the same signals, crossing the spread both ways.

We cannot see what our own order would have changed: others may quote around it, and it can be picked off faster than a one-minute rule reacts.

## Costs

- Maker fee 0.12 bp a side, taker fee 0.72 bp for forced exits (lowest FCM tier, CFTC filing in [the notes](../README.md)).
- Forced exits cross Kalshi's own spread, plus slippage of 0.91 bp: what $10,000 cost beyond half the spread in the four silver books saved on 2026-12-26.
- Actual Kalshi funding for positions open at 10:00 AM ET. Kalshi's interest is left out.

## Three steps

**A. Is the reversal real? Binance XAGUSDT minutes, January 2026 to 2026-09-10 14:00 UTC, never opened before.**
One number: the share of a 15-minute move given back over the next 15, one minute skipped. It holds if the
chance from luck (1,000 random sign flips, two-sided) is under 5%, the share is positive, it is positive in both halves, and
large moves gain on average before costs.

**B. Do resting orders keep the gain? Kalshi, 2026-09-10 to 2026-12-26 02:12 UTC.** The signal was found on these minutes, so this step
**cannot pass**. It can only fail, or earn step C. It fails if any of these is true, with strict fills:

1. Cost check: the average gain per trade between fill prices is under twice the average cost per trade (fees, plus the spread and slippage of forced exits).
2. Net return is zero or less.
3. The 95% range of the mean daily return includes zero (whole weeks resampled).
4. Net return is zero or less at 1.5 times the costs, or without its best month, or with every signal acted on one minute later.

**C. The verdict: Kalshi, 2026-12-28 to 2027-03-29 (13 weeks), untouched.** Only if A and B both hold. Same rule, same checks, and at least 30 trades. Until then nothing after 2026-12-26 is set against the signal.

If A or B fails, the idea is dropped and C is not run. Both A and B are run whatever the other shows, because how often and when resting orders fill is useful for any later idea.

Shown for information, deciding nothing: share of orders filled, how the price moved after signals that filled and those that did not, results by month, weekday
against weekend, long against short. None of these counts as a variant.
