# Calls and put spreads by regime, 2024 to 2026: statistics

![Cumulative P&L](charts/check_vol_direction.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Plain | Sized by regime |
|---|---|---|
| From | 2024-01-05 | 2024-01-05 |
| To | 2026-12-24 | 2026-12-24 |
| Net P&L on $10,000 | $324 | $336 |
| Total return | 3.2% | 3.4% |
| Return a year | 1.1% | 1.1% |
| Volatility a year | 4.8% | 5.5% |
| Sharpe | 0.25 | 0.23 |
| Sharpe, low end of 95% range | -0.97 | -1.02 |
| Sharpe, high end of 95% range | 1.32 | 1.26 |
| Sortino | 0.40 | 0.39 |
| Return / worst fall | 0.20 | 0.19 |
| Worst fall | -5.5% | -6.0% |
| Longest time below a peak | 525 days | 630 days |
| Worst day | -2.2% | -2.1% |
| 1-in-20 bad day | -0.2% | -0.3% |
| Best month | 6.3% | 7.4% |
| Worst month | -1.2% | -1.5% |
| Months up | 42% | 39% |
| Weeks up | 50% | 48% |
| Skew of daily returns | 3.08 | 4.29 |
| Time with options open | 100% | 100% |
| Fees and spread a year | 0.04% | 0.04% |
| Trades opened and closed | 456 | 456 |
| Winning trades | 22% | 22% |
| Average win, bp | 26,834 | 26,834 |
| Average loss, bp | -9,392 | -9,392 |
| Profit factor | 1.12 | 1.11 |
| Median days held | 28.0 | 28.0 |
