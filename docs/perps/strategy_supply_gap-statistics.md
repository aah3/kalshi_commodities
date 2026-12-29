# Supply gap: statistics

![Cumulative P&L](charts/strategy_supply_gap.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | A, held one month | B, held three months |
|---|---|---|
| From | 2013-09-30 | 2013-09-30 |
| To | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | -$82 | $3,163 |
| Total return | -0.8% | 31.6% |
| Return a year | -0.08% | 2.7% |
| Volatility a year | 11.2% | 9.7% |
| Sharpe | 0.05 | 0.33 |
| Sharpe, low end of 95% range | -0.56 | -0.26 |
| Sharpe, high end of 95% range | 0.67 | 0.93 |
| Sortino | 0.07 | 0.46 |
| Return / worst fall | -0.00 | 0.11 |
| Worst fall | -32.2% | -24.3% |
| Longest time below a peak | 2,754 days | 1,428 days |
| Worst day | -4.8% | -5.1% |
| 1-in-20 bad day | -1.0% | -0.8% |
| Best month | 11.0% | 9.6% |
| Worst month | -11.0% | -8.7% |
| Months up | 54% | 58% |
| Weeks up | 50% | 53% |
| Skew of daily returns | -0.42 | -0.14 |
| Time in the market | 99% | 99% |
| Turnover a year, x account | 27.9 | 22.0 |
| Fees and spread a year | 0.9% | 0.7% |
| Funding received a year | -0.00% | -0.00% |
| Trades opened and closed | 801 | 1,074 |
| Winning trades | 51% | 50% |
| Average win, bp | 718 | 763 |
| Average loss, bp | -743 | -738 |
| Profit factor | 1.00 | 1.08 |
| Median days held | 31.0 | 31.0 |
