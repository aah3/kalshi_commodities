# Curve momentum: have nearby futures been beating the next ones? Rule, before any return was computed

Written and frozen 2026-12-29. Claude's idea, approved by Alfredo. Code: `perps/curve_momentum.py`, `perps/strategy_curve_momentum.py`. If this page and the code disagree, the run does not count.

**Source.** Boons and Prado, "Basis-Momentum", Journal of Finance 74(1), 2019. Definitions were read from the
[conference draft](https://conference.nber.org/conf_papers/f89296/f89296.pdf), through a reading tool that summarizes the page, not from the printed article.
On 21 commodities, 1960 to February 2014, before costs, the paper reports 18.4% a year (Sharpe 0.92) for nearby contracts and 4.1% (Sharpe 0.88) for nearby against next.

**Idea.** When demand to hold the nearest contract outruns what traders can supply, it beats the next contract. The paper finds that this carries on for a while.

## Rule

- **Markets:** the 13 of the supply gap test. WTI, Brent, gasoline, diesel, gas; corn, Chicago and Kansas wheat, soybeans, meal, soybean oil; cattle, hogs.
- **Contracts:** at each month end, *first* is the earliest contract whose last trading day falls after the coming month. *Second* is the next one listed. Both are held one month.
- **Signal:** the first contract's return over the past 12 months, compounded month by month, less the second's. The latest month is included.
- **Rank** the markets each month end. Buy the four highest, sell the four lowest, equal dollars in each. At least nine markets must have a score.
- **Fill** at the next session's settlement. The paper trades at the month-end price itself, which cannot be done.
- **Size:** two times the account in all, longs and shorts together. In reading B that covers all four legs.
- **Costs:** one tick and $2.50 a contract each way on every leg, rolls included. Fractions of a contract are allowed.

**Two readings,** both main results of the paper:

- **A, nearby contracts:** buy or sell the first contract.
- **B, nearby against next contract:** buy the first and sell the second in the top four; the reverse in the bottom four.

## Pass, all required

1. **July 2011 to December 2023:** yearly Sharpe of monthly returns after costs with a 97.5% range above zero (two readings; whole quarters resampled), and above zero at double costs. Otherwise stop, and 2024 on stays closed.
2. **2024 to 2026, opened once:** above zero after costs, also without its best month.

Shown beside it, not judged: before costs, before and after February 2014 (the paper's last month), energy and farm apart, ranking on momentum alone and on curve slope alone, 200 random rankings, buy and hold, each year, the statistics table and cumulative chart.

## What was known when this was frozen

- No curve momentum score or return had been computed on real prices, only which contracts exist.
- On these markets and years, following curve slope plus three-month momentum lost 58% (supply gap test). Curve momentum is related to both, so that is a weak warning.
- A later working paper, as [summarized by Alpha Architect](https://alphaarchitect.com/commodity-basis-momentum-positive-signals/), finds the effect weaker since 2010. Its version that only buys is not tested here.
- On 24 sets of made-up random prices, neither reading ever looked like an edge. A planted edge was found.

## How much can this test tell us?

- It needs a Sharpe of about 0.63 over these 12.5 years. A true 0.9, as published, would clear mark 1 about four times in five. A true 0.3 would about one time in eight. So a failure rules out the published size more than it rules out any edge.
- 13 markets, not 21. The paper's metals and softs are missing, and the four oil markets move together. Kansas wheat joins in December 2014.
- Kalshi lists the energy markets only, and as perps without a second contract. Reading B could only be traded in regular futures.

**No other look-back, number of markets, weighting or buy-only version will be tried to rescue a result.**
