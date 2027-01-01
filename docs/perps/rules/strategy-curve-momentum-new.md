# Curve momentum on eight new markets. Frozen rule

Written and committed on January 1, 2027, before any price of these markets was bought. Approved by Alfredo that day.
Code: `perps/metals_momentum.py`, which calls the earlier code. If this page and the code disagree, the run does not count.

**Why again.** The [first test](strategy-curve-momentum.md) was a near miss on 13 energy and farm markets: +213%, Sharpe 0.55, 97.5% range -0.08 to 1.20.
Markets that had no part in it are a fair second look. The old result is not reopened and its verdict stands.

## Rule: reading A, unchanged

Each month end, score every market by the first contract's 12-month return less the second's. Buy the better half, sell the worse half, equal dollars, two
times the account in all. Fill at the next settlement. With eight markets that is four against four, as before. **One reading.**

**Markets:** gold, silver, copper, platinum, palladium, feeder cattle, oats, rough rice. They are the CME markets not yet used that have prices from 2010.

**Two choices these markets force, made before seeing a price:**

- **Contracts:** only the delivery months that trade actively: gold G J M Q V Z; silver and copper H K N U Z; platinum F J N V; palladium H M U Z;
  feeder cattle all eight; oats H K N U Z; rice F H K N U X. The months in between settle but barely trade.
- **Costs each way,** $2.50 a contract plus: gold $0.10, silver $0.005, copper $0.0005 (one tick each); platinum $0.50, palladium $3.00,
  feeder cattle 0.10 cents, oats 1 cent, rice $0.02 (several ticks, because these are thin). The thin-market figures are judgment, not measured.

## Pass, both required

July 2011 to December 2023, after costs: yearly Sharpe with a **95% range above zero** (one reading; whole quarters resampled), and above zero at double costs.
Otherwise stop. If it passes, 2024 to 2026 is bought (about $0.44) and opened once: above zero after costs, also without its best month.

Shown, not judged: before costs, before and after February 2014, ranking on momentum or curve slope alone, metals alone, each market left out, 200 random
rankings, buy and hold, each year, and all 21 markets in one ranking as in the paper. That last one contains the 13 markets already seen, so it cannot count as a pass.

## How much can this test tell us?

- It needs a Sharpe of about 0.57. If the true figure is 0.4, it passes about 3 times in 10. **A failure would not show there is no edge; a pass would be real news.**
- Gold and silver curves mostly follow interest rates, so they may carry little signal.
- On 40 sets of made-up random prices the average Sharpe was 0.00 and none passed. A planted edge was found.
- It trades regular futures. Kalshi's perps have no second contract.

**No other look-back, split, weighting or market list will be tried.**
