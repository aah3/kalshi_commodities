# Hedged funding on energy: statistics

![Cumulative P&L](charts/strategy_energy_hedge_quotes.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | WTI, A always | WTI, B when it pays | Brent, A always | Brent, B when it pays | gas, A always | gas, B when it pays |
|---|---|---|---|---|---|---|
| From | 2026-10-15 | 2026-10-28 | 2026-11-17 | 2026-11-30 | 2026-11-17 | 2026-11-30 |
| To | 2026-12-23 | 2026-12-23 | 2026-12-23 | 2026-12-23 | 2026-12-23 | 2026-12-23 |
| Net P&L on $10,000 | $316 | $207 | $239 | $129 | -$194 | $113 |
| Total return | 3.2% | 2.1% | 2.4% | 1.3% | -1.9% | 1.1% |
| Return a year | 17.9% | 14.3% | 27.1% | 22.6% | -18.0% | 19.4% |
| Volatility a year | 2.5% | 2.4% | 2.0% | 1.7% | 11.4% | 6.0% |
| Sharpe | 6.64 | 5.63 | 11.59 | 12.01 | -1.66 | 2.91 |
| Sharpe, low end of 95% range | 3.34 | 1.81 | 8.99 | 6.19 | -9.00 | -17.63 |
| Sharpe, high end of 95% range | 9.31 | 8.47 | 19.39 | 32.75 | 10.26 | 12.12 |
| Sortino | 21.20 | 19.63 | 56.41 | 40.93 | -1.85 | 5.50 |
| Return / worst fall | 51.55 | 41.31 | 338.94 | 278.09 | -4.55 | 21.17 |
| Worst fall | -0.3% | -0.3% | -0.08% | -0.08% | -4.0% | -0.9% |
| Longest time below a peak | 13 days | 13 days | 5 days | 4 days | 36 days | 5 days |
| Worst day | -0.2% | -0.1% | -0.08% | -0.08% | -3.0% | -0.5% |
| 1-in-20 bad day | -0.10% | -0.09% | -0.07% | -0.07% | -0.6% | -0.3% |
| Best month | 2.0% | 2.0% | 1.3% | 1.3% | 1.2% | 1.2% |
| Worst month | 0.06% | 0.02% | 1.1% | -0.04% | -3.1% | -0.10% |
| Months up | 100% | 100% | 100% | 50% | 50% | 50% |
| Weeks up | 82% | 78% | 100% | 100% | 50% | 75% |
| Skew of daily returns | 2.28 | 2.89 | 1.84 | 0.82 | -3.16 | 0.63 |
| Time in the market | 100% | 96% | 100% | 100% | 100% | 100% |
| Turnover a year, x account | 46.8 | 52.2 | 62.3 | 85.1 | 63.4 | 91.0 |
| Fees and spread a year | 1.2% | 1.3% | 3.0% | 1.9% | 4.2% | 5.1% |
| Funding received a year | 4.0% | 3.7% | -6.2% | -6.3% | -89.2% | -138.1% |
