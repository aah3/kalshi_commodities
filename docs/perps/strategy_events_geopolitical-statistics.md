# Trading after geopolitical shocks: statistics

![Cumulative P&L](charts/strategy_events_geopolitical.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Follow-through, geopolitical, energy | Follow-through, geopolitical, metals | Follow-through, geopolitical, crypto | Laggards, geopolitical |
|---|---|---|---|---|
| From | 2023-12-29 | 2023-12-29 | 2021-02-02 | 2023-12-31 |
| To | 2025-12-31 | 2025-12-31 | 2023-12-31 | 2025-12-31 |
| Net P&L on $10,000 | -$833 | -$629 | -$813 | -$465 |
| Total return | -8.3% | -6.3% | -8.1% | -4.6% |
| Return a year | -4.2% | -3.2% | -2.9% | -2.3% |
| Volatility a year | 5.9% | 4.0% | 5.5% | 2.1% |
| Sharpe | -0.71 | -0.80 | -0.50 | -1.10 |
| Sharpe, low end of 95% range | -1.66 | -1.30 | -1.50 | -2.17 |
| Sharpe, high end of 95% range | 1.40 | -0.03 | 0.67 | 0.19 |
| Sortino | -0.74 | -0.83 | -0.65 | -1.21 |
| Return / worst fall | -0.36 | -0.45 | -0.18 | -0.44 |
| Worst fall | -11.7% | -7.0% | -15.7% | -5.3% |
| Longest time below a peak | 194 days | 624 days | 744 days | 624 days |
| Worst day | -6.6% | -4.1% | -3.8% | -1.5% |
| 1-in-20 bad day | 0.00% | 0.00% | 0.00% | 0.00% |
| Best month | 1.2% | 0.8% | 3.1% | 0.3% |
| Worst month | -9.4% | -7.0% | -8.1% | -3.3% |
| Months up | 4% | 4% | 9% | 4% |
| Weeks up | 1% | 0% | 4% | 1% |
| Skew of daily returns | -16.57 | -15.73 | -2.33 | -7.05 |
| Time in the market | 2% | 2% | 7% | 4% |
| Turnover a year, x account | 0.9 | 1.7 | 1.1 | 1.2 |
| Fees and spread a year | 0.05% | 0.03% | 0.1% | 0.04% |
| Funding received a year | 0.00% | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 3 | 1 | 5 | 5 |
| Winning trades | 0% | 0% | 60% | 0% |
| Average win, bp | n/a | n/a | 1,203 | n/a |
| Average loss, bp | -918 | -389 | -2,100 | -380 |
| Profit factor | 0.00 | 0.00 | 0.48 | 0.00 |
| Median days held | 15.0 | 14.0 | 14.0 | 14.0 |
