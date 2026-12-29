# Curve momentum: statistics

![Cumulative P&L](charts/strategy_curve_momentum.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | A, nearby contracts | B, nearby against next contract |
|---|---|---|
| From | 2011-06-30 | 2011-06-30 |
| To | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | $21,315 | -$287 |
| Total return | 213.2% | -2.9% |
| Return a year | 9.6% | -0.2% |
| Volatility a year | 23.5% | 2.7% |
| Sharpe | 0.51 | -0.07 |
| Sharpe, low end of 95% range | -0.04 | -0.67 |
| Sharpe, high end of 95% range | 1.05 | 0.52 |
| Sortino | 0.74 | -0.10 |
| Return / worst fall | 0.20 | -0.02 |
| Worst fall | -48.4% | -11.6% |
| Longest time below a peak | 1,002 days | 2,312 days |
| Worst day | -14.5% | -1.5% |
| 1-in-20 bad day | -1.9% | -0.2% |
| Best month | 20.0% | 3.0% |
| Worst month | -16.0% | -2.3% |
| Months up | 55% | 45% |
| Weeks up | 53% | 51% |
| Skew of daily returns | 1.01 | 0.21 |
| Time in the market | 99% | 99% |
| Turnover a year, x account | 36.4 | 36.5 |
| Fees and spread a year | 1.2% | 1.1% |
| Funding received a year | -0.00% | -0.00% |
| Trades opened and closed | 903 | n/a |
| Winning trades | 52% | n/a |
| Average win, bp | 801 | n/a |
| Average loss, bp | -745 | n/a |
| Profit factor | 1.16 | n/a |
| Median days held | 31.0 | n/a |
