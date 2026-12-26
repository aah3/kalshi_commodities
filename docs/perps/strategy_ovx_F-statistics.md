# OVX level, long or flat: statistics

![Cumulative P&L](charts/strategy_ovx_F.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Oil, daily | Oil, weekly | Oil, monthly | Energy, daily | Energy, weekly | Energy, monthly |
|---|---|---|---|---|---|---|
| From | 2008-05-08 | 2023-12-29 | 2008-05-30 | 2008-05-08 | 2023-12-29 | 2023-12-29 |
| To | 2023-12-29 | 2025-12-31 | 2023-12-29 | 2023-12-29 | 2025-12-31 | 2025-12-31 |
| Net P&L on $10,000 | -$4,040 | -$3,428 | -$788 | -$2,922 | -$3,372 | -$2,633 |
| Total return | -40.4% | -34.3% | -7.9% | -29.2% | -33.7% | -26.3% |
| Return a year | -3.3% | -18.9% | -0.5% | -2.2% | -18.5% | -14.1% |
| Volatility a year | 27.8% | 30.2% | 29.0% | 22.7% | 23.5% | 21.6% |
| Sharpe | 0.02 | -0.54 | 0.13 | 0.02 | -0.76 | -0.60 |
| Sharpe, low end of 95% range | -0.50 | -1.70 | -0.38 | -0.51 | -1.95 | -1.70 |
| Sharpe, high end of 95% range | 0.55 | 0.72 | 0.65 | 0.55 | 0.48 | 0.58 |
| Sortino | 0.03 | -0.70 | 0.18 | 0.02 | -0.98 | -0.80 |
| Return / worst fall | -0.04 | -0.36 | -0.01 | -0.03 | -0.41 | -0.43 |
| Worst fall | -78.0% | -52.3% | -75.6% | -69.0% | -45.4% | -32.7% |
| Longest time below a peak | 4,627 days | 635 days | 5,016 days | 5,182 days | 630 days | 630 days |
| Worst day | -17.9% | -11.8% | -13.8% | -12.8% | -9.0% | -8.5% |
| 1-in-20 bad day | -2.4% | -2.7% | -2.5% | -2.0% | -2.3% | -1.8% |
| Best month | 26.0% | 11.4% | 22.2% | 19.7% | 7.3% | 7.7% |
| Worst month | -30.9% | -25.0% | -30.8% | -22.7% | -18.7% | -23.7% |
| Months up | 39% | 38% | 35% | 38% | 42% | 21% |
| Weeks up | 36% | 30% | 31% | 35% | 30% | 20% |
| Skew of daily returns | -1.02 | -1.07 | -0.35 | -0.72 | -0.98 | -0.55 |
| Time in the market | 58% | 53% | 55% | 58% | 53% | 41% |
| Turnover a year, x account | 21.2 | 18.3 | 4.2 | 20.2 | 16.2 | 4.4 |
| Fees and spread a year | 1.0% | 0.9% | 0.2% | 1.3% | 1.0% | 0.3% |
| Funding received a year | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 241 | 24 | 39 | 489 | 48 | 12 |
| Winning trades | 46% | 25% | 46% | 46% | 31% | 25% |
| Average win, bp | 444 | 530 | 1,089 | 476 | 631 | 206 |
| Average loss, bp | -415 | -390 | -949 | -453 | -574 | -896 |
| Profit factor | 0.88 | 0.34 | 0.95 | 0.91 | 0.34 | 0.05 |
| Median days held | 5.0 | 14.5 | 63.0 | 5.0 | 14.5 | 119.0 |
