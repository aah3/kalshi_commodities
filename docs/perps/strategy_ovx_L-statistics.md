# OVX level, long or short: statistics

![Cumulative P&L](charts/strategy_ovx_L.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Oil, daily | Oil, weekly | Oil, monthly | Energy, daily | Energy, weekly | Energy, monthly |
|---|---|---|---|---|---|---|
| From | 2008-05-08 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| To | 2023-12-29 | 2025-12-31 | 2025-12-31 | 2025-12-31 | 2025-12-31 | 2025-12-31 |
| Net P&L on $10,000 | $2,796 | -$5,134 | -$4,596 | -$2,673 | -$4,633 | -$3,114 |
| Total return | 28.0% | -51.3% | -46.0% | -26.7% | -46.3% | -31.1% |
| Return a year | 1.6% | -30.2% | -26.4% | -14.4% | -26.7% | -17.0% |
| Volatility a year | 40.9% | 42.2% | 44.6% | 34.6% | 33.6% | 34.9% |
| Sharpe | 0.24 | -0.64 | -0.47 | -0.28 | -0.76 | -0.36 |
| Sharpe, low end of 95% range | -0.27 | -1.90 | -1.90 | -1.66 | -2.02 | -1.76 |
| Sharpe, high end of 95% range | 0.77 | 0.70 | 0.91 | 1.17 | 0.55 | 1.06 |
| Sortino | 0.35 | -0.84 | -0.66 | -0.38 | -1.01 | -0.52 |
| Return / worst fall | 0.02 | -0.47 | -0.43 | -0.35 | -0.48 | -0.35 |
| Worst fall | -81.4% | -63.9% | -60.9% | -41.1% | -55.4% | -49.0% |
| Longest time below a peak | 1,431 days | 635 days | 477 days | 331 days | 630 days | 477 days |
| Worst day | -18.0% | -12.7% | -11.8% | -10.9% | -9.1% | -8.5% |
| 1-in-20 bad day | -3.4% | -3.7% | -3.7% | -3.0% | -3.0% | -3.1% |
| Best month | 66.9% | 12.4% | 9.7% | 15.9% | 10.2% | 11.5% |
| Worst month | -30.9% | -26.2% | -30.2% | -19.8% | -22.5% | -23.8% |
| Months up | 49% | 46% | 38% | 42% | 42% | 38% |
| Weeks up | 53% | 48% | 45% | 50% | 46% | 46% |
| Skew of daily returns | 0.06 | -0.63 | 0.30 | -0.26 | -0.27 | 0.37 |
| Time in the market | 100% | 100% | 100% | 100% | 100% | 100% |
| Turnover a year, x account | 44.4 | 34.5 | 9.7 | 79.1 | 30.8 | 8.7 |
| Fees and spread a year | 2.2% | 1.7% | 0.5% | 4.8% | 1.9% | 0.5% |
| Funding received a year | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 483 | 48 | 12 | 228 | 96 | 24 |
| Winning trades | 45% | 33% | 42% | 49% | 36% | 46% |
| Average win, bp | 478 | 358 | 360 | 330 | 503 | 628 |
| Average loss, bp | -371 | -415 | -1,061 | -339 | -528 | -1,150 |
| Profit factor | 1.02 | 0.35 | 0.23 | 0.83 | 0.40 | 0.38 |
| Median days held | 5.0 | 14.0 | 121.5 | 5.0 | 14.0 | 121.5 |
