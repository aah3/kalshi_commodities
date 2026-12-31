# Covered calls on SPY, 2024 to 2026: statistics

![Cumulative P&L](charts/strategy_covered_calls_2024_2026.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | 0.50 delta, 4 weeks | 0.30 delta, 4 weeks | 0.30 delta, 1 week | 0.30 delta, 13 weeks |
|---|---|---|---|---|
| From | 2024-01-05 | 2024-01-05 | 2024-01-05 | 2024-01-05 |
| To | 2026-12-24 | 2026-12-24 | 2026-12-24 | 2026-12-24 |
| Net P&L on $10,000 | $2,960 | $3,711 | $2,789 | $3,953 |
| Total return | 29.6% | 37.1% | 27.9% | 39.5% |
| Return a year | 9.1% | 11.2% | 8.6% | 11.9% |
| Volatility a year | 10.6% | 12.7% | 12.2% | 13.0% |
| Sharpe | 0.88 | 0.90 | 0.74 | 0.93 |
| Sharpe, low end of 95% range | -0.30 | -0.29 | -0.42 | -0.27 |
| Sharpe, high end of 95% range | 2.25 | 2.21 | 2.11 | 2.22 |
| Sortino | 1.20 | 1.26 | 0.97 | 1.32 |
| Return / worst fall | 0.66 | 0.70 | 0.58 | 0.74 |
| Worst fall | -13.8% | -15.9% | -14.8% | -16.1% |
| Longest time below a peak | 210 days | 175 days | 161 days | 182 days |
| Worst day | -8.2% | -8.8% | -8.6% | -8.9% |
| 1-in-20 bad day | 0.00% | -0.01% | -0.07% | -0.09% |
| Best month | 4.8% | 6.8% | 6.5% | 10.0% |
| Worst month | -5.1% | -6.6% | -5.5% | -6.9% |
| Months up | 72% | 69% | 67% | 72% |
| Weeks up | 69% | 65% | 63% | 61% |
| Skew of daily returns | -3.47 | -2.44 | -3.74 | -2.20 |
