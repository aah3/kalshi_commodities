# Trading after scheduled news: statistics

![Cumulative P&L](charts/strategy_events_scheduled.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Follow-through, scheduled, energy | Follow-through, scheduled, metals | Follow-through, scheduled, crypto | Laggards, scheduled | Same day, gold | Same day, crypto | Same day, WTI |
|---|---|---|---|---|---|---|---|
| From | 2006-07-25 | 2005-02-22 | 2020-04-13 | 2008-03-18 | 2020-11-06 | 2020-03-31 | 2010-09-03 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-31 | 2023-12-31 | 2023-12-20 | 2023-12-13 | 2023-12-12 |
| Net P&L on $10,000 | -$7,762 | -$7,240 | -$4,357 | -$306 | -$804 | -$3,430 | -$4,777 |
| Total return | -77.6% | -72.4% | -43.6% | -3.1% | -8.0% | -34.3% | -47.8% |
| Return a year | -8.2% | -6.6% | -14.3% | -0.2% | -2.7% | -10.7% | -4.8% |
| Volatility a year | 14.3% | 17.4% | 20.5% | 3.3% | 3.7% | 10.0% | 6.0% |
| Sharpe | -0.53 | -0.31 | -0.65 | -0.04 | -0.70 | -1.08 | -0.79 |
| Sharpe, low end of 95% range | -1.00 | -0.77 | -1.62 | -0.54 | -1.64 | -1.95 | -1.29 |
| Sharpe, high end of 95% range | -0.08 | 0.16 | 0.44 | 0.45 | 0.41 | -0.10 | -0.23 |
| Sortino | -0.72 | -0.42 | -0.85 | -0.06 | -0.84 | -1.25 | -0.97 |
| Return / worst fall | -0.11 | -0.08 | -0.29 | -0.01 | -0.20 | -0.29 | -0.09 |
| Worst fall | -78.3% | -85.0% | -49.0% | -16.7% | -13.1% | -37.5% | -51.5% |
| Longest time below a peak | 6,307 days | 5,266 days | 1,355 days | 2,787 days | 1,139 days | 1,349 days | 4,148 days |
| Worst day | -10.3% | -14.6% | -12.0% | -2.2% | -3.0% | -7.7% | -6.8% |
| 1-in-20 bad day | -1.1% | -1.2% | -1.3% | -0.00% | 0.00% | 0.00% | 0.00% |
| Best month | 22.6% | 29.0% | 16.2% | 5.3% | 1.9% | 5.1% | 4.7% |
| Worst month | -13.6% | -23.6% | -21.5% | -4.6% | -3.0% | -8.2% | -5.8% |
| Months up | 40% | 44% | 29% | 21% | 45% | 33% | 31% |
| Weeks up | 28% | 27% | 21% | 9% | 18% | 16% | 11% |
| Skew of daily returns | -0.11 | -0.31 | -1.20 | 0.20 | -4.26 | -5.18 | -3.40 |
| Time in the market | 36% | 33% | 26% | 11% | 1% | 1% | 1% |
| Turnover a year, x account | 25.7 | 44.8 | 13.2 | 3.6 | 45.6 | 37.5 | 31.8 |
| Fees and spread a year | 1.4% | 0.9% | 1.7% | 0.2% | 0.8% | 4.9% | 1.3% |
| Funding received a year | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 511 | 451 | 78 | 139 | 71 | 139 | 211 |
| Winning trades | 44% | 46% | 46% | 47% | 46% | 45% | 39% |
| Average win, bp | 390 | 249 | 739 | 377 | 49 | 139 | 101 |
| Average loss, bp | -444 | -270 | -991 | -461 | -64 | -216 | -114 |
| Profit factor | 0.72 | 0.79 | 0.60 | 0.94 | 0.65 | 0.51 | 0.59 |
| Median days held | 7.0 | 7.0 | 7.0 | 7.0 | 0.3 | 0.3 | 0.3 |
