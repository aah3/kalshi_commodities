# Betting against crowded crypto: statistics

![Cumulative P&L](charts/strategy_crowding.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Day after an extreme | Week of crowding |
|---|---|---|
| From | 2020-04-10 | 2021-01-05 |
| To | 2024-01-01 | 2024-01-01 |
| Net P&L on $10,000 | -$4,754 | -$6,751 |
| Total return | -47.5% | -67.5% |
| Return a year | -15.9% | -31.4% |
| Volatility a year | 41.8% | 62.7% |
| Sharpe | -0.20 | -0.29 |
| Sharpe, low end of 95% range | -1.17 | -1.27 |
| Sharpe, high end of 95% range | 0.78 | 0.76 |
| Sortino | -0.28 | -0.40 |
| Return / worst fall | -0.22 | -0.41 |
| Worst fall | -70.9% | -77.3% |
| Longest time below a peak | 1,293 days | 1,091 days |
| Worst day | -14.9% | -23.6% |
| 1-in-20 bad day | -3.2% | -5.3% |
| Best month | 16.3% | 25.3% |
| Worst month | -41.6% | -40.9% |
| Months up | 58% | 47% |
| Weeks up | 44% | 34% |
| Skew of daily returns | -0.17 | 0.07 |
| Time in the market | 42% | 71% |
| Turnover a year, x account | 88.2 | 9.7 |
| Fees and spread a year | 11.4% | 1.3% |
| Funding received a year | 0.00% | 0.00% |
| Trades opened and closed | 337 | 25 |
| Winning trades | 51% | 60% |
| Average win, bp | 369 | 1,458 |
| Average loss, bp | -410 | -2,789 |
| Profit factor | 0.79 | 0.39 |
| Median days held | 1.3 | 45.7 |
