# Hedged funding on energy. Frozen rule

Written and committed on 2026-12-27, before any result of it was seen. Code:
`perps/energy_hedge.py` (rule) and `perps/strategy_energy_hedge.py` (test). If a rule here
and the code disagree, the run does not count.

## Where the idea came from, and what that spoils

A long Kalshi perp fell behind dated futures in December 2026 by 12.6 bp a day in gas (from
27 November) and 8.7 bp in Brent (from 1 December). A short perp with a futures hedge would
have collected that. Those days gave the idea, so they cannot confirm it. The clean days are:

- **WTI, 15 October to 18 December.** Never compared before. This is the main check.
- Brent, 17 to 30 November, and gas, 17 to 25 November. Too short to judge alone.

## The trade

Short the perp. Hold the same number of barrels or MMBtu in the two futures months that
Kalshi's index blends, in the index's own proportions. The filings give the share of the
nearer month as (days to the later expiry - 30) / (days between the two expiries).

- **When:** each trading day at 14:30 ET, when futures settle and just after funding is paid.
  Days that settle early (26, 27 November, 24, 25 December) are skipped.
- **Each day** a slice of the nearer month is swapped for the later one, to stay on the index.
- **Size:** each leg equals the whole account. Both legs are set again after a 10% price move.
- **The test ends** on 23 December, with everything closed.

## Rules tried: 2, on WTI, Brent and gas, so 6 readings

- **A, always.** In from the day after the market's first day.
- **B, when it pays.** Strategy 2's entry and exit, unchanged: enter when the past 14 days'
  average daily gain, times 30, covers getting in and out; leave when the average is below zero.
  The gain is funding plus the slide along the futures curve, both known at the time.

## Costs

- Perp: 2.4 bp a side and Kalshi's own bid and ask in that minute.
- Futures: $10,000 is far below one full-size contract, so WTI and gas use the 100-barrel and
  1,000-MMBtu sizes. Fees a side: $0.87, $0.97 and $2.37 (Brent), which is the exchange
  fee listed by Interactive Brokers plus $0.25 or $0.85 commission; the commission is from memory.
- Futures bid-ask gap, assumed: $0.02 WTI, $0.03 Brent, $0.002 gas.
- Contracts are treated as divisible. Real ones are not, and the smallest Brent one is 1,000 barrels.
- Interest: the whole account gives up the 13-week bill rate. Half sits on Kalshi and earns the
  rates seen quoted (Alfredo confirmed they are paid); half sits with the broker and earns nothing.

## What the result can and cannot be

There are 10 weeks of WTI and 5 of the others. **It cannot pass. It can only fail or earn a
recheck on later data.** A reading fails if any of these is true:

1. The gain before costs is less than twice the trading costs.
2. Net return above bills is zero or less.
3. The 95% range of its mean includes zero (whole weeks resampled).
4. Net return is zero or less at 1.5 times the costs, or without its best month.

Shown beside it: doing nothing (zero), the trade the other way round, and the clean days alone.

**Two price sources, one rule.** Alfredo approved buying minute quotes (up to $1.25) before any
result was seen. The run on settlements uses the assumed gaps above. The run on quotes prices
both legs in the same minute, with the real bid and offer of the 100-barrel WTI, 1,000-MMBtu
gas and 1,000-barrel Brent contracts. **The quotes decide.** Full-size WTI and gas quotes are
bought too, only to show what a larger account would pay.

## Liquidation check

Gains on one leg cannot pay for losses on the other in time, because the accounts are separate.
Since 2010, how often the contract nearest 30 days rose, within one or two trading days, by more
than the Kalshi half can take, and its largest fall, which the futures half has to pay.

## Change after the first run

The first run on quotes gave no result for WTI and gas, because the small contracts have no usable
price on the last days. A month is now dropped two trading days before its last one. Nothing else changed.
