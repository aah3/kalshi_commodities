# Gold overnight against daytime: statistics

![Cumulative P&L](charts/strategy_overnight.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Overnight only | Long overnight, short in the day |
|---|---|---|
| From | 2004-11-18 | 2004-11-18 |
| To | 2023-12-29 | 2023-12-29 |
| Net P&L on $10,000 | -$1,502 | -$8,737 |
| Total return | -15.0% | -87.4% |
| Return a year | -0.8% | -10.3% |
| Volatility a year | 12.3% | 17.0% |
| Sharpe | -0.01 | -0.55 |
| Sharpe, low end of 95% range | -0.43 | -0.98 |
| Sharpe, high end of 95% range | 0.40 | -0.14 |
| Sortino | -0.01 | -0.75 |
| Return / worst fall | -0.01 | -0.12 |
| Worst fall | -59.9% | -87.8% |
| Longest time below a peak | 4,497 days | 6,965 days |
| Worst day | -5.6% | -10.5% |
| 1-in-20 bad day | -1.1% | -1.4% |
| Best month | 13.7% | 14.3% |
| Worst month | -11.4% | -15.2% |
| Months up | 47% | 40% |
| Weeks up | 50% | 44% |
| Skew of daily returns | -0.18 | -0.31 |
| Turnover a year, x account | 503.5 | 1006.9 |
| Fees and spread a year | 8.6% | 17.1% |
| Funding received a year | 0.00% | 0.00% |
| Trades opened and closed | 4,810 | 9,620 |
| Winning trades | 50% | 49% |
| Average win, bp | 55 | 53 |
| Average loss, bp | -56 | -54 |
| Profit factor | 0.99 | 0.94 |
