# Covered calls on SPY, 2013 to 2023: statistics

![Cumulative P&L](charts/strategy_covered_calls_2013_2023.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | 0.50 delta, 4 weeks | 0.30 delta, 4 weeks | 0.30 delta, 1 week | 0.30 delta, 13 weeks |
|---|---|---|---|---|
| From | 2013-04-05 | 2013-04-05 | 2013-04-05 | 2013-04-05 |
| To | 2023-12-29 | 2023-12-29 | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | $8,706 | $11,851 | $11,074 | $15,968 |
| Total return | 87.1% | 118.5% | 110.7% | 159.7% |
| Return a year | 6.0% | 7.6% | 7.2% | 9.3% |
| Volatility a year | 11.5% | 13.5% | 12.8% | 13.0% |
| Sharpe | 0.57 | 0.61 | 0.61 | 0.75 |
| Sharpe, low end of 95% range | -0.04 | 0.03 | 0.02 | 0.14 |
| Sharpe, high end of 95% range | 1.27 | 1.29 | 1.32 | 1.45 |
| Sortino | 0.75 | 0.82 | 0.77 | 1.02 |
| Return / worst fall | 0.22 | 0.25 | 0.25 | 0.31 |
| Worst fall | -27.3% | -29.8% | -28.4% | -30.1% |
| Longest time below a peak | 714 days | 728 days | 728 days | 700 days |
| Worst day | -10.5% | -14.5% | -13.0% | -14.5% |
| 1-in-20 bad day | 0.00% | -0.03% | -0.00% | -0.05% |
| Best month | 10.1% | 11.5% | 8.8% | 10.2% |
| Worst month | -11.8% | -12.5% | -11.3% | -16.3% |
| Months up | 69% | 70% | 68% | 71% |
| Weeks up | 65% | 64% | 65% | 64% |
| Skew of daily returns | -3.00 | -2.60 | -4.14 | -3.35 |
