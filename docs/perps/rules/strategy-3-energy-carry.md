# Strategy 3: energy carry. Frozen rule

Written and committed on 2026-12-26, before the price data was downloaded. Code:
`perps/carry.py` (signals) and `perps/strategy3.py` (test). If a rule here and the
code disagree, the run does not count.

## Rules tried: 2, giving 3 readings

**C. Carry.** On the last trading day of each month, for each market:

- **Two months compared:** the *near* contract is the first with at least 10 trading days left, and the *next* is the one after it.
- **Side:** long if near settles above next, short if below. This is the zero reference point in Koijen, Moskowitz, Pedersen and Vrugt, section 3.7, and the brief's own rule.
- **Contract held:** the *next* contract, so that nothing held expires during the month.
- **Size:** 40% / yearly volatility of the past 60 daily returns of the held series, divided by the number of markets that have a signal. The 40% and 60 days are the same as in strategy 1. At most 2x in all.
- **Trades** at the following trading day's settlement, one day after the decision. Held to the next month.

**G. Gas against its usual slope.** Henry Hub only. Slope is ln(near / next) divided by the
days between their last trading days. Long if it is above its average on the same month-end
in all earlier years, short if below. Needs at least 3 earlier years, so it starts in 2013.
Everything else as in C.

| Reading | Markets |
|---|---|
| C, main three | WTI, Brent, Henry Hub |
| C, all five | The same, plus gasoline and diesel |
| G, gas | Henry Hub |

Rule C on gas alone and on each other market is shown for comparison and decides nothing.

## Data

Databento, CME Globex (GLBX.MDP3), 2010-06-06 to 2026-12-24: daily prices and official
settlements for the first four contract months of CL, BZ, NG, RB and HO. BZ is CME's
cash-settled Brent, not the ICE contract. Returns are built one contract at a time and
each roll is explicit. Settlements are used for signals, fills and marks; daily highs and
lows only for the liquidation check. Databento marks 36 days in this span as degraded;
missing settlements are not filled, and the count is reported.

## Costs

- Taker fee 2.4 bp a side and Kalshi's 90th-percentile spread: WTI 3.7 bp, Brent 6.4, gas 11.4, gasoline 9.7, diesel 17.2.
- Every monthly roll pays both legs. A Kalshi perp would not roll, so this is on the dear side.
- $10,000 account, liquidation at Kalshi's maintenance margin, cash earns nothing.

## Does it carry over to Kalshi?

A perp on a constant one-month index loses the slope and gets it back only through
funding. In December 2026 funding paid 87% of the slope in gas and 25% in Brent
(`tables/funding_vs_curve.csv`). Carry is always on the side that needs that payment:
long when the slope takes, short when it gives. So any unpaid part is a cost.

- **Kalshi case:** each day a position loses the unpaid share of the size of its slope. Unpaid shares: gas 13%, Brent 75%, WTI, gasoline and diesel 75% too, because WTI had 3 days of data and the others none.

## Order of testing

1. **Cost check, before 2024.** Price gains at least twice the trading costs. If not, stop.
2. **2024 and 2025.** If the net return is not above zero, stop.
3. **2026**, opened once, for readings still alive.

## Pass mark, all required

1. Net return above zero in 2024-2025 and in 2026.
2. The 95% range of the yearly mean return for 2024-2026 is above zero (whole weeks resampled).
3. Still above zero for 2024-2026 at 1.5 times the costs, without the best month and, for C, with any one market left out.

A reading that passes 1 to 3 has passed on dated futures only. It counts for Kalshi only
if 2024-2026 is also above zero in the Kalshi case.

Comparisons shown: doing nothing, buy and hold at the same risk, and the same rule with
random direction (200 draws).

## Known limits, stated in advance

- The paper's commodity sample ends in September 2012, so nearly all of this data is after it.
- Prices to December 2026 were seen in other tests in this repository (trend, gasoline, oil volatility), though not the slope. One month of December 2026 slopes was seen in the funding check.
- Three to five related markets are far fewer than the paper's basket. The paper's Sharpe ratio for timing commodities on the zero reference was 0.40, which three years of data cannot tell from zero. A fail means "not shown to work".

## Notes added after the data arrived, before any result

- 0 held days had no settlement. One stray Sunday row in crude (2014-02-23) is dropped.
- Brent moved its expiry from mid-month to month-end in January 2016. The contract held that month settled for good on the decision day, so it ends at that settlement and the new one is taken a day later. The rule is unchanged.
