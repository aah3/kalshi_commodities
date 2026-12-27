# Hedged funding on energy: statistics

![Cumulative P&L](charts/strategy_energy_hedge.png)

The chart shows everything that was run, and its end figure covers all of it. The table
covers only the period judged, marked by the dashed line where there is one. A trade runs
from flat to flat and is counted only if it opened inside that period. Its win or loss is in
basis points of its largest size. Profit factor is dollars won over dollars lost. Written by
`perps/tearsheet.py`; it does not change any verdict in [RESULTS.md](RESULTS.md).

| | WTI, A always | WTI, B when it pays | Brent, A always | Brent, B when it pays | gas, A always | gas, B when it pays |
|---|---|---|---|---|---|---|
| From | 2026-10-15 | 2026-10-28 | 2026-11-17 | 2026-11-30 | 2026-11-17 | 2026-11-30 |
| To | 2026-12-23 | 2026-12-23 | 2026-12-23 | 2026-12-23 | 2026-12-23 | 2026-12-23 |
| Net P&L on $10,000 | $315 | $209 | $254 | $131 | -$186 | $121 |
| Total return | 3.2% | 2.1% | 2.5% | 1.3% | -1.9% | 1.2% |
| Return a year | 17.8% | 14.4% | 29.0% | 22.9% | -17.3% | 21.0% |
| Volatility a year | 2.7% | 2.4% | 2.5% | 2.2% | 12.8% | 7.1% |
| Sharpe | 6.01 | 5.48 | 10.09 | 9.36 | -1.40 | 2.65 |
| Sharpe, low end of 95% range | 2.89 | 1.82 | 8.23 | 4.69 | -8.18 | -14.34 |
| Sharpe, high end of 95% range | 8.82 | 8.36 | 17.53 | 30.44 | 9.46 | 9.16 |
| Sortino | 14.32 | 15.37 | 33.06 | 21.25 | -1.57 | 4.83 |
| Return / worst fall | 51.47 | 49.65 | 154.95 | 119.53 | -4.37 | 21.69 |
| Worst fall | -0.3% | -0.3% | -0.2% | -0.2% | -4.0% | -1.0% |
| Longest time below a peak | 13 days | 13 days | 5 days | 3 days | 36 days | 5 days |
| Worst day | -0.3% | -0.2% | -0.2% | -0.2% | -3.3% | -0.6% |
| 1-in-20 bad day | -0.1% | -0.1% | -0.08% | -0.1% | -0.7% | -0.4% |
| Best month | 1.9% | 1.9% | 1.3% | 1.4% | 1.3% | 1.3% |
| Worst month | 0.1% | 0.09% | 1.2% | -0.05% | -3.1% | -0.10% |
| Months up | 100% | 100% | 100% | 50% | 50% | 50% |
| Weeks up | 73% | 78% | 100% | 100% | 50% | 75% |
| Skew of daily returns | 1.26 | 1.98 | 1.69 | 0.57 | -3.08 | 0.55 |
| Time in the market | 100% | 96% | 100% | 100% | 100% | 100% |
| Turnover a year, x account | 46.7 | 52.2 | 62.3 | 85.1 | 63.4 | 91.0 |
| Fees and spread a year | 1.3% | 1.4% | 1.8% | 2.2% | 3.6% | 4.7% |
| Funding received a year | 4.0% | 3.7% | -6.2% | -6.3% | -89.1% | -138.1% |
