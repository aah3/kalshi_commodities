# Hedged funding on silver. Frozen rule

Written and committed on January 1, 2027, to be judged once on May 27, 2027, together with the gold recheck.
Code: `perps/strategy_silver_hedge.py` and `perps/hedged.py`. If this page and the code disagree, the run does not count.

## The trade: strategy 2, unchanged, on silver

Short the silver perp and hold the same dollars of a fund that owns silver. One rule, one reading.
Entry, exit, re-set and time of day are those of [strategy 2](strategy-2-hedged-funding.md):

- Each US trading day at 14:30 ET, both legs together.
- **Enter** when the past 14 days' average daily funding, times 30, is at least 7.5 bp. **Leave** when that average is below zero.
- **Re-set** both legs once the perp has moved 10%.

| | Choice for silver | Why |
|---|---|---|
| Fund | SIVR | The cheaper of the two large silver trusts |
| Fund spread | 2.6 bp | One cent on about $39 |
| Perp costs | 0.72 bp a side, and Kalshi's own bid and ask in that minute | Lowest fee tier |
| Cost hurdle | 7.5 bp | Both fees (1.4), Kalshi's 90th-percentile silver spread since September (3.4) and the fund's (2.6) |
| Collateral on Kalshi | 50% of the short | As for gold |

**Period:** first decision on January 4, 2027, last complete trading day before the run at the end. Earlier funding only feeds the 14-day average.

**Interest:** the account gives up the 13-week bill rate. Kalshi pays its real rate on the collateral, 3.65% now (Alfredo's account earns it). A
new rate counts from the first day it can be shown; add it to `SEEN_INTEREST`. The temporary 7% offer is left out.

## Fails if any of these is true

1. Funding received is less than twice the trading costs.
2. Net return above bills is zero or less.
3. The 95% range of its mean includes zero (whole weeks resampled).
4. Net is zero or less at 1.5 times the costs, or without its best month.
5. The short was liquidated.

Shown, not judged: the case with no interest from Kalshi. A pass earns a no-orders recorder, if Alfredo says yes, and nothing more.

## What was known when this was written

- Silver longs paid about 2 bp a day up to December 2026, against 2.6 in gold. No net result for silver has been computed.
- Gold and silver funding may move together, so a pass in both is weaker than two separate passes. With gold this makes two tries on that day.
- **Liquidation:** the collateral survives a 37% rise, or 24% after a 10% drift. In 5,200 windows since 2006 SLV never rose more than 23.7% within two
  trading days (September 2008). That is close to the limit, so the margin is thin after a drift.
- Nobody should compute silver funding, basis or profit after December 2026 before May 27. The code refuses to.
