# Trading after share-market selloffs: statistics

![Cumulative P&L](charts/strategy_events_selloff.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Follow-through, selloff, energy | Follow-through, selloff, metals | Follow-through, selloff, crypto | Laggards, selloff |
|---|---|---|---|---|
| From | 2023-12-29 | 2007-02-27 | 2020-06-11 | 2023-12-31 |
| To | 2025-12-31 | 2023-12-29 | 2023-12-31 | 2026-12-24 |
| Net P&L on $10,000 | -$173 | -$1,598 | -$223 | $629 |
| Total return | -1.7% | -16.0% | -2.2% | 6.3% |
| Return a year | -0.9% | -1.0% | -0.6% | 2.1% |
| Volatility a year | 5.8% | 8.4% | 6.2% | 1.8% |
| Sharpe | -0.12 | -0.08 | -0.07 | 1.13 |
| Sharpe, low end of 95% range | -1.75 | -0.56 | -1.11 | -0.60 |
| Sharpe, high end of 95% range | 0.72 | 0.45 | 0.85 | 1.93 |
| Sortino | -0.16 | -0.11 | -0.11 | 4.34 |
| Return / worst fall | -0.11 | -0.03 | -0.04 | 1.85 |
| Worst fall | -7.6% | -39.8% | -15.5% | -1.1% |
| Longest time below a peak | 267 days | 6,143 days | 1,209 days | 6 days |
| Worst day | -5.1% | -15.1% | -3.7% | -0.6% |
| 1-in-20 bad day | 0.00% | 0.00% | 0.00% | 0.00% |
| Best month | 0.00% | 12.1% | 8.4% | 6.3% |
| Worst month | -1.7% | -21.5% | -6.8% | 0.00% |
| Months up | 0% | 6% | 7% | 3% |
| Weeks up | 2% | 3% | 3% | 2% |
| Skew of daily returns | -3.25 | -6.39 | 3.08 | 13.04 |
| Time in the market | 2% | 4% | 6% | 2% |
| Turnover a year, x account | 0.9 | 3.0 | 1.3 | 0.4 |
| Fees and spread a year | 0.04% | 0.06% | 0.2% | 0.01% |
| Funding received a year | 0.00% | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 2 | 28 | 7 | 2 |
| Winning trades | 0% | 46% | 43% | 100% |
| Average win, bp | n/a | 406 | 1,124 | 1,426 |
| Average loss, bp | -194 | -573 | -809 | n/a |
| Profit factor | 0.00 | 0.69 | 0.81 | n/a |
| Median days held | 17.0 | 14.0 | 14.0 | 17.0 |
