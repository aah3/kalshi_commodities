# Follow the hedgers: statistics

![Cumulative P&L](charts/strategy_hedgers.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | A, held one week | B, held three weeks |
|---|---|---|
| From | 2010-07-02 | 2010-07-02 |
| To | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | -$7,220 | -$4,764 |
| Total return | -72.2% | -47.6% |
| Return a year | -9.1% | -4.7% |
| Volatility a year | 21.2% | 14.7% |
| Sharpe | -0.34 | -0.25 |
| Sharpe, low end of 95% range | -0.88 | -0.79 |
| Sharpe, high end of 95% range | 0.18 | 0.27 |
| Sortino | -0.48 | -0.35 |
| Return / worst fall | -0.11 | -0.09 |
| Worst fall | -80.0% | -49.4% |
| Longest time below a peak | 4,489 days | 4,356 days |
| Worst day | -6.6% | -5.1% |
| 1-in-20 bad day | -1.9% | -1.2% |
| Best month | 38.2% | 16.0% |
| Worst month | -16.9% | -15.9% |
| Months up | 42% | 47% |
| Weeks up | 46% | 46% |
| Skew of daily returns | 0.39 | 0.06 |
| Time in the market | 96% | 98% |
| Turnover a year, x account | 130.6 | 60.8 |
| Fees and spread a year | 4.2% | 2.0% |
| Funding received a year | -0.00% | -0.00% |
| Trades opened and closed | 3,528 | 2,711 |
| Winning trades | 50% | 50% |
| Average win, bp | 353 | 391 |
| Average loss, bp | -371 | -404 |
| Profit factor | 0.92 | 0.93 |
| Median days held | 7.0 | 14.0 |
