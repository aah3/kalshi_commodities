# OVX fear premium, long or short: statistics

![Cumulative P&L](charts/strategy_ovx_P.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Oil, daily | Oil, weekly | Oil, monthly | Energy, daily | Energy, weekly | Energy, monthly |
|---|---|---|---|---|---|---|
| From | 2008-05-08 | 2008-05-09 | 2008-05-30 | 2008-05-08 | 2008-05-09 | 2008-05-30 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | -$5,849 | -$7,830 | -$8,712 | -$4,488 | -$4,486 | -$6,934 |
| Total return | -58.5% | -78.3% | -87.1% | -44.9% | -44.9% | -69.3% |
| Return a year | -5.5% | -9.3% | -12.3% | -3.7% | -3.7% | -7.3% |
| Volatility a year | 40.7% | 41.5% | 42.6% | 33.3% | 33.9% | 35.2% |
| Sharpe | 0.06 | -0.03 | -0.10 | 0.05 | 0.06 | -0.04 |
| Sharpe, low end of 95% range | -0.42 | -0.52 | -0.58 | -0.44 | -0.43 | -0.53 |
| Sharpe, high end of 95% range | 0.56 | 0.45 | 0.41 | 0.56 | 0.53 | 0.46 |
| Sortino | 0.09 | -0.04 | -0.14 | 0.07 | 0.08 | -0.06 |
| Return / worst fall | -0.07 | -0.10 | -0.14 | -0.05 | -0.04 | -0.09 |
| Worst fall | -82.8% | -93.4% | -90.5% | -71.6% | -84.6% | -80.8% |
| Longest time below a peak | 2,459 days | 2,628 days | 5,686 days | 2,390 days | 2,009 days | 5,686 days |
| Worst day | -18.0% | -16.0% | -14.2% | -12.7% | -12.6% | -11.8% |
| 1-in-20 bad day | -3.4% | -3.6% | -3.6% | -2.9% | -2.9% | -2.9% |
| Best month | 42.7% | 41.2% | 50.6% | 28.2% | 32.4% | 48.5% |
| Worst month | -23.9% | -31.7% | -30.7% | -19.6% | -27.6% | -26.7% |
| Months up | 48% | 46% | 50% | 50% | 46% | 51% |
| Weeks up | 50% | 52% | 51% | 51% | 52% | 50% |
| Skew of daily returns | 0.40 | 0.24 | 0.48 | 0.33 | 0.22 | 0.50 |
| Time in the market | 100% | 100% | 100% | 100% | 100% | 100% |
| Turnover a year, x account | 76.2 | 33.3 | 15.6 | 74.5 | 31.7 | 14.2 |
| Fees and spread a year | 3.7% | 1.6% | 0.7% | 4.6% | 2.0% | 0.9% |
| Funding received a year | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 865 | 355 | 148 | 1,805 | 747 | 316 |
| Winning trades | 45% | 43% | 52% | 45% | 46% | 52% |
| Average win, bp | 445 | 795 | 1,137 | 483 | 825 | 1,161 |
| Average loss, bp | -370 | -721 | -1,196 | -405 | -732 | -1,256 |
| Profit factor | 0.95 | 0.93 | 0.65 | 0.96 | 0.96 | 0.78 |
| Median days held | 5.0 | 21.0 | 59.0 | 5.0 | 21.0 | 59.0 |
