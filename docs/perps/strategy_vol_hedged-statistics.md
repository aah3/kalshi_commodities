# Selling volatility with a daily hedge: statistics

![Cumulative P&L](charts/strategy_vol_hedged.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Hedged straddles, shares | Hedged straddles, shares, crash protection | Highest implied volatility | Dearest against recent moves | Dearest against own normal | Dearest against recent moves, crash protection | For comparison: straddles, no hedge | For comparison: every contract |
|---|---|---|---|---|---|---|---|---|
| From | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-10-04 | 2013-04-05 | 2013-04-05 | 2013-04-05 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | $544 | -$598 | -$51 | $797 | -$168 | -$1,423 | $411 | $226 |
| Total return | 5.4% | -6.0% | -0.5% | 8.0% | -1.7% | -14.2% | 4.1% | 2.3% |
| Return a year | 0.5% | -0.6% | -0.05% | 0.7% | -0.2% | -1.4% | 0.4% | 0.2% |
| Volatility a year | 3.6% | 2.5% | 3.7% | 3.1% | 3.5% | 1.2% | 7.8% | 2.4% |
| Sharpe | 0.16 | -0.22 | 0.01 | 0.25 | -0.03 | -1.17 | 0.09 | 0.10 |
| Sharpe, low end of 95% range | -0.40 | -0.79 | -0.50 | -0.32 | -0.53 | -1.56 | -0.46 | -0.44 |
| Sharpe, high end of 95% range | 0.85 | 0.39 | 0.89 | 1.26 | 0.77 | -0.71 | 0.75 | 0.90 |
| Sortino | 0.19 | -0.27 | 0.01 | 0.27 | -0.03 | -1.24 | 0.11 | 0.11 |
| Return / worst fall | 0.05 | -0.06 | -0.00 | 0.06 | -0.01 | -0.10 | 0.01 | 0.02 |
| Worst fall | -10.5% | -9.3% | -15.9% | -12.0% | -13.1% | -14.4% | -25.3% | -9.9% |
| Longest time below a peak | 1,316 days | 3,920 days | 3,353 days | 2,058 days | 3,353 days | 3,920 days | 2,303 days | 2,072 days |
| Worst day | -4.4% | -1.8% | -8.6% | -6.2% | -6.9% | -2.0% | -8.3% | -4.5% |
| 1-in-20 bad day | -0.03% | -0.05% | -0.00% | 0.00% | 0.00% | -0.02% | -0.1% | -0.01% |
| Best month | 2.6% | 2.2% | 1.6% | 1.3% | 1.5% | 0.4% | 4.7% | 1.2% |
| Worst month | -4.6% | -2.1% | -7.0% | -4.2% | -4.5% | -1.7% | -9.3% | -3.9% |
| Months up | 60% | 53% | 66% | 79% | 63% | 39% | 61% | 57% |
| Weeks up | 61% | 57% | 65% | 74% | 65% | 48% | 59% | 63% |
| Skew of daily returns | -7.25 | -3.46 | -24.88 | -20.66 | -19.04 | -13.24 | -6.34 | -15.85 |
| Time in the market | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 100% |
| Turnover a year, x account | 0.9 | 0.9 | 0.3 | 0.2 | 0.4 | 0.1 | 0.9 | 0.4 |
| Fees and spread a year | 1.1% | 1.5% | 2.2% | 0.9% | 1.6% | 1.7% | 1.2% | 1.5% |
| Gain on the share hedge a year, after its costs | -0.09% | 0.2% | -1.6% | -1.4% | -3.1% | -0.3% | -0.00% | -1.5% |
| Trades opened and closed | 1,672 | 1,651 | 1,674 | 1,674 | 1,596 | 1,638 | 1,672 | 14,432 |
| Winning trades | 62% | 54% | 69% | 81% | 66% | 55% | 57% | 63% |
| Average win, bp | 1,832 | 1,654 | 4,883 | 5,134 | 5,260 | 4,254 | 4,990 | 4,967 |
| Average loss, bp | -2,685 | -2,397 | -9,680 | -16,106 | -9,093 | -11,118 | -6,483 | -6,970 |
| Profit factor | 1.10 | 0.87 | 0.99 | 1.25 | 0.96 | 0.42 | 1.03 | 1.05 |
| Median days held | 28.0 | 28.0 | 28.0 | 28.0 | 28.0 | 28.0 | 28.0 | 28.0 |
