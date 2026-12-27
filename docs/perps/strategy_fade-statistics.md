# Against the first move after scheduled news: statistics

![Cumulative P&L](charts/strategy_fade.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Five days, energy | Five days, metals | Five days, crypto | Same day, WTI | Same day, gold | Same day, crypto |
|---|---|---|---|---|---|---|
| From | 2023-12-29 | 2023-12-29 | 2023-12-31 | 2023-12-12 | 2023-12-20 | 2020-03-31 |
| To | 2026-12-24 | 2026-12-24 | 2026-12-24 | 2025-12-16 | 2025-12-18 | 2023-12-13 |
| Net P&L on $10,000 | $7,001 | $7,739 | $1,817 | -$859 | -$445 | $226 |
| Total return | 70.0% | 77.4% | 18.2% | -8.6% | -4.4% | 2.3% |
| Return a year | 19.4% | 21.2% | 5.8% | -4.4% | -2.3% | 0.6% |
| Volatility a year | 16.8% | 21.7% | 18.6% | 3.7% | 2.9% | 9.7% |
| Sharpe | 1.15 | 0.99 | 0.39 | -1.24 | -0.79 | 0.11 |
| Sharpe, low end of 95% range | 0.11 | -0.07 | -0.45 | -2.26 | -2.25 | -0.98 |
| Sharpe, high end of 95% range | 2.20 | 1.91 | 1.24 | 0.12 | 0.72 | 1.09 |
| Sortino | 1.87 | 1.88 | 0.55 | -1.39 | -1.02 | 0.17 |
| Return / worst fall | 1.36 | 0.90 | 0.25 | -0.43 | -0.27 | 0.04 |
| Worst fall | -14.3% | -23.4% | -23.2% | -10.2% | -8.4% | -14.9% |
| Longest time below a peak | 299 days | 325 days | 305 days | 557 days | 440 days | 581 days |
| Worst day | -6.1% | -6.5% | -9.6% | -2.7% | -1.2% | -4.0% |
| 1-in-20 bad day | -0.9% | -1.0% | -1.1% | 0.00% | 0.00% | 0.00% |
| Best month | 14.9% | 23.1% | 9.0% | 1.1% | 2.4% | 7.2% |
| Worst month | -7.8% | -8.3% | -7.6% | -2.3% | -1.7% | -6.0% |
| Months up | 64% | 53% | 44% | 29% | 29% | 33% |
| Weeks up | 37% | 28% | 29% | 14% | 18% | 18% |
| Skew of daily returns | 1.56 | 6.57 | -0.85 | -6.45 | -1.19 | 2.74 |
| Time in the market | 37% | 30% | 28% | 1% | 1% | 1% |
| Turnover a year, x account | 25.8 | 36.7 | 16.2 | 31.8 | 46.1 | 37.5 |
| Fees and spread a year | 1.5% | 0.7% | 2.1% | 1.3% | 0.8% | 4.9% |
| Funding received a year | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| Trades opened and closed | 101 | 70 | 66 | 32 | 46 | 139 |
| Winning trades | 58% | 59% | 59% | 44% | 46% | 42% |
| Average win, bp | 483 | 433 | 565 | 45 | 44 | 225 |
| Average loss, bp | -317 | -337 | -545 | -84 | -55 | -152 |
| Profit factor | 2.26 | 1.75 | 1.31 | 0.41 | 0.68 | 1.04 |
| Median days held | 7.0 | 7.0 | 7.0 | 0.3 | 0.3 | 0.3 |
