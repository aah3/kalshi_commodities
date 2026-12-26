# Strategy 1, trend following: statistics

![Cumulative P&L](charts/strategy1.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | Trend, crypto | Trend, all eight markets | Donchian, crypto | Trend, energy | Trend, metals |
|---|---|---|---|---|---|
| From | 2023-12-31 | 2023-12-31 | 2023-12-31 | 2023-12-29 | 2005-11-25 |
| To | 2026-12-24 | 2026-12-24 | 2026-12-24 | 2025-12-31 | 2023-12-29 |
| Net P&L on $10,000 | $3,138 | $4,103 | $731 | -$3,357 | -$5,587 |
| Total return | 31.4% | 41.0% | 7.3% | -33.6% | -55.9% |
| Return a year | 9.6% | 12.2% | 2.4% | -18.4% | -4.4% |
| Volatility a year | 29.1% | 17.1% | 10.8% | 21.4% | 27.2% |
| Sharpe | 0.46 | 0.76 | 0.27 | -0.85 | -0.03 |
| Sharpe, low end of 95% range | -0.74 | -0.28 | -0.87 | -2.37 | -0.52 |
| Sharpe, high end of 95% range | 1.54 | 1.82 | 1.42 | 0.62 | 0.42 |
| Sortino | 0.67 | 1.10 | 0.40 | -1.15 | -0.04 |
| Return / worst fall | 0.31 | 0.72 | 0.18 | -0.44 | -0.05 |
| Worst fall | -30.9% | -17.1% | -13.3% | -42.2% | -86.0% |
| Longest time below a peak | 426 days | 543 days | 748 days | 635 days | 4,512 days |
| Worst day | -7.8% | -5.1% | -3.7% | -4.6% | -14.3% |
| 1-in-20 bad day | -2.4% | -1.4% | -0.8% | -2.0% | -2.1% |
| Best month | 26.2% | 11.1% | 14.1% | 8.5% | 37.8% |
| Worst month | -19.7% | -8.1% | -6.6% | -10.9% | -24.0% |
| Months up | 44% | 58% | 36% | 42% | 43% |
| Weeks up | 48% | 55% | 36% | 50% | 51% |
| Skew of daily returns | 0.21 | -0.09 | 0.18 | -0.06 | -0.28 |
| Time in the market | 100% | 100% | 88% | 100% | 100% |
| Turnover a year, x account | 9.4 | 16.0 | 6.4 | 22.4 | 26.4 |
| Fees and spread a year | 1.3% | 1.0% | 0.9% | 1.2% | 0.5% |
| Funding received a year | -2.5% | -0.8% | -1.7% | 0.00% | 0.00% |
| Trades opened and closed | 47 | 173 | 108 | 54 | 281 |
| Winning trades | 38% | 28% | 14% | 19% | 26% |
| Average win, bp | 1,230 | 1,108 | 394 | 399 | 497 |
| Average loss, bp | -902 | -601 | -478 | -451 | -388 |
| Profit factor | 1.19 | 1.53 | 0.52 | 0.17 | 0.91 |
| Median days held | 42.0 | 21.0 | 4.0 | 14.0 | 27.0 |
