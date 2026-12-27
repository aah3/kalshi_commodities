# Pairs trading by cointegration and copula. Frozen rule

Written and committed on 2026-12-27, before any strategy result was seen. Code: `perps/pairs.py`
(signals) and `perps/strategy_pairs.py` (test). If a rule here and the code disagree, the run does not count.

## Question

Alfredo asked whether a mean-reversion pairs strategy works when the spread is modelled by
cointegration or by a copula, on pairs such as gold and silver or Brent and WTI. The earlier
gold-silver test used a plain price ratio with a fixed one-to-one hedge. These two methods differ in what they add:

- **Cointegration** estimates how many dollars of one market hedge a dollar of the other, and trades only when a statistical test says the two are tied together.
- **A copula** describes how the two daily returns move together, tails included, and measures how unusual each day's pair of returns is. It does not assume a straight-line link.

## What published work says

[Rad, Low and Faff (2016)](https://randlow.github.io/2016_QF_PairsTrading.pdf) compare both on US shares, 1962 to
2014. After costs, cointegration made 0.33% a month and the copula 0.05%, and returns fell over time.
[A later study](https://arxiv.org/pdf/2010.01157) of US shares to 2020 found that the usual settings no longer beat the market.
Their settings are used here as they are. None is chosen by me and no other value will be tried.

## Rules tried: 2, on 3 sets of pairs, giving 6 readings

Every month a new book learns from the past 12 calendar months and trades for the next 6, so six books
run at once with a sixth of the money each. Prices are chained returns of what is actually held, so a gap that closes is a profit.

**I. Cointegration.**

- Fit log(first) = level + hedge x log(second) on the 12 months. Trade the book only if the Engle-Granger test gives p below 5% and the hedge is positive.
- Gap: today's distance from that line, in standard deviations of the 12 months.
- At 2 or more, sell the first and buy the second; at -2 or less, the reverse. Close when the gap reaches zero or the 6 months end.
- Money is split between the legs 1 to hedge, one dollar in the two together.

**U. Copula.**

- Fit each market's daily returns (normal, logistic, extreme value or generalised extreme value) and then the copula (Student t, Clayton, Gumbel, or the last two rotated), each time by the lowest AIC.
- Each day, the chance of a return this low in one market given the other's return, less 0.5. Add these up from the start of the 6 months, one sum for each market.
- When one sum is above 0.5 and the other below -0.5, sell the first of these and buy the other. Close when both are back at zero or beyond on the same day, or when the 6 months end.
- Equal dollars in each leg.

There is no stop. An unchanged position is not resized.

| Reading | Pairs |
|---|---|
| WTI-Brent | WTI, Brent |
| Gold-silver | gold, silver |
| All five | those two, gasoline-WTI, diesel-WTI, Bitcoin-Ether; money split evenly over the pairs running |

Each pair alone is shown inside "all five" and decides nothing.

## Data and costs

- Energy: dated futures from Databento, 2010 to 2026, the contract after the nearest, rolled monthly as in strategy 3. Trades at the next day's settlement.
- Metals: funds GLD and SLV less Treasury bills, from 2006. Trades at the next open.
- Crypto: Binance perps with Binance's funding, from 2020. Trades at the next hour's open after 21:00 UTC.
- Lowest-tier taker fee a side: energy 2.4 bp, metals 0.72, crypto 12, plus Kalshi's 90th-percentile spread. Futures rolls pay both legs. A perp has no roll, so results without roll costs are shown too; they do not decide.
- $10,000 account, Kalshi's maintenance margin, cash earns nothing.

## Order of testing

1. **Cost check, before 2024.** Price gains at least twice the trading costs. If not, stop.
2. **2024 and 2025.** If the net return is not above zero, stop.
3. **2026**, opened once, for readings still alive.

## Pass mark, all required

1. Net return above zero in 2024-2025 and in 2026.
2. The 95% range of the yearly mean return for 2024-2026 is above zero (whole weeks resampled).
3. The chance that the best of 6 rules with no edge does this well is below 5%, for 2024-2026.
4. Net return for 2024-2026 above zero at 1.5 times the costs, and without the best month.
5. Also above zero without the best trade (single pairs), or with any one pair left out (all five).

Shown, not part of the mark: before costs, stressed funding, and the same trades with random direction (200 draws).

## Known limits, stated in advance

- **Gold-silver in 2024-2026 is not a clean check.** The earlier pairs rule was already tested there, and its gain came from one day, 30 January 2026, when silver fell 29%. A gold-silver pass needs new data before it counts. It is one of the five in the set, so the same caution applies there.
- I know the broad history of these pairs: WTI broke away from Brent in 2011, and the gold-silver ratio spiked in 2020 and 2025. No return of either rule was computed on any period.
- One year of daily prices is a weak test for cointegration, and about 1 in 20 unrelated pairs passes it. That is the published setting.
- Fund closes and the futures' settlements come before the 21:00 UTC decision time, so no signal uses a later price.
- Kalshi's funding on energy did not match the futures curve in December 2026, so a pass on dated futures would still need checking on Kalshi.

# Addendum: rule Q, frozen after the first six readings and before any result of its own

Added on 2026-12-27, once rules I and U had been run before 2024 (0 of 6 alive) and gold-silver by cointegration had been opened for 2024-2025.
It is a new try, so the count goes from 6 to 8.

**Why.** Rules I and U read chained returns, meaning the profit of holding and rolling. A check of prices to 2023, with no trading
result in it, found that WTI and Brent are not tied together on chained returns (p = 0.49), but are on the prices actually quoted
(p below 0.001, with gaps halving in about 30 days). Gasoline-WTI and diesel-WTI are too (p = 0.001 and 0.013). The link people talk about is
in quoted prices, and one year is too short to detect it: only 11% of one-year windows pass for WTI and Brent. The first test did
not give the idea its best form.

**Q. Cointegration on quoted prices.** Rule I with two changes and nothing else:

- The gap is measured on the settlement of the contract held, not on chained returns. Profit is still counted on what is held, with its rolls.
- Each book learns from all prices since July 2010, at least 36 months, in place of 12 months.

Test level, 2 standard deviations, close at zero, six-month books, sizes and costs are unchanged.

| Reading | Pairs |
|---|---|
| WTI-Brent | WTI, Brent |
| Three energy | WTI-Brent, gasoline-WTI, diesel-WTI |

Metals funds have no curve, so rule Q would read the same prices as rule I there. Stages and pass mark are as above, with 8 tries in place of 6.

**What is not blind.** I chose this knowing the link holds on quoted prices to 2023, so results before 2024 flatter it. 2024-2026 is unopened for
these pairs under every rule here. **No further version will be tried.**
